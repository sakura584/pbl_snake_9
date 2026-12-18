"""Serve saved CLI boards to https://board.battlesnake.com (no new match).

Protocol references:
https://github.com/BattlesnakeOfficial/rules/blob/main/board/api.go
https://github.com/BattlesnakeOfficial/board/blob/main/src/lib/playback/engine.ts
Only a server-to-client WebSocket stream is needed: a handshake, immutable
text frames, and a normal close. No WebSocket package is required.
"""
import base64
from contextlib import contextmanager
import hashlib
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import struct
import threading
from urllib.parse import urlencode, urlsplit
import webbrowser

BOARD_URL = 'https://board.battlesnake.com/'


def convert_replay(replay):
    """Translate saved authoritative states; never call a strategy or simulate.

    CLI JSONL omits eliminated snakes from board.snakes. Their actual final
    bodies/health survive in each server's /end request. Restore those bodies.
    The API does not include engine elimination codes: explicitly mark their
    cause unknown rather than pretending to know the cause from a heuristic.
    """
    frames = replay['frames']
    if not frames:
        raise ValueError('No recorded frames to replay')
    first = frames[0]
    ids = {snake['id'] for snake in first['board']['snakes']}
    endings = {state['you']['id']: state['you'] for state in replay['endings']}
    deaths = {}
    for frame in frames:
        alive = {snake['id'] for snake in frame['board']['snakes']}
        for snake_id in ids - alive:
            deaths.setdefault(snake_id, frame['turn'])
    if any(snake_id not in endings for snake_id in deaths):
        raise ValueError('Missing final snake state; cannot faithfully restore death position')

    def point(cell):
        return dict(X=cell['x'], Y=cell['y'])

    def snake(value, death=None):
        custom = value.get('customizations', {})
        return dict(ID=value['id'], Name=value.get('name', value['id']),
                    Author='', Color=custom.get('color', '#38bdf8'),
                    HeadType=custom.get('head', 'default'), TailType=custom.get('tail', 'default'),
                    Body=[point(p) for p in value['body']], Health=value['health'],
                    Latency=value.get('latency', '0'), Shout=value.get('shout', ''),
                    Squad=value.get('squad', ''), Death=death, IsBot=False,
                    IsEnvironment=False, StatusCode=200, Error='')

    events = []
    for frame in frames:
        board = frame['board']
        snakes = [snake(value) for value in board['snakes']]
        for snake_id, turn in deaths.items():
            if frame['turn'] >= turn:
                snakes.append(snake(endings[snake_id], dict(Turn=turn, Cause='unknown', EliminatedBy='')))
        events.append(dict(Type='frame', Data=dict(Turn=frame['turn'], Snakes=snakes,
                           Food=[point(p) for p in board['food']],
                           Hazards=[point(p) for p in board.get('hazards', [])])))
    game = dict(ID=first['game']['id'], Status='complete', Width=first['board']['width'],
                Height=first['board']['height'], SnakeTimeout=first['game'].get('timeout', 500),
                RulesetName=first['game'].get('ruleset', {}).get('name', 'standard'),
                Ruleset={}, RulesStages=[], Map=first['game'].get('map', 'standard'),
                Source='saved local CLI match')
    events.append(dict(Type='game_end', Data=game))
    return dict(Game=game, events=events, death_cause_note='CLI API states do not record engine death codes; unknown is intentional.')


def websocket_frame(payload, opcode=1):
    size = len(payload)
    header = bytes([0x80 | opcode])
    if size < 126:
        header += bytes([size])
    elif size < 65536:
        header += b'\x7e' + struct.pack('!H', size)
    else:
        header += b'\x7f' + struct.pack('!Q', size)
    return header + payload


def official_url(engine, game, turn=0, autoplay=False):
    return BOARD_URL + '?' + urlencode(dict(engine=engine, game=game, turn=turn,
                                             autoplay=str(autoplay).lower(), showControls='true'))


def find_games(path):
    path = Path(path).resolve()
    if not path.is_dir():
        raise ValueError(f'Replay directory not found: {path}')
    single = (path / 'result.json').is_file()
    directories = [path] if single else sorted(path.glob('game-*'))
    games = {}
    for directory in directories:
        if not re.fullmatch(r'game-\d+', directory.name) or not (directory / 'result.json').is_file():
            continue
        result = json.loads((directory / 'result.json').read_text(encoding='utf-8'))
        games[directory.name] = dict(result=result, path=directory / 'official.json')
    if not games:
        raise ValueError('No saved matches found. Pass a result batch directory or game-001 directory.')
    return path, games, single


@contextmanager
def board_server(path):
    root, games, single = find_games(path)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def allowed_origin(self):
            origin = self.headers.get('Origin')
            return origin is None or origin in ('https://board.battlesnake.com', self.server.engine)

        def send_headers(self, status, content_type='application/json', size=0):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(size))
            self.send_header('Cache-Control', 'no-store')
            if self.headers.get('Origin') == 'https://board.battlesnake.com':
                self.send_header('Access-Control-Allow-Origin', 'https://board.battlesnake.com')
                self.send_header('Access-Control-Allow-Private-Network', 'true')
                self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
                self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.end_headers()

        def do_OPTIONS(self):
            self.send_headers(204 if self.allowed_origin() else 403)

        def do_GET(self):
            if not self.allowed_origin():
                self.send_headers(403)
                return
            route = urlsplit(self.path).path
            if route == '/':
                rows = []
                for name, item in games.items():
                    result = item['result']
                    label = dict(win='勝利', loss='敗北', draw='引き分け').get(result['outcome'], '実行エラー')
                    if 'development_name' in result:
                        winner = {'win': result['development_name'], 'loss': result['opponent_name']}
                        loser = {'win': result['opponent_name'], 'loss': result['development_name']}
                        if result['outcome'] in winner:
                            label = f"{winner[result['outcome']]} の勝利 / {loser[result['outcome']]} の敗北"
                    links = '再生データなし（ログを確認）'
                    if item['path'].is_file():
                        before = max(0, (result.get('turns') or 0) - 1)
                        links = (f'<a target="_blank" rel="noopener" href="{escape(official_url(self.server.engine, name, before))}">公式で死亡直前を見る</a>　'
                                 f'<a target="_blank" rel="noopener" href="{escape(official_url(self.server.engine, name, autoplay=True))}">最初から再生</a>')
                    rows.append(f'<tr><td>{escape(name)}</td><td>{result["seed"]}</td><td>{escape(label)}</td><td>{result.get("turns")}</td><td>{links}</td></tr>')
                first_result = next(iter(games.values()))['result']
                participants = ('水色＝' + escape(first_result['development_name']) +
                                '、オレンジ＝' + escape(first_result['opponent_name'])
                                if 'development_name' in first_result
                                else 'development＝開発中、opponent＝実行時のリモートmain')
                page = ('<!doctype html><html lang="ja"><meta charset="utf-8"><title>保存試合を公式ビューアーで再生</title>'
                        '<style>body{font:16px system-ui;max-width:1100px;margin:40px auto;padding:0 20px;background:#101827;color:#e2e8f0}'
                        'table{width:100%;border-collapse:collapse}td,th{padding:12px;text-align:left;border-bottom:1px solid #334155}a{color:#7dd3fc}p{line-height:1.8}</style>'
                        '<h1>保存試合を公式ビューアーで再生</h1><p>敗北を選ぶと、その試合の保存盤面を公式サイトで表示します。戦略の再実行はしません。<br>'
                        + participants + '。死因コードは元記録にないためunknown表示です。<br>'
                        'このターミナルは確認が終わるまで開いておき、終了時にCtrl+Cを押してください。</p>'
                        '<table><tr><th>試合</th><th>Seed</th><th>結果</th><th>終了Turn</th><th>公式ビューアー</th></tr>'
                        + ''.join(rows) + '</table></html>').encode('utf-8')
                self.send_headers(200, 'text/html; charset=utf-8', len(page))
                self.wfile.write(page)
                return
            match = re.fullmatch(r'/games/(game-\d+)(/events)?', route)
            if not match or match[1] not in games or not games[match[1]]['path'].is_file():
                self.send_headers(404)
                return
            saved = json.loads(games[match[1]]['path'].read_text(encoding='utf-8'))
            if not match[2]:
                data = json.dumps(dict(Game=saved['Game'])).encode()
                self.send_headers(200, size=len(data))
                self.wfile.write(data)
                return
            key = self.headers.get('Sec-WebSocket-Key', '')
            try:
                valid_key = len(base64.b64decode(key, validate=True)) == 16
            except ValueError:
                valid_key = False
            if (self.headers.get('Upgrade', '').lower() != 'websocket' or
                    self.headers.get('Sec-WebSocket-Version') != '13' or not valid_key):
                self.send_headers(400)
                return
            accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
            self.send_response(101)
            self.send_header('Upgrade', 'websocket')
            self.send_header('Connection', 'Upgrade')
            self.send_header('Sec-WebSocket-Accept', accept)
            self.end_headers()
            self.close_connection = True
            self.connection.settimeout(10)
            try:
                for event in saved['events']:
                    self.wfile.write(websocket_frame(json.dumps(event, ensure_ascii=False).encode('utf-8')))
                self.wfile.write(websocket_frame(struct.pack('!H', 1000), opcode=8))
                self.wfile.flush()
                self.server.loaded.set()
                print(f'Official replay loaded: {match[1]} ({len(saved["events"]) - 1} frames)', flush=True)
            except (OSError, TimeoutError):
                pass  # Closing a browser tab must not stop other replays.

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.engine = f'http://127.0.0.1:{server.server_port}'
    server.games = games
    server.single = single
    server.loaded = threading.Event()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def serve_replay(path, open_browser=True):
    with board_server(path) as server:
        url = server.engine + '/'
        if server.single:
            name, item = next(iter(server.games.items()))
            if not item['path'].is_file():
                raise ValueError('This match has no complete official replay; inspect its logs.')
            url = official_url(server.engine, name, max(0, (item['result'].get('turns') or 0) - 1))
        print(f'Replay server: {server.engine}/\nOpen: {url}\nPress Ctrl+C when finished.', flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print('Replay server stopped.')

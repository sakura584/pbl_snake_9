import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request

from tools.official_board import board_server, convert_replay, official_url, websocket_frame
from test_local_duel import temporary_directory


def replay(draw=False):
    me = dict(id='a', name='development', body=[dict(x=0, y=1), dict(x=0, y=0)], health=50)
    enemy = dict(id='b', name='opponent', body=[dict(x=2, y=1), dict(x=2, y=2)], health=60)
    initial = dict(game=dict(id='saved-game', timeout=500), turn=0,
                   board=dict(width=11, height=11, snakes=[me, enemy], food=[dict(x=4, y=4)], hazards=[]))
    final = copy.deepcopy(initial)
    final['turn'] = 1
    final['board']['snakes'] = [] if draw else [enemy]
    dead = {**me, 'body': [dict(x=-1, y=1), dict(x=0, y=1)], 'health': 49}
    result = dict(directory='game-001', seed=42, opponent='champion', turns=1, status='completed',
                  outcome='draw' if draw else 'loss', error=None)
    return dict(result=result, frames=[initial, final], endings=[dict(you=dead), dict(you=enemy)], records={})


def saved(directory):
    data = replay()
    game = directory / 'game-001'
    game.mkdir()
    (game / 'official.json').write_text(json.dumps(convert_replay(data)), encoding='utf-8')
    (game / 'result.json').write_text(json.dumps(data['result']), encoding='utf-8')
    return game


def read_stream(engine, name='game-001'):
    address = urlsplit(engine)
    key = base64.b64encode(os.urandom(16)).decode()
    with socket.create_connection((address.hostname, address.port), timeout=3) as connection:
        connection.sendall((f'GET /games/{name}/events HTTP/1.1\r\nHost: {address.netloc}\r\n'
                            f'Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n'
                            f'Sec-WebSocket-Key: {key}\r\nOrigin: https://board.battlesnake.com\r\n\r\n').encode())
        stream = connection.makefile('rb')
        status = stream.readline()
        if b'101' not in status:
            raise AssertionError(status)
        headers = {}
        while (line := stream.readline()) != b'\r\n':
            name, value = line.decode().split(':', 1)
            headers[name.lower()] = value.strip()
        expected = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        if headers['sec-websocket-accept'] != expected:
            raise AssertionError('Invalid WebSocket handshake')
        events = []
        while True:
            first, length = stream.read(2)
            if length == 126:
                length = struct.unpack('!H', stream.read(2))[0]
            elif length == 127:
                length = struct.unpack('!Q', stream.read(8))[0]
            payload = stream.read(length)
            if first & 0x0f == 8:
                break
            events.append(json.loads(payload))
        stream.close()
        return events


class ReplayConversionTests(unittest.TestCase):
    def test_saved_positions_and_actual_dead_body_are_preserved(self):
        value = replay()
        original = copy.deepcopy(value)
        converted = convert_replay(value)
        self.assertEqual(value, original)
        self.assertEqual(converted['Game']['Width'], 11)
        self.assertEqual(converted['events'][0]['Data']['Food'], [dict(X=4, Y=4)])
        final = converted['events'][-2]['Data']
        dead = next(s for s in final['Snakes'] if s['ID'] == 'a')
        self.assertEqual(dead['Body'], [dict(X=-1, Y=1), dict(X=0, Y=1)])
        self.assertEqual(dead['Health'], 49)
        self.assertEqual(dead['Death'], dict(Turn=1, Cause='unknown', EliminatedBy=''))
        self.assertEqual(converted['events'][-1]['Type'], 'game_end')

    def test_draw_preserves_both_eliminated_snakes(self):
        frame = convert_replay(replay(draw=True))['events'][-2]['Data']
        self.assertEqual({s['ID'] for s in frame['Snakes']}, {'a', 'b'})
        self.assertTrue(all(s['Death'] is not None for s in frame['Snakes']))

    def test_missing_terminal_record_is_rejected_instead_of_guessing(self):
        value = replay()
        value['endings'] = []
        with self.assertRaisesRegex(ValueError, 'Missing final'):
            convert_replay(value)

    def test_websocket_lengths_and_official_query(self):
        self.assertEqual(websocket_frame(b'x'), b'\x81\x01x')
        self.assertEqual(websocket_frame(b'x' * 126)[:4], b'\x81\x7e\x00\x7e')
        self.assertEqual(websocket_frame(b'x' * 65536)[:10], b'\x81\x7f' + struct.pack('!Q', 65536))
        self.assertIn('turn=9', official_url('http://127.0.0.1:123', 'game-001', 9))


class ReplayServerTests(unittest.TestCase):
    def test_official_http_and_websocket_replay_repeat_without_running_snakes(self):
        with temporary_directory() as temp:
            root = Path(temp)
            game = saved(root)
            expected = json.loads((game / 'official.json').read_text())['events']
            with patch('tools.match_runner.run_match', side_effect=AssertionError('Replay must not run a match')):
                with board_server(root) as server:
                    opener = build_opener(ProxyHandler({}))
                    with opener.open(server.engine + '/') as response:
                        page = response.read().decode()
                    self.assertIn('敗北', page)
                    self.assertIn('https://board.battlesnake.com/', page)
                    request = Request(server.engine + '/games/game-001', headers={'Origin': 'https://board.battlesnake.com'})
                    with opener.open(request) as response:
                        self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'https://board.battlesnake.com')
                        self.assertEqual(json.load(response)['Game']['ID'], 'saved-game')
                    self.assertEqual(read_stream(server.engine), expected)
                    self.assertEqual(read_stream(server.engine), expected)
                    self.assertTrue(server.loaded.is_set())

    def test_missing_games_bad_origins_and_private_network_preflight(self):
        with temporary_directory() as temp:
            root = Path(temp)
            saved(root)
            opener = build_opener(ProxyHandler({}))
            with board_server(root) as server:
                for route in ('/games/missing', '/games/game-001/../../README.md'):
                    with self.assertRaises(HTTPError) as error:
                        opener.open(server.engine + route)
                    self.assertEqual(error.exception.code, 404)
                request = Request(server.engine + '/games/game-001', headers={'Origin': 'https://unrelated.invalid'})
                with self.assertRaises(HTTPError) as error:
                    opener.open(request)
                self.assertEqual(error.exception.code, 403)
                request = Request(server.engine + '/games/game-001', method='OPTIONS',
                                  headers={'Origin': 'https://board.battlesnake.com', 'Access-Control-Request-Private-Network': 'true'})
                with opener.open(request) as response:
                    self.assertEqual(response.status, 204)
                    self.assertEqual(response.headers['Access-Control-Allow-Private-Network'], 'true')

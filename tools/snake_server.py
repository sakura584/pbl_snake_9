"""Adapt a move(state) module to the existing HTTP server and record requests."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import traceback

from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Response

from server import create_app


def serve_http(app, port):
    """Local-only HTTP/1.1 WSGI adapter; reuse CLI connections on Windows.

    Werkzeug's development server intentionally closes each connection. A large
    batch can exhaust Windows' ephemeral ports. The CLI can reuse connections
    when responses carry Content-Length and the server supports keep-alive.
    """
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def handle_request(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            with closing(EnvironBuilder(path=self.path, method=self.command,
                                base_url=f"http://127.0.0.1:{port}",
                                headers=dict(self.headers), data=body)) as builder:
                response = Response.from_app(app, builder.get_environ())
                payload = response.get_data()
                self.send_response(response.status_code)
                for name, value in response.headers:
                    if name.lower() not in {"content-length", "connection", "transfer-encoding", "server", "date"}:
                        self.send_header(name, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass  # CLI has already timed out or been interrupted.
                finally:
                    response.close()

        do_GET = do_POST = handle_request

        def log_message(self, format, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Local snake server: http://127.0.0.1:{port}", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("module")
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, help="isolated strategy snapshot root")
    args = parser.parse_args()
    if args.source_root:
        # The HTTP adapter is the local harness. All strategy/helper imports
        # come from the snapshot, not from today's mutable working tree.
        harness_root = Path(__file__).resolve().parent.parent
        sys.path[:] = [str(args.source_root.resolve())] + [
            path for path in sys.path if Path(path or os.getcwd()).resolve() != harness_root
        ]
        # Keep the harness's create_app reference, but do not leak already
        # imported project modules into the strategy's import namespace.
        sys.modules.pop('server', None)
        sys.modules.pop('tools', None)
        importlib.invalidate_caches()
    snake = importlib.import_module(args.module)
    record_lock = threading.Lock()

    def record(event, state, response=None, elapsed=None, error=None):
        entry = dict(event=event, state=state, response=response, elapsed_ms=elapsed, error=error)
        with record_lock:
            with args.record.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def info():
        value = getattr(snake, "info", lambda: {})()
        return {"apiversion": "1", "head": "default", "tail": "default", **value,
                "color": os.environ.get("SNAKE_COLOR", value.get("color", "#38bdf8")),
                "runner_token": os.environ["RUNNER_TOKEN"]}

    def callback(event):
        def handle(state):
            started = time.perf_counter()
            try:
                response = getattr(snake, event, lambda state: None)(state)
                if event == "move" and (not isinstance(response, dict) or
                                        response.get("move") not in ("up", "down", "left", "right")):
                    raise ValueError("move() must return a valid {'move': direction}")
            except Exception:
                record(event, state, elapsed=(time.perf_counter() - started) * 1000,
                       error=traceback.format_exc())
                raise
            record(event, state, response, (time.perf_counter() - started) * 1000)
            return response
        return handle

    app = create_app({"info": info, **{event: callback(event) for event in ("start", "move", "end")}})
    serve_http(app, int(os.environ["PORT"]))


if __name__ == "__main__":
    main()

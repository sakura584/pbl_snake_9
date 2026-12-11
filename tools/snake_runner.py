"""Start only our own servers, verify readiness, and always reap children."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler
import uuid

ROOT = Path(__file__).resolve().parent.parent


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
    process.wait()


def check_port(port):
    with socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", port))
        except OSError as error:
            raise RuntimeError(f"Port {port} is unavailable. Use --port / --opponent-port.") from error

@contextmanager
def snake_server(module, port, log_path, record_path, seed, color, source_root=None):
    check_port(port)
    token = uuid.uuid4().hex
    env = {**os.environ, "PORT": str(port), "RUNNER_TOKEN": token,
           "MATCH_SEED": str(seed), "SNAKE_COLOR": color, "PYTHONUNBUFFERED": "1"}
    options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
               else {"start_new_session": True})
    with log_path.open("w", encoding="utf-8") as log:
        command = [sys.executable, "-m", "tools.snake_server", module, "--record", str(record_path)]
        if source_root:
            command += ["--source-root", str(Path(source_root).resolve())]
        process = subprocess.Popen(command, cwd=ROOT, env=env,
                                   stdout=log, stderr=subprocess.STDOUT, **options)
        try:
            deadline = time.monotonic() + 15
            opener = build_opener(ProxyHandler({}))
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Server {module} exited. See {log_path}")
                try:
                    with opener.open(f"http://127.0.0.1:{port}/", timeout=0.3) as response:
                        if json.load(response).get("runner_token") == token:
                            break
                except (URLError, OSError, ValueError):
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"Server {module} did not become ready. See {log_path}")
                time.sleep(0.05)
            yield process
        finally:
            stop(process)

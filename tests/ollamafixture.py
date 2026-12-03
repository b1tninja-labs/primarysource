"""A fake Ollama server on loopback for tests: real HTTP, invented answers, no model anywhere.

`embed` is a deterministic bag-of-words hash into `DIM` buckets, so texts that share words get near vectors and the
ranking tests can say which passage should win without a model. `read_image` answers with a queue of strings.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DIM = 64
MODELS = {
    "fake-embed": ["embedding"],
    "fake-vision": ["completion", "vision"],
    "fake-text": ["completion"],
}


def vector(text: str) -> list[float]:
    out = [0.0] * DIM
    for word in re.findall(r"\w+", text.lower()):
        out[int.from_bytes(hashlib.sha256(word.encode()).digest()[:2], "big") % DIM] += 1.0
    norm = math.sqrt(sum(x * x for x in out)) or 1.0
    return [x / norm for x in out]


class FakeOllama:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.image_answers: list[str] = []
        self.fail_embed = False
        self.fail_embed_times = 0
        self.fail_embed_code = 500
        self.url = ""


@contextmanager
def serve() -> Iterator[FakeOllama]:
    state = FakeOllama()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            return

        def _send(self, code: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            state.calls.append((self.path, {}))
            if self.path == "/api/tags":
                models = [{"name": name, "capabilities": caps} for name, caps in MODELS.items()]
                self._send(200, {"models": models})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.calls.append((self.path, body))
            if body.get("model") not in MODELS:
                self._send(404, {"error": f"model '{body.get('model')}' not found"})
            elif self.path == "/api/embed":
                if state.fail_embed_times > 0:
                    state.fail_embed_times -= 1
                    self._send(state.fail_embed_code, {"error": 'Post "http://127.0.0.1/tokenize": EOF'})
                elif state.fail_embed:
                    self._send(500, {"error": "the model runner has unexpectedly stopped"})
                else:
                    self._send(200, {"embeddings": [vector(text) for text in body["input"]]})
            elif self.path == "/api/chat":
                answer = state.image_answers.pop(0) if state.image_answers else ""
                self._send(200, {"message": {"role": "assistant", "content": answer}})
            else:
                self._send(404, {"error": "not found"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()

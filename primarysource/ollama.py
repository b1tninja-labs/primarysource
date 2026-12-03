"""A small client for a local Ollama server: embeddings and image-to-text (OCR), standard library only.

Ollama is optional and always local-first. Nothing here is imported by the keyword index, and every failure is a
`LibError` that says what to run, so a missing server degrades a caller to keyword search or to Tesseract instead
of crashing it.

The server is found in this order: `$PRIMARYSOURCE_OLLAMA_URL`, then `$OLLAMA_HOST` (Ollama's own variable, which
may omit the scheme or name `0.0.0.0`), then `http://localhost:11434`. Document text is sent to that server, so a
URL that is not this machine sends it elsewhere; that is the owner's choice and is not second-guessed here.
"""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from primarysource.errors import LibError

DEFAULT_URL = "http://localhost:11434"
URL_VARIABLES = ("PRIMARYSOURCE_OLLAMA_URL", "OLLAMA_HOST")


def server_url(environ: Mapping[str, str] | None = None) -> str:
    """The Ollama base URL named by the environment, without a trailing slash."""
    env = os.environ if environ is None else environ
    for name in URL_VARIABLES:
        value = env.get(name, "").strip()
        if not value:
            continue
        if "://" not in value:
            value = "http://" + value
        # OLLAMA_HOST=0.0.0.0 is a bind address for the server; a client reaches it on loopback.
        value = value.replace("//0.0.0.0", "//localhost", 1)
        return value.rstrip("/")
    return DEFAULT_URL


def _pull_hint(model: str) -> str:
    return f"ollama pull {model}"


class _Transient(Exception):  # noqa: N818 - internal signal, not an error type
    """A failure worth repeating; carries the `LibError` to raise if the repeats run out."""

    def __init__(self, error: LibError) -> None:
        super().__init__(error.message)
        self.error = error


@dataclass(frozen=True, slots=True)
class Ollama:
    """One server. `timeout` is seconds per request; a first call may be slow while the model loads. `retries` and
    `backoff` govern how embeddings are repeated after a transient failure (`_request`)."""

    url: str = DEFAULT_URL
    timeout: float = 120.0
    retries: int = 3
    backoff: float = 2.0

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None, *, timeout: float = 120.0) -> Ollama:
        return cls(server_url(environ), timeout)

    # --- transport -----------------------------------------------------------------------------------------

    def _request(
        self, path: str, body: Mapping[str, Any] | None, *, model: str = "", retry: bool = False
    ) -> dict[str, Any]:
        """One call. With `retry`, a failure that a runner restart explains (a 5xx, or a 400 that reports the
        runner's `EOF`) is repeated up to `retries` more times, waiting `backoff` seconds, then twice that, and so on.
        Only idempotent calls ask for it; a server that is not running at all is not retried."""
        for attempt in range(self.retries + 1 if retry else 1):
            try:
                return self._send(path, body, model)
            except _Transient as transient:
                if attempt >= self.retries:
                    raise transient.error from None
                time.sleep(self.backoff * 2**attempt)
        raise AssertionError("unreachable")  # pragma: no cover

    def _send(self, path: str, body: Mapping[str, Any] | None, model: str) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(  # noqa: S310 - the scheme is checked in __post_init__
            self.url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="GET" if data is None else "POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310 - see above
                raw = response.read()
        except urllib.error.HTTPError as error:
            failure, detail = self._http_error(error, model)
            if error.code >= 500 or (error.code == 400 and "EOF" in detail):
                raise _Transient(failure) from error
            raise failure from error
        except (urllib.error.URLError, OSError) as error:
            raise LibError(
                f"Ollama did not answer at {self.url}: {getattr(error, 'reason', error)}",
                "start it, or set PRIMARYSOURCE_OLLAMA_URL to where it runs",
                "ollama serve",
            ) from error
        try:
            answer = json.loads(raw.decode("utf-8") or "{}")
        except ValueError as error:
            raise LibError(f"Ollama at {self.url} sent something that is not JSON: {error}", "") from error
        if not isinstance(answer, dict):
            raise LibError(f"Ollama at {self.url} answered with {type(answer).__name__}, not an object", "")
        return answer

    def _http_error(self, error: urllib.error.HTTPError, model: str) -> tuple[LibError, str]:
        try:
            detail = str(json.loads(error.read().decode("utf-8")).get("error", ""))
        except (ValueError, AttributeError, OSError):
            detail = ""
        if error.code == 404 and model:
            return LibError(f"Ollama does not have the model {model!r}", "pull it first", _pull_hint(model)), detail
        return LibError(f"Ollama answered {error.code}{': ' + detail if detail else ''}", ""), detail

    def __post_init__(self) -> None:
        if not self.url.startswith(("http://", "https://")):
            raise LibError(f"the Ollama URL {self.url!r} is not http or https", "set PRIMARYSOURCE_OLLAMA_URL")

    # --- what the server has ---------------------------------------------------------------------------------

    def models(self) -> dict[str, dict[str, Any]]:
        """The pulled models by name, each with Ollama's `details` and `capabilities` where it reports them."""
        listing = self._request("/api/tags", None)
        found: dict[str, dict[str, Any]] = {}
        for entry in listing.get("models") or []:
            if isinstance(entry, dict) and entry.get("name"):
                found[str(entry["name"])] = entry
        return found

    def require_model(self, model: str, capability: str) -> None:
        """Refuse before any work if `model` is not pulled or lacks `capability` (`embedding`, `vision`).

        A model that reports no capabilities (an older server) is given the benefit of the doubt."""
        pulled = self.models()
        entry = pulled.get(model) or pulled.get(f"{model}:latest")
        if entry is None:
            raise LibError(f"Ollama does not have the model {model!r}", "pull it first", _pull_hint(model))
        capabilities = entry.get("capabilities")
        if isinstance(capabilities, list) and capabilities and capability not in capabilities:
            raise LibError(
                f"the model {model!r} reports {', '.join(map(str, capabilities))} but not {capability}",
                f"choose a model with the {capability} capability",
            )

    # --- embeddings ------------------------------------------------------------------------------------------

    def embed(self, model: str, texts: Sequence[str], *, num_ctx: int | None = None) -> list[list[float]]:
        """One vector per text, in order. Over-long texts are truncated by the server, not refused."""
        if not texts:
            return []
        body: dict[str, Any] = {"model": model, "input": list(texts), "truncate": True}
        if num_ctx:
            body["options"] = {"num_ctx": int(num_ctx)}
        answer = self._request("/api/embed", body, model=model, retry=True)
        vectors = answer.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            got = len(vectors) if isinstance(vectors, list) else 0
            raise LibError(
                f"Ollama returned {got} vectors for {len(texts)} texts", f"is {model!r} an embedding model?"
            )
        return [[float(x) for x in vector] for vector in vectors]

    # --- image to text ---------------------------------------------------------------------------------------

    def read_image(self, model: str, image: bytes, prompt: str, *, num_ctx: int | None = None) -> str:
        """The text a vision model returns for one image. Temperature 0, no streaming, no reasoning trace."""
        options: dict[str, Any] = {"temperature": 0}
        if num_ctx:
            options["num_ctx"] = int(num_ctx)
        body = {
            "model": model,
            "stream": False,
            "think": False,
            "options": options,
            "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(image).decode("ascii")]}],
        }
        answer = self._request("/api/chat", body, model=model)
        message = answer.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise LibError(f"Ollama returned no text for the image from {model!r}", "is it a vision model?")
        return str(message["content"])

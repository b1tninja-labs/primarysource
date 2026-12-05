"""The Ollama client against a fake server: addressing, errors that name a remedy, embeddings and image reading."""

from __future__ import annotations

import base64
import socket

import pytest
from ollamafixture import DIM, serve

from primarysource.errors import LibError
from primarysource.ollama import DEFAULT_URL, Ollama, server_url


def test_the_url_comes_from_the_environment_in_a_fixed_order() -> None:
    assert server_url({}) == DEFAULT_URL
    assert server_url({"OLLAMA_HOST": "gpu-box:11434"}) == "http://gpu-box:11434"
    assert server_url({"OLLAMA_HOST": "0.0.0.0:11434"}) == "http://localhost:11434"
    both = {"OLLAMA_HOST": "a:1", "PRIMARYSOURCE_OLLAMA_URL": "https://b:2/"}
    assert server_url(both) == "https://b:2"


def test_a_url_that_is_not_http_is_refused() -> None:
    with pytest.raises(LibError):
        Ollama("file:///etc/passwd")


def test_embed_returns_one_vector_per_text_in_order() -> None:
    with serve() as fake:
        client = Ollama(fake.url)
        vectors = client.embed("fake-embed", ["alpha beta", "gamma"], num_ctx=2048)
        assert [len(v) for v in vectors] == [DIM, DIM]
        path, body = fake.calls[-1]
        assert path == "/api/embed"
        assert body["truncate"] is True
        assert body["options"] == {"num_ctx": 2048}
        assert client.embed("fake-embed", []) == []


def test_a_model_that_is_not_pulled_names_the_pull_command() -> None:
    with serve() as fake, pytest.raises(LibError) as caught:
        Ollama(fake.url).embed("nope", ["x"])
    assert caught.value.action == "ollama pull nope"


def test_require_model_checks_presence_and_capability() -> None:
    with serve() as fake:
        client = Ollama(fake.url)
        client.require_model("fake-embed", "embedding")
        with pytest.raises(LibError) as wrong:
            client.require_model("fake-text", "vision")
        assert "vision" in wrong.value.message
        with pytest.raises(LibError) as missing:
            client.require_model("nope", "embedding")
        assert missing.value.action == "ollama pull nope"


def test_a_server_that_is_not_running_says_how_to_start_it() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with pytest.raises(LibError) as caught:
        Ollama(f"http://127.0.0.1:{port}", timeout=2).models()
    assert caught.value.action == "ollama serve"
    assert "PRIMARYSOURCE_OLLAMA_URL" in caught.value.hint


def test_a_server_error_is_reported_with_its_message() -> None:
    with serve() as fake:
        fake.fail_embed = True
        with pytest.raises(LibError) as caught:
            Ollama(fake.url, retries=0).embed("fake-embed", ["x"])
    assert "500" in caught.value.message
    assert "stopped" in caught.value.message


def test_read_image_sends_the_picture_base64_at_temperature_zero() -> None:
    picture = bytes([0x89]) + b"PNGdata"
    with serve() as fake:
        fake.image_answers.append("1 Scope\nInvented text.")
        text = Ollama(fake.url).read_image("fake-vision", picture, "Read this page.")
        _, body = fake.calls[-1]
    assert text == "1 Scope\nInvented text."
    assert body["options"]["temperature"] == 0
    assert body["stream"] is False
    assert body["messages"][0]["images"][0] == base64.b64encode(picture).decode()


def test_embed_repeats_a_transient_failure_then_succeeds() -> None:
    with serve() as fake:
        fake.fail_embed_times = 2
        vectors = Ollama(fake.url, retries=3, backoff=0).embed("fake-embed", ["x"])
        posts = [path for path, _ in fake.calls if path == "/api/embed"]
    assert len(vectors) == 1
    assert len(posts) == 3


def test_embed_gives_up_after_its_retries_and_reports_the_last_error() -> None:
    with serve() as fake:
        fake.fail_embed = True
        with pytest.raises(LibError) as caught:
            Ollama(fake.url, retries=2, backoff=0).embed("fake-embed", ["x"])
        posts = [path for path, _ in fake.calls if path == "/api/embed"]
    assert "500" in caught.value.message
    assert len(posts) == 3


def test_a_client_error_is_not_repeated() -> None:
    with serve() as fake, pytest.raises(LibError):
        Ollama(fake.url, retries=3, backoff=0).embed("nope", ["x"])
    assert [path for path, _ in fake.calls].count("/api/embed") == 1


def test_a_bad_request_that_reports_eof_is_repeated() -> None:
    with serve() as fake:
        fake.fail_embed_times = 1
        fake.fail_embed_code = 400
        Ollama(fake.url, retries=1, backoff=0).embed("fake-embed", ["x"])
        assert [path for path, _ in fake.calls].count("/api/embed") == 2


def test_image_reading_is_not_repeated() -> None:
    with serve() as fake:
        fake.fail_embed_times = 0
        Ollama(fake.url, retries=3, backoff=0).read_image("fake-vision", b"\xff\xd8\xffx", "p")
        assert [path for path, _ in fake.calls].count("/api/chat") == 1

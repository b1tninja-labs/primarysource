"""cavp fetches a pinned set the first time a ref names it, unless offline or read-only. Nothing touches the network:
`importer.download` is replaced by a fake that serves invented bytes."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from primarysource.cavp import importer, tools
from primarysource.cavp.model import Store, sha256_bytes
from primarysource.errors import LibError
from primarysource.settings import NetworkDisabled

RSP = b"# invented\n\n[P-256,SHA-256]\n\nMsg = aa\nQx = 01\nResult = P\n"


def _archive() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("d/SigVer.rsp", RSP)
    return buf.getvalue()


ARCHIVE = _archive()
URL = "https://example.invalid/z.zip"
SOURCE = importer.Source("cavp/test/SigVer.rsp", "cavp", "ECDSA", URL, sha256_bytes(ARCHIVE), "d/SigVer.rsp")
REF = "nist:cavp/test/SigVer.rsp"


class Net:
    def __init__(self, body: bytes = ARCHIVE) -> None:
        self.body = body
        self.calls: list[str] = []

    def __call__(self, url: str, opener: object = None) -> bytes:
        self.calls.append(url)
        return self.body


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Net:
    fake = Net()
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(importer, "load_sources", lambda path=None: (SOURCE,))
    monkeypatch.setattr(importer, "download", fake)
    return fake


def test_download_obeys_the_network_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    with pytest.raises(NetworkDisabled, match="offline"):
        importer.download("https://example.invalid/x")
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    with pytest.raises(NetworkDisabled, match="read-only"):
        importer.download("https://example.invalid/x")


def test_first_use_fetches_the_named_set_then_answers(net: Net, tmp_path: Path) -> None:
    store = Store(tmp_path / "s")
    text = tools.read(store, f"{REF}#[P-256,SHA-256]/1")
    assert "Qx = 01" in text and net.calls == [URL]


def test_first_use_of_sets_with_nothing_held_fetches_all(net: Net, tmp_path: Path) -> None:
    assert "cavp/test/SigVer.rsp" in tools.sets(Store(tmp_path / "s"))


def test_a_second_call_does_not_fetch_again(net: Net, tmp_path: Path) -> None:
    store = Store(tmp_path / "s")
    tools.cite(store, REF)
    tools.groups(store, REF)
    tools.sets(store)
    assert net.calls == [URL]


@pytest.mark.parametrize("env", [("PRIMARYSOURCE_NETWORK", "offline"), ("PRIMARYSOURCE_READONLY", "1")])
def test_offline_and_read_only_leave_not_imported_with_its_hint(
    net: Net, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, env: tuple[str, str]
) -> None:
    monkeypatch.setenv(*env)
    with pytest.raises(LibError, match="no vector sets imported") as failed:
        tools.read(Store(tmp_path / "s"), REF)
    assert "cavp fetch cavp/ecdsa/SigVer.rsp" in failed.value.hint
    assert net.calls == []


def test_a_failing_fetch_leaves_the_original_error_and_no_store(net: Net, tmp_path: Path) -> None:
    net.body = b"not the pinned bytes"
    store = Store(tmp_path / "s")
    with pytest.raises(LibError, match="no vector sets imported"):
        tools.read(store, REF)
    assert store.entries() == []


def test_an_unlisted_set_is_not_fetched(net: Net, tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no vector sets imported"):
        tools.read(Store(tmp_path / "s"), "nist:cavp/other/File.rsp")
    assert net.calls == []


def test_a_held_store_is_not_topped_up_by_a_search(net: Net, tmp_path: Path) -> None:
    store = Store(tmp_path / "s")
    tools.cite(store, REF)
    net.calls.clear()
    with pytest.raises(LibError, match="no vector set 'cavp/other/File.rsp'"):
        tools.read(store, "nist:cavp/other/File.rsp")
    assert net.calls == []

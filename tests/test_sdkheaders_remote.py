"""sdkheaders: the public-source catalogue, the preview-then-confirm fetch and the archive import.

Nothing touches a network: the transports are fakes, and the archive is a zip of invented headers built in memory.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.sdkheaders import library, remote, store

VAR = "PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS"
BODY = b"#define GADGET_ONE 1\n// Make one.\nint GadgetMake(void);\n"
URL = "https://files.invalid/gadget/gadget.h"
SOURCE = remote.Source("gadget", "invented", URL, ("files.invalid",), "header", "invented")


class Server:
    def __init__(self, robots: bytes = b"User-agent: *\nAllow: /\n", head_status: int = 200) -> None:
        self.requests: list[str] = []
        self.robots = robots
        self.head_status = head_status

    def get(self, url: str, max_bytes: int) -> bytes:
        self.requests.append(f"GET {url}")
        return self.robots if url.endswith("/robots.txt") else BODY

    def head(self, url: str) -> tuple[int, int | None]:
        self.requests.append(f"HEAD {url}")
        return self.head_status, len(BODY)

    def fetcher(self) -> Fetcher:
        return Fetcher(
            ("files.invalid",),
            self.get,
            head=self.head,
            min_interval=0,
            sleep=lambda _: None,
            collection="sdkheaders",
            environ={},
            robots=True,
        )


def test_the_catalogue_lists_and_contacts_nobody() -> None:
    text = remote.listing()
    assert "ms-webauthn" in text and "nuget-wdk" in text
    assert all(not remote.is_pinned_url(s) for s in remote.SOURCES)  # no commit or version is chosen yet
    with pytest.raises(LibError, match="nope"):
        remote.by_id("nope")


def test_a_source_without_a_final_url_cannot_be_previewed_or_downloaded(tmp_path: Path) -> None:
    server = Server()
    with pytest.raises(LibError, match="no final URL"):
        remote.preview(remote.SOURCES[0], server.fetcher(), tmp_path)
    with pytest.raises(LibError, match="no final URL"):
        remote.download(remote.SOURCES[0], tmp_path, server.fetcher())
    assert server.requests == []


def test_a_preview_reads_robots_then_asks_head_and_downloads_nothing(tmp_path: Path) -> None:
    server = Server()
    text = remote.preview(SOURCE, server.fetcher(), tmp_path)
    assert f"{len(BODY):,} bytes" in text and "nothing was downloaded" in text
    assert server.requests == ["GET https://files.invalid/robots.txt", f"HEAD {URL}"]
    assert not (tmp_path / remote.DOWNLOADS).exists()


def test_a_refusing_host_ends_the_preview_without_another_route(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="HTTP 403"):
        remote.preview(SOURCE, Server(head_status=403).fetcher(), tmp_path)
    closed = Server(robots=b"User-agent: *\nDisallow: /\n")
    with pytest.raises(LibError, match="robots.txt disallows"):
        remote.preview(SOURCE, closed.fetcher(), tmp_path)
    assert not any(r.startswith("HEAD") for r in closed.requests)


def test_an_unpinned_download_needs_first_and_then_records_and_enforces_its_pin(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no pinned size"):
        remote.download(SOURCE, tmp_path, Server().fetcher())
    saved = remote.download(SOURCE, tmp_path, Server().fetcher(), first=True)
    assert saved.read_bytes() == BODY
    pin = remote.pin_of(SOURCE, tmp_path)
    assert pin is not None and pin.sha256 == hashlib.sha256(BODY).hexdigest()
    again = remote.download(SOURCE, tmp_path, Server().fetcher())
    assert again == saved


def test_a_download_that_differs_from_its_pin_is_discarded(tmp_path: Path) -> None:
    pinned = dataclasses.replace(SOURCE, size=len(BODY), sha256="0" * 64)
    with pytest.raises(LibError, match="the pin says"):
        remote.download(pinned, tmp_path, Server().fetcher())
    assert not (tmp_path / remote.DOWNLOADS).exists()


def test_a_first_download_is_capped(tmp_path: Path) -> None:
    class Big(Server):
        def get(self, url: str, max_bytes: int) -> bytes:
            return (
                super().get(url, max_bytes) + b"x" * (max_bytes + 1)
                if not url.endswith("robots.txt")
                else self.robots
            )

    with pytest.raises(LibError, match="larger than"):
        remote.download(SOURCE, tmp_path, Big().fetcher(), first=True, max_bytes=10)


def _package(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
    return buffer.getvalue()


def test_an_archive_is_read_without_unpacking_and_keeps_a_manifest_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(VAR, "1")
    home = tmp_path / "home"
    monkeypatch.setenv("PRIMARYSOURCE_SDKHEADERS_HOME", str(home))
    package = tmp_path / "gadget.nupkg"
    package.write_bytes(
        _package({"c/include/um/gadget.h": BODY, "c/include/winrt/skip.h": b"#define SKIP 1\n", "readme.txt": b"x"})
    )
    done = store.import_archive(home, package, version="gadget-1.0", prefix="c/include/")
    assert (done.files, done.declarations) == (1, 2)
    assert "Make one." in library.read("sdkheaders:gadget.h§GadgetMake", home=home)
    record = store.read_record(home)["versions"]["gadget-1.0"]
    assert len(record["manifest_sha256"]) == 64
    assert sorted(p.name for p in tmp_path.iterdir()) == ["gadget.nupkg", "home"]  # nothing unpacked beside it


def test_an_archive_member_that_climbs_out_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VAR, "1")
    package = tmp_path / "bad.zip"
    package.write_bytes(_package({"../evil.h": BODY}))
    with pytest.raises(LibError, match="member named"):
        store.import_archive(tmp_path / "home", package, version="bad-1")


def test_the_import_of_an_archive_is_gated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)
    package = tmp_path / "a.zip"
    package.write_bytes(_package({"a.h": BODY}))
    with pytest.raises(LibError, match=VAR):
        store.import_archive(tmp_path / "home", package, version="a-1")

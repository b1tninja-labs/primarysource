"""`secureboot`: the pinned catalogue, the verified fetch and the import, over invented text and a fake transport.

No test here touches the network: a fixture makes every socket connection and every urllib open an error, and the
fetcher is given an in-memory transport. No test uses real specification text.
"""

from __future__ import annotations

import asyncio
import gzip
import io
import json
import re
import socket
import tarfile
import tomllib
import urllib.request
from collections.abc import Callable
from pathlib import Path

import pytest

from primarysource import registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, check_url
from primarysource.pkgdocs import fetch
from primarysource.secureboot import cli, fetcher
from primarysource.secureboot.catalogue import (
    ARCHIVE_HOST,
    RAW_HOST,
    TREES,
    FileEntry,
    TreeInfo,
    TreeLicence,
    build_spec,
    doc_id,
    read_plain,
)
from primarysource.secureboot.library import SecureBootLibrary

ROOT = Path(__file__).resolve().parents[1]
COMMIT_A = "a" * 40
COMMIT_B = "b" * 40
ALPHA = b"# Alpha widget\n\nAn invented widget has two cogs.\n\n## Cog table\n\nCogs turn when the crank turns.\n"
BETA = (
    b"---\ntitle: Beta page\n---\n\n# Beta\n\nThe beta page names the sprocket.\n\n"
    b"## Sprocket\n\nOne sprocket per cog.\n"
)
SCHEMA = ("{\n" + "".join(f'  "field{i}": {i},\n' for i in range(100)) + '  "last": 0\n}\n').encode()
LICENCE = b"Invented licence\n\nDo as you like with this invented text.\n"
RAW_FILES = {"docs/alpha.md": ALPHA, "docs/beta.md": BETA, "LICENSE": LICENCE}
ARCHIVE_FILES = {"model/gamma.md": b"# Gamma\n\nGamma is invented and has one lever.\n", "schema/thing.json": SCHEMA}
NO_ENV: dict[str, str] = {}


def _entries(files: dict[str, bytes]) -> tuple[FileEntry, ...]:
    return tuple(FileEntry(p, len(d), fetcher.git_blob_sha1(d)) for p, d in sorted(files.items()))


def _info(name: str, route: str, files: dict[str, bytes], licence: TreeLicence, commit: str) -> TreeInfo:
    return TreeInfo(
        name,
        f"{name} title",
        f"Invented {name} 1.0",
        "the invented holders",
        f"inventors/{name}",
        commit,
        "v1.0",
        "2026-01-02",
        route,
        _entries(files),
        licence,
    )


RAW = _info("rawtree", "raw", RAW_FILES, TreeLicence("Community-Spec-1.0", "LICENSE says so", True), COMMIT_A)
ARCH = _info("archtree", "archive", ARCHIVE_FILES, TreeLicence("Apache-2.0", "LICENSE says so", False), COMMIT_B)
INFOS = {"rawtree": RAW, "archtree": ARCH}
INVENTED = build_spec(INFOS)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test that reached the network would fail here, not pass by luck."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the test touched the network")

    real_connect = socket.socket.connect

    def connect(sock: socket.socket, address: object) -> None:
        if isinstance(address, tuple) and address and address[0] in ("127.0.0.1", "::1"):
            real_connect(sock, address)  # asyncio's own self-pipe on Windows
            return
        refuse()

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", refuse)


def _tarball(files: dict[str, bytes], top: str, extra: Callable[[tarfile.TarFile], None] | None = None) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        for name, data in sorted(files.items()):
            member = tarfile.TarInfo(f"{top}/{name}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
        if extra:
            extra(archive)
    return gzip.compress(out.getvalue(), mtime=0)


def _served() -> dict[str, bytes]:
    served = {fetcher.raw_url(RAW, p): d for p, d in RAW_FILES.items()}
    served[fetcher.archive_url(ARCH)] = _tarball(ARCHIVE_FILES, f"inventors-archtree-{COMMIT_B[:7]}")
    return served


class Transport:
    """A fake transport: a table of URL to body, and a record of every request."""

    def __init__(self, served: dict[str, bytes]) -> None:
        self.served = served
        self.seen: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.seen.append(url)
        if url not in self.served:
            raise LibError(f"{url}: HTTP 404", "no route in the fake")
        return self.served[url][: max_bytes + 1]


class Clock:
    """A clock the fetcher's sleep advances, so pacing is measured, not waited for."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _client(served: dict[str, bytes]) -> tuple[Fetcher, Transport, Clock]:
    transport = Transport(served)
    clock = Clock()
    client = fetcher.make_fetcher(transport, clock=clock, sleep=clock.sleep, environ=NO_ENV)
    return client, transport, clock


def _library(tmp_path: Path) -> SecureBootLibrary:
    return SecureBootLibrary(INVENTED, tmp_path, INFOS)


# -- the catalogue ------------------------------------------------------------------------------------------------


def test_the_catalogue_pins_four_trees_to_release_tags_full_commits_and_every_file_to_a_blob_sha() -> None:
    assert list(TREES) == ["shim", "secureboot-objects", "fwupd", "edk2-secboot"]
    counts = {name: len(info.files) for name, info in TREES.items()}
    assert counts == {"shim": 26, "secureboot-objects": 32, "fwupd": 8, "edk2-secboot": 16}
    assert {n: i.label for n, i in TREES.items()} == {
        "shim": "16.1",
        "secureboot-objects": "v1.7.2",
        "fwupd": "2.1.10",
        "edk2-secboot": "edk2-stable202611",
    }
    for info in TREES.values():
        assert re.fullmatch(r"[0-9a-f]{40}", info.commit) and info.route == "raw"
        assert len({f.path for f in info.files}) == len(info.files)
        for entry in info.files:
            assert re.fullmatch(r"[0-9a-f]{40}", entry.blob) and entry.size >= 0
            assert not entry.path.startswith("/") and ".." not in entry.path.split("/") and "\\" not in entry.path
    assert {n: i.total_bytes for n, i in TREES.items()} == {
        "shim": 272_188,
        "secureboot-objects": 2_612_454,
        "fwupd": 41_054,
        "edk2-secboot": 272_104,
    }


def test_the_catalogue_leaves_out_binaries_and_the_revocation_list_repository() -> None:
    paths = [f.path for i in TREES.values() for f in i.files]
    assert not [p for p in paths if p.endswith((".bin", ".der", ".efiauth2", ".efi", ".crt", ".p7b"))]
    assert not [
        p
        for p in paths
        if p.startswith(("Cryptlib/", "lib/", "gnu-efi/", "test-data/", "HighConfidenceBuckets/"))
        and not p.endswith("README.md")
    ]
    assert "dbx-firmware" not in {i.repo.rsplit("/", 1)[-1] for i in TREES.values()}
    assert {i.repo for i in TREES.values()} == {
        "rhboot/shim",
        "microsoft/secureboot_objects",
        "fwupd/fwupd",
        "tianocore/edk2",
    }


def test_each_tree_carries_its_licence_file_and_every_pinned_document_id_is_unique() -> None:
    licence_files = {
        "shim": "COPYRIGHT",
        "secureboot-objects": "License.txt",
        "fwupd": "COPYING",
        "edk2-secboot": "License.txt",
    }
    for name, path in licence_files.items():
        assert path in TREES[name].paths
    ids = [doc_id(i.name, f.path) for i in TREES.values() for f in i.files]
    assert len(ids) == len(set(ids)) == 82
    assert doc_id("shim", "SBAT.md") == "shim/SBAT"
    assert doc_id("edk2-secboot", "MdePkg/Include/Guid/ImageAuthentication.h") == (
        "edk2-secboot/MdePkg/Include/Guid/ImageAuthentication.h"
    )


def test_each_tree_names_its_licence_and_a_citation_credit() -> None:
    assert {n: i.licence.spdx for n, i in TREES.items()} == {
        "shim": "BSD-2-Clause",
        "secureboot-objects": "BSD-2-Clause-Patent",
        "fwupd": "LGPL-2.1",
        "edk2-secboot": "BSD-2-Clause-Patent",
    }
    for info in TREES.values():
        assert info.licence.evidence and info.licence.credit_required
        assert info.repo in info.credit() and info.commit[:12] in info.credit() and info.label in info.credit()


def test_every_url_the_catalogue_can_produce_is_on_the_allowed_hosts() -> None:
    urls = [fetcher.raw_url(i, f.path) for i in TREES.values() for f in i.files]
    assert len(urls) == 82
    for url in urls:
        check_url(url, fetcher.HOSTS)
        assert url.startswith(f"https://{RAW_HOST}/")
    assert not [u for u in urls if "//github.com" in u or "/archive/" in u or "/tarball/" in u or "/zipball/" in u]


def test_the_collection_is_registered_with_an_extra_a_home_variable_and_its_tools() -> None:
    assert registry.BUILTIN["secureboot"] == "primarysource.secureboot:COLLECTION"
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]
    assert extras["secureboot"] == []
    from primarysource.home import collection_home

    assert collection_home("secureboot", environ={"PRIMARYSOURCE_SECUREBOOT_HOME": "/x/y"}) == Path("/x/y")
    pytest.importorskip("mcp")
    from primarysource.secureboot.server import server

    names = [t.name for t in asyncio.run(server.list_tools())]
    assert names == [f"secureboot_{n}" for n in ("read", "outline", "search", "cite", "docs", "status", "skipped")]


def test_a_blob_sha_is_what_git_hash_object_prints() -> None:
    assert fetcher.git_blob_sha1(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    assert fetcher.git_blob_sha1(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


# -- the fetch ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/inventors/rawtree/archive/aaaa.tar.gz",
        "https://github.com/inventors/rawtree/raw/aaaa/LICENSE",
        "https://api.github.com/repos/inventors/rawtree/tarball/aaaa",
        "https://example.invalid/LICENSE",
        "https://raw.githubusercontent.com.evil.invalid/x",
        "http://raw.githubusercontent.com/inventors/rawtree/aaaa/LICENSE",
        "https://user@raw.githubusercontent.com/inventors/rawtree/aaaa/LICENSE",
        "https://raw.githubusercontent.com:8443/inventors/rawtree/aaaa/LICENSE",
    ],
)
def test_the_fetcher_refuses_github_dot_com_and_every_host_not_listed_before_a_request(url: str) -> None:
    client, transport, _ = _client(_served())
    with pytest.raises(LibError, match="refusing"):
        client.get(url, 1000)
    assert transport.seen == []


def test_a_raw_tree_is_fetched_file_by_file_at_one_request_per_second_and_verified() -> None:
    client, transport, clock = _client(_served())
    start = clock.now
    files = fetcher.fetch_files(RAW, client)
    assert files == RAW_FILES
    assert transport.seen == [fetcher.raw_url(RAW, e.path) for e in RAW.files]
    assert client.requests == 3 and clock.sleeps == [1.0, 1.0] and clock.now - start == 2.0
    assert all(u.startswith(f"https://{RAW_HOST}/inventors/rawtree/{COMMIT_A}/") for u in transport.seen)


def test_an_archive_tree_is_one_request_to_codeload_and_keeps_only_the_listed_files() -> None:
    served = _served()
    served[fetcher.archive_url(ARCH)] = _tarball(
        ARCHIVE_FILES | {"model/unlisted.md": b"# Not pinned\n"},
        f"inventors-archtree-{COMMIT_B[:7]}",
        extra=lambda tar: tar.addfile(tarfile.TarInfo(f"x-{COMMIT_B[:7]}/../escape.md")),
    )
    client, transport, _ = _client(served)
    assert fetcher.fetch_files(ARCH, client) == ARCHIVE_FILES
    assert transport.seen == [f"https://{ARCHIVE_HOST}/inventors/archtree/tar.gz/{COMMIT_B}"]


def test_a_file_with_the_right_size_and_the_wrong_blob_sha_is_refused() -> None:
    served = _served()
    served[fetcher.raw_url(RAW, "docs/alpha.md")] = ALPHA.replace(b"cogs", b"cobs")
    client, _, _ = _client(served)
    with pytest.raises(LibError, match=r"docs/alpha\.md has git blob sha1"):
        fetcher.fetch_files(RAW, client)


def test_a_shorter_file_a_longer_file_and_a_missing_file_are_each_refused_by_name() -> None:
    for body, message in ((ALPHA[:-3], "is .* bytes, not the"), (ALPHA + b"x", "larger than"), (None, "HTTP 404")):
        served = _served()
        if body is None:
            del served[fetcher.raw_url(RAW, "docs/alpha.md")]
        else:
            served[fetcher.raw_url(RAW, "docs/alpha.md")] = body
        client, _, _ = _client(served)
        with pytest.raises(LibError, match=message):
            fetcher.fetch_files(RAW, client)


def test_an_archive_missing_a_pinned_file_or_altered_in_one_is_refused() -> None:
    for files in (
        {"model/gamma.md": ARCHIVE_FILES["model/gamma.md"]},
        ARCHIVE_FILES | {"model/gamma.md": b"# Gamma\n\nGamma is invented and has two levers.\n"},
    ):
        served = {fetcher.archive_url(ARCH): _tarball(files, "top")}
        client, _, _ = _client(served)
        with pytest.raises(LibError, match=r"model/gamma\.md|schema/thing\.json"):
            fetcher.fetch_files(ARCH, client)


def test_an_archive_over_the_ceiling_is_refused_not_read() -> None:
    served = {fetcher.archive_url(ARCH): b"\x1f\x8b" + b"0" * (fetcher.MAX_ARCHIVE_BYTES + 10)}
    client, _, _ = _client(served)
    with pytest.raises(LibError, match="larger than"):
        fetcher.fetch_files(ARCH, client)


def test_the_network_settings_forbid_a_fetch_before_a_request() -> None:
    transport = Transport(_served())
    client = fetcher.make_fetcher(transport, environ={"PRIMARYSOURCE_NETWORK": "offline"})
    with pytest.raises(LibError, match="offline"):
        fetcher.fetch_files(RAW, client)
    assert transport.seen == []


# -- the readers --------------------------------------------------------------------------------------------------


def test_code_files_are_blocks_of_lines_and_a_licence_is_blocks_of_paragraphs() -> None:
    code = read_plain(SCHEMA, "t/schema", "thing.json", by_lines=True)
    assert [len(u.split("\n")) for u in code.sections[0].units] == [40, 40, 23]
    prose = read_plain(LICENCE, "t/LICENSE", "LICENSE", by_lines=False)
    assert prose.sections[0].units == ("Invented licence", "Do as you like with this invented text.")
    assert read_plain(b"", "t/empty", "empty", by_lines=True).sections == ()
    with pytest.raises(LibError, match="UTF-8"):
        read_plain(b"\xff\xfe", "t/bad", "bad", by_lines=True)


def test_source_and_data_files_are_read_in_line_blocks_and_prose_files_in_paragraphs() -> None:
    from primarysource.secureboot.catalogue import CODE_SUFFIXES, _read

    text = ("/* invented header */\n" + "".join(f"#define INVENTED_{i} {i}\n" for i in range(60))).encode()
    for suffix in CODE_SUFFIXES:
        doc = _read(f"inventors/thing{suffix}", text, f"t/thing{suffix}")
        assert [len(u.split("\n")) for u in doc.sections[0].units] == [40, 21], suffix
    for name in ("COPYRIGHT", "License.txt", "SbatLevel_Variable.txt"):
        doc = _read(name, b"First invented paragraph.\n\nSecond one.\n", f"t/{name}")
        assert doc.sections[0].units == ("First invented paragraph.", "Second one."), name
    assert _read("Readme.md", b"# Title\n\nBody text.\n", "t/Readme").title == "Title"


def test_a_tree_selects_exactly_its_pinned_paths() -> None:
    include = INVENTED.trees[0].include
    assert include("docs/alpha.md") and not include("docs/other.md") and not include("../docs/alpha.md")


# -- the import ---------------------------------------------------------------------------------------------------


def test_the_import_installs_both_routes_verifies_them_and_reads_by_ref(tmp_path: Path) -> None:
    client, transport, _ = _client(_served())
    library = _library(tmp_path)
    reports = library.import_edition(fetcher=client)
    assert [(r.tree, r.docs, r.pinned) for r in reports] == [("rawtree", 3, True), ("archtree", 2, True)]
    assert reports[0].files_sha256 == fetch.manifest_digest(RAW_FILES)
    assert len(transport.seen) == 4
    record = json.loads((reports[0].path / "edition.json").read_text(encoding="utf-8"))
    assert record["pinned_files"] == 3 and "blob sha1" in record["verified"]
    assert record["licence"]["spdx"] == "Community-Spec-1.0" and RAW.commit[:12] in record["licence"]["credit"]
    assert "two cogs" in library.read("secureboot:rawtree/docs/alpha§Alpha widget")
    assert "one sprocket" in library.read("rawtree/docs/beta§Sprocket").lower()
    assert "Do as you like" in library.read("rawtree/LICENSE")
    assert "secureboot:archtree/model/gamma" in library.search("lever")
    shown = library.read("archtree/schema/thing.json")
    assert '"field0": 0' in shown
    listing = library.docs()
    assert "rawtree/docs/beta  Beta page" in listing and "archtree/schema/thing.json" in listing


def test_a_citation_carries_the_trees_licence_and_the_credit_a_licence_requires(tmp_path: Path) -> None:
    client, _, _ = _client(_served())
    library = _library(tmp_path)
    library.import_edition(fetcher=client)
    cited = library.cite("rawtree/docs/alpha§Cog table")
    assert "licence Community-Spec-1.0; attribution required: Invented rawtree 1.0, the invented holders" in cited
    assert f"retrieved from github.com/inventors/rawtree at v1.0 ({COMMIT_A[:12]})" in cited
    read = library.read("rawtree/docs/alpha§Cog table")
    assert "attribution required: Invented rawtree 1.0" in read.split("cite:", 1)[1]
    assert "licence Apache-2.0; credit: Invented archtree 1.0" in library.cite("archtree/model/gamma")
    assert "attribution required" in library.outline("rawtree/docs/alpha")
    status = library.status()
    assert "rawtree: Community-Spec-1.0 (attribution required); 3 files" in status
    assert "archtree: Apache-2.0 (notice only); 2 files" in status and "evidence: LICENSE says so" in status


def test_a_source_that_is_not_the_pin_installs_nothing(tmp_path: Path) -> None:
    served = _served()
    served[fetcher.raw_url(RAW, "LICENSE")] = LICENCE.replace(b"Do as", b"Do As")
    client, _, _ = _client(served)
    library = _library(tmp_path)
    with pytest.raises(LibError, match="blob sha1"):
        library.import_edition("rawtree", fetcher=client)
    assert not (tmp_path / "secureboot" / "rawtree").exists()
    with pytest.raises(LibError, match="not imported"):
        library.docs()


def test_a_downloaded_repository_tarball_imports_through_the_same_check(tmp_path: Path) -> None:
    good = tmp_path / "good.tar.gz"
    good.write_bytes(_tarball(ARCHIVE_FILES, "whatever-top"))
    library = _library(tmp_path / "home")
    [report] = library.import_edition("archtree", archive=str(good))
    assert report.docs == 2 and "Gamma" in library.read("archtree/model/gamma")
    bad = tmp_path / "bad.tar.gz"
    bad.write_bytes(_tarball(ARCHIVE_FILES | {"schema/thing.json": SCHEMA + b" "}, "whatever-top"))
    with pytest.raises(LibError, match="thing.json"):
        library.import_edition("archtree", archive=str(bad))
    with pytest.raises(LibError, match="no file at"):
        library.import_edition("archtree", archive=str(tmp_path / "absent.tar.gz"))


def test_import_arguments_are_checked_before_any_request(tmp_path: Path) -> None:
    client, transport, _ = _client(_served())
    library = _library(tmp_path)
    with pytest.raises(LibError, match="no tree named"):
        library.import_edition("nope", fetcher=client)
    with pytest.raises(LibError, match="--archive needs --tree"):
        library.import_edition(archive=str(tmp_path / "x.tar"), fetcher=client)
    with pytest.raises(LibError, match="not the pinned edition"):
        library.import_edition("rawtree", commit="deadbeef", fetcher=client)
    for loose in ("", "a", "aaaaaa", "V1.0", "v1"):
        with pytest.raises(LibError, match="not the pinned edition"):
            library.import_edition("rawtree", commit=loose, fetcher=client)
    assert transport.seen == []
    [report] = library.import_edition("rawtree", commit=COMMIT_A[:7], fetcher=client)
    assert report.label == "v1.0"
    [report] = library.import_edition("rawtree", commit="v1.0", fetcher=client)
    assert report.label == "v1.0"


def test_the_import_help_and_the_read_commands_make_no_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["import", "--help"])
    assert stopped.value.code == 0
    monkeypatch.setenv("PRIMARYSOURCE_SECUREBOOT_HOME", str(tmp_path))
    assert cli.main(["status"]) == 0
    assert "Secure Boot support material" in capsys.readouterr().out
    assert cli.main(["docs"]) == 1
    assert "not imported" in capsys.readouterr().err

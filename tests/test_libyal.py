"""`libyal`: the pinned catalogue, the verified fetch and the import, over invented text and a fake transport.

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

from primarysource import libyal, registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, check_url
from primarysource.libyal import cli, fetcher
from primarysource.libyal.catalogue import (
    ARCHIVE_HOST,
    RAW_HOST,
    SLUGS,
    TREES,
    FileEntry,
    TreeInfo,
    TreeLicence,
    build_spec,
    doc_id,
)
from primarysource.libyal.catalogue import (
    LICENCE as COLLECTION_LICENCE,
)
from primarysource.libyal.library import LibyalLibrary
from primarysource.pkgdocs import fetch

ROOT = Path(__file__).resolve().parents[1]
COMMIT_A = "a" * 40
COMMIT_B = "b" * 40
ALPHA = b"= Alpha widget\n\nAn invented widget has two cogs.\n\n== Cog table\n\nCogs turn when the crank turns.\n"
BETA = b"= Beta page\n\nThe beta page names the sprocket.\n\n== Sprocket\n\nOne sprocket per cog.\n"
SCHEMA = ("{\n" + "".join(f'  "field{i}": {i},\n' for i in range(100)) + '  "last": 0\n}\n').encode()
LICENCE = b"Invented licence\n\nDo as you like with this invented text.\n"
RAW_FILES = {"docs/alpha.asciidoc": ALPHA, "docs/beta.asciidoc": BETA, "docs/notice.asciidoc": LICENCE}
ARCHIVE_FILES = {
    "model/gamma.asciidoc": b"= Gamma\n\nGamma is invented and has one lever.\n",
    "model/delta.asciidoc": SCHEMA,
}
NO_ENV: dict[str, str] = {}
NOTICES = {"docs/alpha.asciidoc": "Copyright (C) 2001-2002, An Inventor"}


def _entries(files: dict[str, bytes]) -> tuple[FileEntry, ...]:
    return tuple(FileEntry(p, len(d), fetcher.git_blob_sha1(d), NOTICES.get(p, "")) for p, d in sorted(files.items()))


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


def _library(tmp_path: Path) -> LibyalLibrary:
    return LibyalLibrary(INVENTED, tmp_path, INFOS)


# -- the catalogue ------------------------------------------------------------------------------------------------


def test_the_catalogue_pins_thirteen_repositories_to_full_commits_and_every_file_to_a_blob_sha() -> None:
    assert list(TREES) == [
        "libfsntfs",
        "libewf",
        "libvhdi",
        "libfvde",
        "libvmdk",
        "libqcow",
        "libbde",
        "libmodi",
        "libfsapfs",
        "libfsext",
        "libfsfat",
        "libluksde",
        "libvslvm",
    ]
    counts = {name: len(info.files) for name, info in TREES.items()}
    assert counts["libewf"] == 2 and counts["libvhdi"] == 2 and sum(counts.values()) == 15
    assert sum(i.total_bytes for i in TREES.values()) == 1_036_196
    for name, info in TREES.items():
        assert re.fullmatch(r"[0-9a-f]{40}", info.commit) and info.route == "raw"
        assert info.repo == f"libyal/{name}" and re.fullmatch(r"2026-12-\d\d", info.date)
        assert len({f.path for f in info.files}) == len(info.files)
        for entry in info.files:
            assert re.fullmatch(r"[0-9a-f]{40}", entry.blob) and entry.size > 0
            assert entry.path.startswith("documentation/") and entry.path.endswith(".asciidoc")
            assert ".." not in entry.path.split("/") and "\\" not in entry.path


def test_only_documents_whose_header_was_read_are_listed_and_the_source_and_keramics_are_not() -> None:
    paths = [f.path for i in TREES.values() for f in i.files]
    assert not [p for p in paths if p.startswith(("COPYING", "src/", "libyal/")) or p.endswith((".c", ".h", ".am"))]
    assert "keramics" not in {i.repo.rsplit("/", 1)[-1] for i in TREES.values()}
    assert {i.repo for i in TREES.values()} == {f"libyal/{n}" for n in TREES}


def test_every_file_carries_its_copyright_notice_and_every_document_id_is_unique_and_short() -> None:
    for info in TREES.values():
        for entry in info.files:
            assert re.fullmatch(r"Copyright \(C\) \d{4}-\d{4}, .*Joachim Metz", entry.notice), entry.path
    ids = [doc_id(i.name, f.path) for i in TREES.values() for f in i.files]
    assert len(ids) == len(set(ids)) == 15
    assert doc_id("libfsntfs", "documentation/New Technologies File System (NTFS).asciidoc") == "libfsntfs/ntfs"
    assert doc_id("libewf", "documentation/Expert Witness Compression Format 2 (EWF2).asciidoc") == "libewf/ewf2"
    assert (
        doc_id("libvhdi", "documentation/Virtual Hard Disk version 2 (VHDX) image format.asciidoc") == "libvhdi/vhdx"
    )
    assert all(" " not in i and "(" not in i for i in ids)
    assert SLUGS.keys() == {Path(f.path).stem for i in TREES.values() for f in i.files}, (
        "a pinned file without a short name"
    )


def test_each_tree_is_gfdl_with_no_gate_and_a_citation_credit_naming_the_file_notice() -> None:
    assert COLLECTION_LICENCE.spdx == "GFDL-1.3-or-later" and COLLECTION_LICENCE.redistribute == "layer"
    assert not libyal.SPEC.gated_trees
    for info in TREES.values():
        assert info.licence.spdx == "GFDL-1.3-or-later" and info.licence.credit_required
        assert "no Invariant Sections" in info.licence.evidence
        assert info.repo in info.credit() and info.commit[:12] in info.credit()
        first = info.files[0]
        assert first.notice in info.credit(first.path) and first.notice not in info.credit()
    fvde = TREES["libfvde"].files[0].notice
    assert "Omar Choudary and Joachim Metz" in fvde


def test_every_url_the_catalogue_can_produce_is_on_the_allowed_hosts() -> None:
    urls = [fetcher.raw_url(i, f.path) for i in TREES.values() for f in i.files]
    assert len(urls) == 15
    for url in urls:
        check_url(url, fetcher.HOSTS)
        assert url.startswith(f"https://{RAW_HOST}/")
    assert not [u for u in urls if "//github.com" in u or "/archive/" in u or "/tarball/" in u or "/zipball/" in u]


def test_the_collection_is_registered_with_an_extra_a_home_variable_and_its_tools() -> None:
    assert registry.BUILTIN["libyal"] == "primarysource.libyal:COLLECTION"
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]
    assert extras["libyal"] == []
    from primarysource.home import collection_home

    assert collection_home("libyal", environ={"PRIMARYSOURCE_LIBYAL_HOME": "/x/y"}) == Path("/x/y")
    pytest.importorskip("mcp")
    from primarysource.libyal.server import server

    names = [t.name for t in asyncio.run(server.list_tools())]
    assert names == [f"libyal_{n}" for n in ("read", "outline", "search", "cite", "docs", "status", "skipped")]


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
        ARCHIVE_FILES | {"model/unlisted.asciidoc": b"= Not pinned\n"},
        f"inventors-archtree-{COMMIT_B[:7]}",
        extra=lambda tar: tar.addfile(tarfile.TarInfo(f"x-{COMMIT_B[:7]}/../escape.asciidoc")),
    )
    client, transport, _ = _client(served)
    assert fetcher.fetch_files(ARCH, client) == ARCHIVE_FILES
    assert transport.seen == [f"https://{ARCHIVE_HOST}/inventors/archtree/tar.gz/{COMMIT_B}"]


def test_a_file_with_the_right_size_and_the_wrong_blob_sha_is_refused() -> None:
    served = _served()
    served[fetcher.raw_url(RAW, "docs/alpha.asciidoc")] = ALPHA.replace(b"cogs", b"cobs")
    client, _, _ = _client(served)
    with pytest.raises(LibError, match=r"docs/alpha\.asciidoc has git blob sha1"):
        fetcher.fetch_files(RAW, client)


def test_a_shorter_file_a_longer_file_and_a_missing_file_are_each_refused_by_name() -> None:
    for body, message in ((ALPHA[:-3], "is .* bytes, not the"), (ALPHA + b"x", "larger than"), (None, "HTTP 404")):
        served = _served()
        if body is None:
            del served[fetcher.raw_url(RAW, "docs/alpha.asciidoc")]
        else:
            served[fetcher.raw_url(RAW, "docs/alpha.asciidoc")] = body
        client, _, _ = _client(served)
        with pytest.raises(LibError, match=message):
            fetcher.fetch_files(RAW, client)


def test_an_archive_missing_a_pinned_file_or_altered_in_one_is_refused() -> None:
    for files in (
        {"model/gamma.asciidoc": ARCHIVE_FILES["model/gamma.asciidoc"]},
        ARCHIVE_FILES | {"model/gamma.asciidoc": b"= Gamma\n\nGamma is invented and has two levers.\n"},
    ):
        served = {fetcher.archive_url(ARCH): _tarball(files, "top")}
        client, _, _ = _client(served)
        with pytest.raises(LibError, match=r"model/gamma\.asciidoc|model/delta\.asciidoc"):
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


def test_a_libyal_style_document_is_read_by_its_underlined_headings_and_keeps_the_notice_in_its_text() -> None:
    from primarysource.pkgdocs.readers.asciidoc import read_asciidoc

    text = (
        b"= Invented format\n\nCopyright (C) 2000-2001, An Inventor\n\n"
        b"== Overview\n\nThe invented format has a header.\n\n"
        b'Header\n------\n\n[cols="1,1",options="header"]\n|===\n| Offset | Size\n| 0 | 4\n|===\n'
    )
    doc = read_asciidoc(text, "t/invented", None)
    assert doc.title == "Invented format"
    titles = [sec.title for sec in doc.sections]
    assert "Overview" in titles and "Header" in titles
    assert any("Copyright (C) 2000-2001, An Inventor" in unit for sec in doc.sections for unit in sec.units)


def test_a_tree_selects_exactly_its_pinned_paths() -> None:
    include = INVENTED.trees[0].include
    assert include("docs/alpha.asciidoc") and not include("docs/other.md") and not include("../docs/alpha.asciidoc")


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
    assert "two cogs" in library.read("libyal:rawtree/alpha§Alpha widget")
    assert "one sprocket" in library.read("rawtree/beta§Sprocket").lower()
    assert "Do as you like" in library.read("rawtree/notice")
    assert "libyal:archtree/gamma" in library.search("lever")
    shown = library.read("archtree/delta")
    assert '"field0": 0' in shown
    listing = library.docs()
    assert "rawtree/beta  Beta page" in listing and "archtree/delta" in listing


def test_a_citation_carries_the_trees_licence_and_the_credit_a_licence_requires(tmp_path: Path) -> None:
    client, _, _ = _client(_served())
    library = _library(tmp_path)
    library.import_edition(fetcher=client)
    cited = library.cite("rawtree/alpha§Cog table")
    assert (
        "licence Community-Spec-1.0; attribution required: Copyright (C) 2001-2002, An Inventor; Invented rawtree 1.0"
        in cited
    )
    assert f"retrieved from github.com/inventors/rawtree at v1.0 ({COMMIT_A[:12]})" in cited
    read = library.read("rawtree/alpha§Cog table")
    assert (
        "attribution required: Copyright (C) 2001-2002, An Inventor; Invented rawtree 1.0"
        in read.split("cite:", 1)[1]
    )
    assert "licence Apache-2.0; credit: Invented archtree 1.0" in library.cite("archtree/gamma")
    assert "attribution required" in library.outline("rawtree/alpha")
    status = library.status()
    assert "rawtree: Community-Spec-1.0 (attribution required); 3 files" in status
    assert "archtree: Apache-2.0 (notice only); 2 files" in status and "evidence: LICENSE says so" in status


def test_a_source_that_is_not_the_pin_installs_nothing(tmp_path: Path) -> None:
    served = _served()
    served[fetcher.raw_url(RAW, "docs/notice.asciidoc")] = LICENCE.replace(b"Do as", b"Do As")
    client, _, _ = _client(served)
    library = _library(tmp_path)
    with pytest.raises(LibError, match="blob sha1"):
        library.import_edition("rawtree", fetcher=client)
    assert not (tmp_path / "libyal" / "rawtree").exists()
    with pytest.raises(LibError, match="not imported"):
        library.docs()


def test_a_downloaded_repository_tarball_imports_through_the_same_check(tmp_path: Path) -> None:
    good = tmp_path / "good.tar.gz"
    good.write_bytes(_tarball(ARCHIVE_FILES, "whatever-top"))
    library = _library(tmp_path / "home")
    [report] = library.import_edition("archtree", archive=str(good))
    assert report.docs == 2 and "Gamma" in library.read("archtree/gamma")
    bad = tmp_path / "bad.tar.gz"
    bad.write_bytes(_tarball(ARCHIVE_FILES | {"model/delta.asciidoc": SCHEMA + b" "}, "whatever-top"))
    with pytest.raises(LibError, match="delta.asciidoc"):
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
    monkeypatch.setenv("PRIMARYSOURCE_LIBYAL_HOME", str(tmp_path))
    assert cli.main(["status"]) == 0
    assert "libyal format documentation" in capsys.readouterr().out
    assert cli.main(["docs"]) == 1
    assert "not imported" in capsys.readouterr().err

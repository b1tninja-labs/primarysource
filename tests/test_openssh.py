"""`openssh`: the pinned catalogue, the readers, the verified fetch and the terms-gated import, over invented text and
a fake transport. No test touches the network, and no test uses real OpenSSH text."""

from __future__ import annotations

import asyncio
import json
import re
import socket
import tomllib
import urllib.request
from pathlib import Path

import pytest

from primarysource import registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, check_url
from primarysource.openssh import cli, fetcher
from primarysource.openssh.catalogue import RAW_HOST, SPEC, TREES, build_spec, doc_id
from primarysource.openssh.library import OpensshLibrary
from primarysource.openssh.readers import read_mdoc, read_protocol
from primarysource.supplychain.catalogue import FileEntry, TreeInfo, TreeLicence

ROOT = Path(__file__).resolve().parents[1]
COMMIT_A = "a" * 40
COMMIT_B = "b" * 40
VARIABLE = "PRIMARYSOURCE_OPENSSH_ACCEPT_TERMS"
NUMBERED = (
    b"Invented widget protocol\n\n1. Overview\n\nA widget has two cogs.\n\n1.1 cog: turning\n\n"
    b"    indented table\n      row two\n\nThe crank turns the cog.\n\n2. Messages\n\nOne message per cog.\n"
)
UNDERLINED = (
    b"This invented note opens plainly.\n\nBackground\n----------\n\nSprockets are invented.\n\n"
    b"Name        Format\n----------  ------\nsprocket    string\n\nExtensions\n----------\n\nNone are defined.\n"
)
MDOC = (
    b'.\\" Copyright (c) 2000 Invented Author\n.\\" Notice kept with the text.\n.Dd $Mdocdate$\n.Dt WIDGETD 8\n'
    b".Sh NAME\n.Nm widgetd\n.Nd invented daemon\n.Sh DESCRIPTION\nThe daemon turns cogs.\n.Pp\nIt also logs.\n"
    b".Bl -tag -width Ds\n.It Cm Cogs\nHow many.\n.It Cm Levers\nHow few.\n.El\n.Sh FILES\n.Pa /etc/widgetd\n"
)
LICENCE = b"Invented licence\n\nDo as you like with this invented text.\n"
FILES_A = {"PROTOCOL.widget": NUMBERED, "widgetd.8": MDOC, "LICENCE": LICENCE}
FILES_B = {"PROTOCOL.cert": UNDERLINED}


def _info(name: str, files: dict[str, bytes], commit: str) -> TreeInfo:
    entries = tuple(FileEntry(p, len(d), fetcher.git_blob_sha1(d)) for p, d in sorted(files.items()))
    licence = TreeLicence("LicenseRef-OpenSSH-unstated", "LICENCE says so", True)
    return TreeInfo(
        name, f"{name} title", f"Invented {name}", "the invented holders", "inventors/portable", commit, "V_1_0",
        "2026-01-02", "raw", entries, licence,
    )  # fmt: skip


A = _info("tree-a", FILES_A, COMMIT_A)
B = _info("tree-b", FILES_B, COMMIT_B)
INFOS = {"tree-a": A, "tree-b": B}
INVENTED = build_spec(INFOS)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the test touched the network")

    real_connect = socket.socket.connect

    def connect(sock: socket.socket, address: object) -> None:
        if isinstance(address, tuple) and address and address[0] in ("127.0.0.1", "::1"):
            real_connect(sock, address)
            return
        refuse()

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", refuse)
    monkeypatch.delenv(VARIABLE, raising=False)


class Transport:
    def __init__(self, served: dict[str, bytes]) -> None:
        self.served = served
        self.seen: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.seen.append(url)
        if url not in self.served:
            raise LibError(f"{url}: HTTP 404", "no route in the fake")
        return self.served[url][: max_bytes + 1]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _served() -> dict[str, bytes]:
    served = {fetcher.raw_url(A, p): d for p, d in FILES_A.items()}
    served |= {fetcher.raw_url(B, p): d for p, d in FILES_B.items()}
    return served


def _client(served: dict[str, bytes]) -> tuple[Fetcher, Transport, Clock]:
    transport, clock = Transport(served), Clock()
    return fetcher.make_fetcher(transport, clock=clock, sleep=clock.sleep, environ={}), transport, clock


def _library(tmp_path: Path) -> OpensshLibrary:
    return OpensshLibrary(INVENTED, tmp_path, INFOS)


def test_the_library_the_cli_and_server_build_knows_the_openssh_trees(tmp_path: Path) -> None:
    library = OpensshLibrary(SPEC, tmp_path)
    assert library.infos == TREES
    assert {tree.name for tree in SPEC.trees} <= set(library.infos)


# -- the catalogue ------------------------------------------------------------------------------------------------


def test_the_catalogue_pins_two_release_tags_and_every_file_to_a_blob_sha() -> None:
    assert {n: (i.label, len(i.files), i.total_bytes) for n, i in TREES.items()} == {
        "openssh": ("V_10_6_P2", 10, 187_913),
        "openssh-10.0": ("V_10_0_P2", 2, 17_983),
    }
    for info in TREES.values():
        assert re.fullmatch(r"[0-9a-f]{40}", info.commit) and info.repo == "openssh/openssh-portable"
        assert info.route == "raw"
        for entry in info.files:
            assert re.fullmatch(r"[0-9a-f]{40}", entry.blob) and entry.size > 0 and "/" not in entry.path
    wanted = {"PROTOCOL", "PROTOCOL.agent", "PROTOCOL.key", "PROTOCOL.krl", "PROTOCOL.mux", "PROTOCOL.sshsig"}
    assert wanted | {"PROTOCOL.u2f", "sshd.8", "ssh_config.5", "LICENCE"} == TREES["openssh"].paths
    assert TREES["openssh-10.0"].paths == {"PROTOCOL.certkeys", "PROTOCOL.chacha20poly1305"}


def test_document_ids_are_the_file_names_and_unique_across_the_collection() -> None:
    ids = [doc_id(f.path) for i in TREES.values() for f in i.files]
    assert len(ids) == len(set(ids)) == 12 and "PROTOCOL.certkeys" in ids and "sshd.8" in ids


def test_every_tree_is_gated_and_placed_as_a_volume_with_the_finding_recorded() -> None:
    assert SPEC.gated_trees == frozenset(TREES) and SPEC.licence.redistribute == "volume"
    assert SPEC.terms.variable == VARIABLE
    for info in TREES.values():
        assert "No clear grant" in info.licence.evidence and info.commit[:12] in info.credit()


def test_the_collection_is_registered_with_an_empty_extra_a_home_variable_and_its_tools() -> None:
    assert registry.BUILTIN["openssh"] == "primarysource.openssh:COLLECTION"
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]
    assert extras["openssh"] == []
    from primarysource.home import collection_home

    assert collection_home("openssh", environ={"PRIMARYSOURCE_OPENSSH_HOME": "/x/y"}) == Path("/x/y")
    pytest.importorskip("mcp")
    from primarysource.openssh.server import server

    names = [t.name for t in asyncio.run(server.list_tools())]
    assert names == [f"openssh_{n}" for n in ("read", "outline", "search", "cite", "docs", "status", "skipped")]


# -- the fetch ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/inventors/portable/raw/aaaa/LICENCE",
        "https://api.github.com/repos/inventors/portable/tarball/aaaa",
        "https://codeload.github.com/inventors/portable/tar.gz/aaaa",
        "https://example.invalid/LICENCE",
        "https://raw.githubusercontent.com.evil.invalid/x",
        "http://raw.githubusercontent.com/inventors/portable/aaaa/LICENCE",
        "https://raw.githubusercontent.com:8443/inventors/portable/aaaa/LICENCE",
    ],
)
def test_the_fetcher_refuses_github_dot_com_and_every_unlisted_host_before_a_request(url: str) -> None:
    client, transport, _ = _client(_served())
    with pytest.raises(LibError, match="refusing"):
        client.get(url, 1000)
    assert transport.seen == []


def test_every_url_the_catalogue_can_produce_is_on_the_one_raw_host() -> None:
    assert fetcher.HOSTS == (RAW_HOST,)
    for info in TREES.values():
        for entry in info.files:
            url = fetcher.raw_url(info, entry.path)
            check_url(url, fetcher.HOSTS)
            assert url == f"https://{RAW_HOST}/openssh/openssh-portable/{info.commit}/{entry.path}"


def test_a_tree_is_fetched_file_by_file_at_one_request_per_second_and_verified() -> None:
    client, transport, clock = _client(_served())
    start = clock.now
    assert fetcher.fetch_files(A, client) == FILES_A
    assert transport.seen == [fetcher.raw_url(A, e.path) for e in A.files]
    assert clock.sleeps == [1.0, 1.0] and clock.now - start == 2.0


def test_wrong_sha_short_long_and_missing_files_are_each_refused_by_name() -> None:
    cases = (
        (NUMBERED.replace(b"cogs", b"cobs"), r"PROTOCOL\.widget has git blob sha1"),
        (NUMBERED[:-3], "is .* bytes, not the"),
        (NUMBERED + b"x", "larger than"),
        (None, "HTTP 404"),
    )
    for body, message in cases:
        served = _served()
        if body is None:
            del served[fetcher.raw_url(A, "PROTOCOL.widget")]
        else:
            served[fetcher.raw_url(A, "PROTOCOL.widget")] = body
        client, _, _ = _client(served)
        with pytest.raises(LibError, match=message):
            fetcher.fetch_files(A, client)


def test_the_network_settings_forbid_a_fetch_before_a_request() -> None:
    transport = Transport(_served())
    client = fetcher.make_fetcher(transport, environ={"PRIMARYSOURCE_NETWORK": "offline"})
    with pytest.raises(LibError, match="offline"):
        fetcher.fetch_files(A, client)
    assert transport.seen == []


# -- the readers --------------------------------------------------------------------------------------------------


def test_a_numbered_protocol_file_keeps_printed_numbers_and_table_layout() -> None:
    doc = read_protocol(NUMBERED, "PROTOCOL.widget")
    assert [(s.id, s.title) for s in doc.sections] == [
        ("0", "PROTOCOL.widget"),
        ("1", "Overview"),
        ("1.1", "cog: turning"),
        ("2", "Messages"),
    ]
    assert doc.sections[0].units == ("Invented widget protocol",)
    assert doc.sections[2].units == ("indented table\n  row two", "The crank turns the cog.")
    assert doc.sections[2].anchor == "cog-turning" and doc.warnings == ()


def test_an_underlined_file_is_numbered_in_order_and_a_table_rule_is_not_a_heading() -> None:
    doc = read_protocol(UNDERLINED, "PROTOCOL.cert")
    assert [(s.id, s.title) for s in doc.sections] == [
        ("0", "PROTOCOL.cert"),
        ("1", "Background"),
        ("2", "Extensions"),
    ]
    assert any("sprocket    string" in u for u in doc.sections[1].units)
    plain = read_protocol(b"Only text.\n\nMore text.\n", "PROTOCOL.plain")
    assert [(s.id, len(s.units)) for s in plain.sections] == [("0", 2)]
    twice = read_protocol(b"1. One\n\ntext\n\n1. One again\n\nmore\n", "PROTOCOL.twice")
    assert [s.id for s in twice.sections] == ["1"] and twice.warnings


def test_a_man_page_is_read_as_source_with_the_header_comment_in_section_zero() -> None:
    doc = read_mdoc(MDOC, "widgetd.8")
    assert [(s.id, s.title) for s in doc.sections] == [
        ("0", "Header"),
        ("1", "NAME"),
        ("2", "DESCRIPTION"),
        ("3", "FILES"),
    ]
    assert "Copyright (c) 2000 Invented Author" in doc.sections[0].units[0]
    assert doc.sections[2].units == (
        "The daemon turns cogs.",
        "It also logs.\n.Bl -tag -width Ds",
        ".It Cm Cogs\nHow many.",
        ".It Cm Levers\nHow few.\n.El",
    )
    with pytest.raises(LibError, match="UTF-8"):
        read_mdoc(b"\xff\xfe", "bad.8")


# -- the gated import ---------------------------------------------------------------------------------------------


def test_the_import_is_refused_before_any_request_without_the_owners_variable(tmp_path: Path) -> None:
    client, transport, _ = _client(_served())
    library = _library(tmp_path)
    for tree in (None, "tree-a"):
        with pytest.raises(LibError, match=VARIABLE):
            library.import_edition(tree, fetcher=client)
    assert transport.seen == [] and not (tmp_path / "openssh").exists()
    with pytest.raises(LibError, match="not imported"):
        library.docs()


def test_a_wrong_value_for_the_variable_is_an_error_not_a_quiet_no(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(VARIABLE, "maybe")
    with pytest.raises(LibError, match="not a yes or a no"):
        _library(tmp_path).import_edition(fetcher=_client(_served())[0])


def test_with_the_variable_set_both_trees_install_verify_and_read_by_ref(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(VARIABLE, "1")
    client, transport, _ = _client(_served())
    library = _library(tmp_path)
    reports = library.import_edition(fetcher=client)
    assert [(r.tree, r.docs, r.pinned) for r in reports] == [("tree-a", 3, True), ("tree-b", 1, True)]
    assert len(transport.seen) == 4
    record = json.loads((reports[0].path / "edition.json").read_text(encoding="utf-8"))
    assert record["pinned_files"] == 3 and record["licence"]["spdx"] == "LicenseRef-OpenSSH-unstated"
    assert "two cogs" in library.read("openssh:PROTOCOL.widget§1")
    assert "crank turns" in library.read("PROTOCOL.widget§1.1")
    assert "Sprockets are invented" in library.read("PROTOCOL.cert§1")
    assert "How few" in library.read("widgetd.8§DESCRIPTION")
    assert "Do as you like" in library.read("LICENCE")
    assert "openssh:PROTOCOL.widget" in library.search("cogs")
    cited = library.cite("PROTOCOL.cert§1")
    assert f"commit {COMMIT_B[:12]}" in cited and "LicenseRef-OpenSSH-unstated" in cited
    assert "PROTOCOL.cert" in cited and "retrieved from github.com/inventors/portable" in cited
    assert f"{VARIABLE} is accepted; every tree is gated" in library.status()


def test_a_source_that_is_not_the_pin_installs_nothing_and_arguments_are_checked_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(VARIABLE, "yes")
    served = _served()
    served[fetcher.raw_url(A, "LICENCE")] = LICENCE.replace(b"Do as", b"Do As")
    client, transport, _ = _client(served)
    library = _library(tmp_path)
    with pytest.raises(LibError, match="no tree named"):
        library.import_edition("nope", fetcher=client)
    with pytest.raises(LibError, match="no archive route"):
        library.import_edition("tree-a", archive=str(tmp_path / "x.tar"), fetcher=client)
    with pytest.raises(LibError, match="not the pinned edition"):
        library.import_edition("tree-a", commit="deadbeef", fetcher=client)
    assert transport.seen == []
    with pytest.raises(LibError, match="blob sha1"):
        library.import_edition("tree-a", fetcher=client)
    assert not (tmp_path / "openssh" / "tree-a").exists()
    [report] = library.import_edition("tree-b", commit="V_1_0", fetcher=client)
    assert report.docs == 1


def test_the_import_help_and_the_read_commands_make_no_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["import", "--help"])
    assert stopped.value.code == 0
    monkeypatch.setenv("PRIMARYSOURCE_OPENSSH_HOME", str(tmp_path))
    assert cli.main(["status"]) == 0
    assert "OpenSSH protocol documents" in capsys.readouterr().out
    assert cli.main(["import"]) == 1
    assert VARIABLE in capsys.readouterr().err
    assert cli.main(["docs"]) == 1
    assert "not imported" in capsys.readouterr().err

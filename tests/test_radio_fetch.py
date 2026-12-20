"""Getting the data for `cfr`, `itur` and `m17`: one command downloads it, offline and read-only never do, and
`itur` (ITU's terms withhold redistribution) is behind the terms gate. Offline: invented text, fake transports."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest
from pdffixture import make_pdf
from pkgdocs_fixture import make_tar, no_wait, opener_for
from test_cfr import XML

from primarysource import refdocs
from primarysource.cfr.library import SPEC as CFR_SPEC
from primarysource.cfr.library import URL, CfrLibrary
from primarysource.errors import LibError
from primarysource.itur import TERMS, paths
from primarysource.itur import cli as itur_cli
from primarysource.itur.spec import SPEC as ITUR_SPEC
from primarysource.m17 import catalogue as m17
from primarysource.pdfcorpus.server import CorpusServer
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library
from primarysource.terms import TermsRefused

VARIABLE = "PRIMARYSOURCE_ITUR_ACCEPT_TERMS"
PDF = make_pdf(
    [
        ["1 Quokka bandwidth", "The quokka emission occupies a narrow channel."],
        ["2 Numbat", "Numbats count stripes."],
    ],
    [("1 Quokka bandwidth", 0, 0), ("2 Numbat", 1, 0)],
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        VARIABLE,
        "PRIMARYSOURCE_NETWORK",
        "PRIMARYSOURCE_READONLY",
        "PRIMARYSOURCE_ITUR_NETWORK",
        "PRIMARYSOURCE_CFR_NETWORK",
        "PRIMARYSOURCE_M17_NETWORK",
        "PRIMARYSOURCE_ITUR_CORPUS",
        "PRIMARYSOURCE_CFR_ACCEPT_TERMS",
        "PRIMARYSOURCE_M17_ACCEPT_TERMS",
    ):
        monkeypatch.delenv(name, raising=False)


class Fake:
    """A transport that counts its requests."""

    def __init__(self, body: bytes) -> None:
        self.body = body
        self.asked: list[str] = []

    def __call__(self, url: str, limit: int) -> bytes:
        self.asked.append(url)
        return self.body


def _itur(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("PRIMARYSOURCE_ITUR_CORPUS", str(tmp_path / "corpus"))
    spec = dataclasses.replace(ITUR_SPEC, default_dir=lambda: tmp_path / "corpus")
    listed = refdocs.load_sources(paths.sources_file())
    chosen = refdocs.select(listed.sources, ["sm.1138"])
    transport = Fake(PDF)
    fetcher = refdocs.new_fetcher(listed.hosts, "itur", transport, 0)
    return spec, chosen, fetcher, transport


# --- itur: the terms gate ----------------------------------------------------------------------------------


def test_itur_without_the_variable_downloads_and_writes_nothing(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    spec, chosen, fetcher, transport = _itur(tmp_path, monkeypatch)
    with pytest.raises(TermsRefused) as refused:
        refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path / "home")
    assert (
        VARIABLE in refused.value.message
        and "https://www.itu.int/en/about/Pages/terms-of-use.aspx" in refused.value.hint
    )
    assert transport.asked == [] and not (tmp_path / "home").exists() and not (tmp_path / "corpus").exists()


def test_itur_with_the_variable_is_fetched_once_recorded_and_served(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    spec, chosen, fetcher, transport = _itur(tmp_path, monkeypatch)
    monkeypatch.setenv(VARIABLE, "yes")
    report = refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path / "home")
    assert [o.status for o in report.outcomes] == ["imported"] and len(transport.asked) == 1
    record = json.loads((tmp_path / "corpus" / "install.json").read_text(encoding="utf-8"))
    assert "sm.1138" in record["terms_acknowledgement"]["documents"]
    server = CorpusServer(spec)
    assert "sm.1138" in server.search("numbat")
    again = refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path / "home")
    assert [o.status for o in again.outcomes] == ["unchanged"] and len(transport.asked) == 1


def test_itur_serving_needs_the_variable_a_valid_value_and_a_recorded_acknowledgement(  # type: ignore[no-untyped-def]
    tmp_path: Path, monkeypatch
) -> None:
    spec, chosen, fetcher, _ = _itur(tmp_path, monkeypatch)
    monkeypatch.setenv(VARIABLE, "1")
    refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path / "home")
    server = CorpusServer(spec)
    monkeypatch.delenv(VARIABLE)
    with pytest.raises(TermsRefused, match=VARIABLE):
        server.search("numbat")
    monkeypatch.setenv(VARIABLE, "maybe")
    with pytest.raises(LibError, match=VARIABLE):
        server.read("sm.1138", "p1")
    monkeypatch.setenv(VARIABLE, "true")
    assert "Quokka" in server.read("sm.1138", "p1")
    install = tmp_path / "corpus" / "install.json"  # an index that the gated fetch did not build
    record = json.loads(install.read_text(encoding="utf-8"))
    del record["terms_acknowledgement"]
    install.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(LibError, match="no terms acknowledgement"):
        server.search("numbat")


def test_itur_offline_and_read_only_never_fetch_even_with_the_variable(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    spec, chosen, fetcher, transport = _itur(tmp_path, monkeypatch)
    monkeypatch.setenv(VARIABLE, "1")
    monkeypatch.setenv("PRIMARYSOURCE_ITUR_NETWORK", "offline")
    with pytest.raises(LibError, match="PRIMARYSOURCE_ITUR_NETWORK=offline"):
        refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path / "home")
    monkeypatch.delenv("PRIMARYSOURCE_ITUR_NETWORK")
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    with pytest.raises(LibError, match="read-only"):
        refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path / "home")
    assert transport.asked == [] and not (tmp_path / "home").exists()


def test_the_itur_commands_name_the_variable_and_the_fetch_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_ITUR_HOME", str(tmp_path / "home"))
    assert itur_cli.main(["fetch"]) == 2
    assert VARIABLE in capsys.readouterr().err
    assert itur_cli.main(["index"]) == 2
    assert VARIABLE in capsys.readouterr().err
    assert not (tmp_path / "home").exists()
    assert TERMS.variable == VARIABLE and ITUR_SPEC.fetch_command == "primarysource itur fetch"


# --- cfr: public domain, so no variable --------------------------------------------------------------------


def test_cfr_import_downloads_by_itself_and_needs_no_variable(tmp_path: Path) -> None:
    transport = Fake(XML)
    library = CfrLibrary(CFR_SPEC, tmp_path)
    with pytest.raises(LibError) as missing:
        library.read("97.901(a)")
    assert missing.value.action == "primarysource cfr import"
    report, _ = library.import_title(transport=transport)
    assert transport.asked == [URL] and report.docs >= 1
    assert "An emu may call." in library.read("97.901(a)")


@pytest.mark.parametrize(
    ("name", "value"), [("PRIMARYSOURCE_CFR_NETWORK", "offline"), ("PRIMARYSOURCE_READONLY", "1")]
)
def test_cfr_offline_and_read_only_do_not_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    transport = Fake(XML)
    with pytest.raises(LibError):
        CfrLibrary(CFR_SPEC, tmp_path).import_title(transport=transport)
    assert transport.asked == []


# --- m17: open licence, so no variable ---------------------------------------------------------------------


def _m17_library(tmp_path: Path):  # type: ignore[no-untyped-def]
    members = {
        "M17_spec.tex": (
            b"\\documentclass{article}\n\\begin{document}\n\\chapter{Licenses}\nCopyright nobody.\n"
            b"\\chapter{Frames}\n\\section{Frame}\nA frame holds a widget.\n\\end{document}\n"
        )
    }
    url = "https://forge.invalid/m17.tar.gz"
    [tree] = m17.SPEC.trees
    source = dataclasses.replace(tree.pins[0].sources[0], url=url)
    pin = dataclasses.replace(tree.pins[0], files_sha256=fetch.manifest_digest(members), sources=(source,))
    spec = dataclasses.replace(m17.SPEC, trees=(dataclasses.replace(tree, pins=(pin,)),))
    return Library(spec, tmp_path), opener_for({url: make_tar(members, prefix="repo-1/")})


def test_m17_import_downloads_by_itself_and_needs_no_variable(tmp_path: Path) -> None:
    library, opener = _m17_library(tmp_path)
    with pytest.raises(LibError) as missing:
        library.read("m17:1")
    assert missing.value.action == "primarysource m17 import"
    [report] = library.import_edition(opener=opener, throttle=no_wait())
    assert report.docs == 1 and "A frame holds a" in library.search("widget")


@pytest.mark.parametrize(
    ("name", "value"), [("PRIMARYSOURCE_M17_NETWORK", "offline"), ("PRIMARYSOURCE_READONLY", "1")]
)
def test_m17_offline_and_read_only_do_not_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    library, _ = _m17_library(tmp_path)

    def refuse(request: object) -> object:
        raise AssertionError("no request may be made")

    with pytest.raises(LibError):
        library.import_edition(opener=refuse, throttle=no_wait())

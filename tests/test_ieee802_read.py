"""Reading, citing and searching an imported 802 standard: clause sentences over invented PDFs built here with
pypdf. No IEEE text anywhere; the standard is the invented one of `pdffixture`."""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

import pytest
from pdffixture import make_pdf, standard

from primarysource import cli, registry
from primarysource.errors import LibError
from primarysource.ieee import IEEE802, ieee802, ieee802_index
from primarysource.ieee.importer import import_pdf
from primarysource.model import span_hash

DESIGNATION = "802.1Q-2022"


def _footer(text: str) -> dict[str, str]:
    body, _, tail = text.rstrip("\n").rpartition("\n\n")
    return dict(line.split(": ", 1) for line in tail.splitlines()) if body else {}


def _body(text: str) -> str:
    return text.rstrip("\n").rpartition("\n\n")[0]


@pytest.fixture(autouse=True)
def _terms(monkeypatch: pytest.MonkeyPatch) -> None:
    """The owner's assertion, on invented PDFs only; tests/test_ieee802_terms.py covers the gate itself."""
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    pytest.importorskip("pypdf")
    pdf = tmp_path / "invented.pdf"
    pdf.write_bytes(standard()[0])
    import_pdf(pdf, DESIGNATION, home=tmp_path / "home")
    return tmp_path / "home"


def test_a_clause_reads_as_its_own_sentences_without_its_subclauses(home: Path) -> None:
    text = ieee802.read(f"{DESIGNATION}§2", home=home)
    assert _body(text) == "A gasket is a seal.\nA sprocket is a toothed wheel."
    footer = _footer(text)
    assert footer["cite"] == "IEEE Std 802.1Q-2022, cl. 2 Terms"
    assert footer["unit"] == "sentence"
    assert footer["span"] == span_hash(_body(text))
    assert "next" not in footer
    sub = ieee802.read(f"{DESIGNATION}§2.1", home=home)
    assert _body(sub) == "A gasket MUST be round."


def test_a_sentence_number_starts_the_read_there(home: Path) -> None:
    text = ieee802.read(f"{DESIGNATION}§1¶2", home=home)
    assert _body(text).startswith("It applies to sprockets.")
    assert "The widget protocol" not in text
    assert _footer(text)["cite"].startswith("IEEE Std 802.1Q-2022, cl. 1 Scope ¶2")
    only = ieee802.read(f"{DESIGNATION}§2¶2", max_tokens=1, home=home)
    assert _body(only) == "A sprocket is a toothed wheel."
    assert _footer(only)["cite"] == "IEEE Std 802.1Q-2022, cl. 2 Terms ¶2"


def test_an_annex_and_an_unnumbered_bookmark_have_refs_that_read(home: Path) -> None:
    annex = ieee802.read(f"{DESIGNATION}§A", home=home)
    assert _body(annex) == "The registry lists flanges.\nFlanges are optional."
    assert _footer(annex)["cite"] == "IEEE Std 802.1Q-2022, cl. A (normative) Registry"
    assert ieee802.read(f"{DESIGNATION}§a", home=home) == annex  # an annex letter is found in either case
    biblio = ieee802.read(f"{DESIGNATION}#bibliography", home=home)
    assert _body(biblio) == "RFC 9999 is invented.\nSo is everything here."
    assert _footer(biblio)["cite"] == "IEEE Std 802.1Q-2022, Bibliography"
    assert ieee802.read(f"{DESIGNATION}::2.2", home=home) == ieee802.read(f"{DESIGNATION}§2.2", home=home)


def test_page_furniture_is_not_a_sentence(home: Path) -> None:
    for ident in ("1", "2.2", "3", "A", "bibliography"):
        ref = f"{DESIGNATION}§{ident}" if ident[0].isdigit() or ident == "A" else f"{DESIGNATION}#{ident}"
        text = ieee802.read(ref, home=home)
        assert "INVENTED STANDARD" not in text and "Page " not in text and "Draft for tests" not in text


def test_a_long_clause_pages_and_next_is_a_ref_that_read_accepts(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    sentences = [f"Rule {n} says that the sprocket shall turn." for n in range(1, 31)]
    pdf = tmp_path / "long.pdf"
    pdf.write_bytes(
        make_pdf(
            [["5 Long clause", " ".join(sentences)], ["6 Next clause", "Short."], ["7 Last clause", "Last."]],
            [("5 Long clause", 0, 0), ("6 Next clause", 1, 0), ("7 Last clause", 2, 0)],
        )
    )
    import_pdf(pdf, DESIGNATION, home=tmp_path)
    gathered: list[str] = []
    ref = f"{DESIGNATION}§5"
    pages = 0
    while ref:
        text = ieee802.read(ref, max_tokens=60, home=tmp_path)
        gathered.extend(_body(text).splitlines())
        ref = _footer(text).get("next", "")
        pages += 1
        assert pages < 40
    assert pages > 1 and gathered == sentences
    assert re.fullmatch(
        r"802\.1Q-2022§5¶\d+", _footer(ieee802.read(f"{DESIGNATION}§5", max_tokens=60, home=tmp_path))["next"]
    )


def test_one_sentence_over_the_budget_is_returned_with_a_warning(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    pdf = tmp_path / "long.pdf"
    pdf.write_bytes(
        make_pdf([["5 Clause", "One two three four five six seven eight nine ten."]], [("5 Clause", 0, 0)])
    )
    import_pdf(pdf, DESIGNATION, home=tmp_path)
    footer = _footer(ieee802.read(f"{DESIGNATION}§5", max_tokens=1, home=tmp_path))
    assert footer["warning"] == "one sentence is larger than max_tokens"


def test_errors_name_the_remedy(home: Path, tmp_path: Path) -> None:
    with pytest.raises(LibError) as unknown:
        ieee802.read(f"{DESIGNATION}§2.3", home=home)
    assert unknown.value.hint == "did you mean 2.1, 2.2, 2" or unknown.value.hint.startswith("did you mean")
    with pytest.raises(LibError) as past:
        ieee802.read(f"{DESIGNATION}§1¶9", home=home)
    assert past.value.hint == "use ¶1 to ¶3"
    with pytest.raises(LibError, match="names no standard"):
        ieee802.read("§2", home=home)
    with pytest.raises(LibError, match="names no clause"):
        ieee802.read(DESIGNATION, home=home)
    with pytest.raises(LibError, match="a clause and an anchor"):
        ieee802.read(f"{DESIGNATION}§2#x", home=home)
    with pytest.raises(LibError, match="802.99-2030 is not imported"):
        ieee802.read("802.99-2030§1", home=home)
    with pytest.raises(LibError, match="not a ref"):
        ieee802.read("posix-2024§functions/open", home=home)
    with pytest.raises(LibError) as missing:
        ieee802.read("802.3-2022§1", home=tmp_path / "empty")
    assert missing.value.message == "802.3-2022 is not imported"
    assert missing.value.action.endswith("primarysource ieee802 import <file.pdf> 802.3-2022")


def test_the_outline_refs_all_read_and_unnumbered_bookmarks_have_one(home: Path) -> None:
    text = ieee802.outline(DESIGNATION, home=home)
    refs = re.findall(r"  (802\.1Q-2022[§#]\S+)  \(p\. \d+\)", text)
    assert refs == [
        "802.1Q-2022§1",
        "802.1Q-2022§2",
        "802.1Q-2022§2.1",
        "802.1Q-2022§2.2",
        "802.1Q-2022§3",
        "802.1Q-2022§A",
        "802.1Q-2022#bibliography",
    ]
    for ref in refs:
        assert _body(ieee802.read(ref, home=home))
    assert "warning" not in _footer(text)


def test_a_citation_hashes_the_exact_sentence_and_has_styles(home: Path) -> None:
    text = ieee802.cite(f"{DESIGNATION}§2¶2", home=home)
    assert 'IEEE Std 802.1Q-2022 §2 "Terms"' in text
    assert span_hash("A sprocket is a toothed wheel.") in text
    assert "802.1Q-2022§2¶2" in text
    whole = ieee802.cite(f"{DESIGNATION}§2", home=home)
    assert span_hash("A gasket is a seal.\nA sprocket is a toothed wheel.") in whole
    assert _footer(whole)["unit"] == "sentence"
    assert ieee802.cite(f"{DESIGNATION}§2", "short", home=home).startswith('IEEE Std 802.1Q-2022 §2 "Terms"')
    with pytest.raises(LibError, match="unknown citation style"):
        ieee802.cite(f"{DESIGNATION}§2", "bogus", home=home)
    with pytest.raises(LibError, match="3 sentences"):
        ieee802.cite(f"{DESIGNATION}§1¶4", home=home)


def test_reading_needs_no_pypdf(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pypdf", None)
    ieee802._cut.cache_clear()
    assert "A gasket MUST be round." in ieee802.read(f"{DESIGNATION}§2.1", home=home)
    assert "802.1Q-2022§2.1" in ieee802.outline(DESIGNATION, home=home)


def test_a_reimport_is_not_served_from_a_stale_cut(home: Path, tmp_path: Path) -> None:
    assert "gasket" in ieee802.read(f"{DESIGNATION}§1", home=home)
    pdf = tmp_path / "other.pdf"
    pdf.write_bytes(make_pdf([["1 Scope", "Totally different words."]], [("1 Scope", 0, 0)]))
    import_pdf(pdf, DESIGNATION, home=home)
    text = ieee802.read(f"{DESIGNATION}§1", home=home)
    assert "different" in text and "gasket" not in text


# --- search -----------------------------------------------------------------------------------------------------


def test_a_hit_is_a_ref_that_read_accepts_and_a_heading_outranks_a_body(home: Path) -> None:
    assert ieee802_index.build(home=home) == 7
    text = ieee802_index.search("sprocket", home=home)
    refs = re.findall(r"^(802\.1Q-2022\S+)  ", text, re.MULTILINE)
    assert refs[0].startswith("802.1Q-2022§2.2")  # "2.2 Sprocket": the heading word weighs more
    for ref in refs:
        assert _body(ieee802.read(ref, home=home))
    flange = ieee802_index.search("flanges", home=home)
    assert "802.1Q-2022§A¶1  (normative) Registry" in flange
    unnumbered = ieee802_index.search("bibliography", home=home)
    assert re.search(r"^802\.1Q-2022#bibliography  Bibliography", unnumbered, re.MULTILINE)


def test_search_is_bounded_pages_filters_and_says_when_nothing_matches(home: Path) -> None:
    ieee802_index.build(home=home)
    first = ieee802_index.search("gasket sprocket", limit=1, home=home)
    assert _footer(first)["next"] == "start=1"
    second = ieee802_index.search("gasket sprocket", limit=1, start=1, home=home)
    assert second != first
    assert _footer(ieee802_index.search("gasket", standard=DESIGNATION, home=home))["unit"] == "sentence"
    nothing = ieee802_index.search("zzzzqqq", home=home)
    assert _body(nothing) == "nothing matches 'zzzzqqq'"
    relaxed = ieee802_index.search("gasket zzzzqqq", home=home)
    assert _footer(relaxed)["relaxed"].startswith("no clause holds every query word")
    with pytest.raises(LibError, match="not an imported 802 standard") as other:
        ieee802_index.search("gasket", standard="802.3-2022", home=home)
    assert other.value.hint == "imported: 802.1Q-2022"
    with pytest.raises(LibError, match="at least one word"):
        ieee802_index.search("  ", home=home)
    with pytest.raises(LibError, match="at least 1"):
        ieee802_index.search("gasket", limit=0, home=home)


def test_a_missing_or_stale_index_names_the_command(home: Path, tmp_path: Path) -> None:
    with pytest.raises(LibError) as missing:
        ieee802_index.search("gasket", home=home)
    assert missing.value.action == "primarysource ieee802 index"
    ieee802_index.build(home=home)
    pdf = tmp_path / "again.pdf"
    pdf.write_bytes(standard()[0])
    import_pdf(pdf, DESIGNATION, home=home)
    with pytest.raises(LibError, match="is stale") as stale:
        ieee802_index.search("gasket", home=home)
    assert stale.value.action == "primarysource ieee802 index"
    ieee802_index.build(home=home)
    assert "gasket" in ieee802_index.search("gasket", home=home)


def test_indexing_with_nothing_imported_names_the_import(tmp_path: Path) -> None:
    with pytest.raises(LibError) as caught:
        ieee802_index.build(home=tmp_path)
    assert caught.value.action == "primarysource ieee802 import <file.pdf> <designation>"


# --- the command and the tools ----------------------------------------------------------------------------------


def test_the_command_imports_indexes_reads_cites_and_searches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("pypdf")
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    pdf = tmp_path / "invented.pdf"
    pdf.write_bytes(standard()[0])
    assert cli.main(["ieee802", "import", str(pdf), DESIGNATION]) == 0
    assert "indexed 7 clause(s)" in capsys.readouterr().out
    assert cli.main(["ieee802", "read", f"{DESIGNATION}§2.1"]) == 0
    assert capsys.readouterr().out.startswith("A gasket MUST be round.")
    assert cli.main(["ieee802", "cite", f"{DESIGNATION}§2.1¶1", "--style", "short"]) == 0
    assert capsys.readouterr().out.startswith('IEEE Std 802.1Q-2022 §2.1 "Gasket"')
    assert cli.main(["ieee802", "search", "tooth"]) == 0
    assert "802.1Q-2022§2.2¶2" in capsys.readouterr().out
    assert cli.main(["ieee802", "index"]) == 0
    assert "indexed 7 clause(s)" in capsys.readouterr().out
    assert cli.main(["ieee802", "read", f"{DESIGNATION}§9"]) == 1
    assert "hint:" in capsys.readouterr().err


def test_the_server_offers_read_outline_search_and_cite(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("mcp")
    from mcp.server.mcpserver.exceptions import ToolError

    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(home))
    ieee802_index.build(home=home)
    server = registry.attribute(IEEE802, IEEE802.server, "server")
    names = [tool.name for tool in asyncio.run(server.list_tools())]
    assert names == ["ieee802_read", "ieee802_outline", "ieee802_search", "ieee802_cite", "ieee802_docs"]
    result = asyncio.run(server.call_tool("ieee802_read", {"ref": f"{DESIGNATION}§2.1"}))
    assert "A gasket MUST be round." in str(result)
    found = asyncio.run(server.call_tool("ieee802_search", {"query": "flanges"}))
    assert "802.1Q-2022§A¶1" in str(found)
    listed = str(asyncio.run(server.call_tool("ieee802_docs", {})))
    assert (
        "802.1Q-2022  IEEE" in listed.split("catalogued, not imported")[0]
        and "802.3  Ethernet Working Group" in listed
        and "802.16" in listed
    )
    cited = asyncio.run(server.call_tool("ieee802_cite", {"ref": f"{DESIGNATION}§A", "style": "short"}))
    assert "IEEE Std 802.1Q-2022 §A" in str(cited)
    with pytest.raises(ToolError, match="hint: did you mean"):
        asyncio.run(server.call_tool("ieee802_read", {"ref": f"{DESIGNATION}§2.3"}))

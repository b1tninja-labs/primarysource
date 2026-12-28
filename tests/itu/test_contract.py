"""The itu tools on the core MCP contract (PLAN.md §5.9-§5.11), over invented text.

Calls go through the SDK's in-process client, against the server `primarysource mcp --collection itu` builds, so
what is checked is what a client receives: text with the fixed footer, `isError` results with `error:`/`hint:`/
`action:` lines, a read's `next:` that `itu_read` takes back as its ref, and a list's `next: start=<n>`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from primarysource import cli as core_cli
from primarysource.itu import corpus, index, sources, text
from primarysource.itu.sources import Edition
from primarysource.render import FOOTER_ORDER, parse_next_start

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

SYNTHETIC = Edition(
    key="T.0#0000-00",
    rec="T.0",
    edition="00/0000",
    title="Synthetic",
    status="test",
    artifact="none",
    sha256="",
    octets=0,
)
LATER = Edition(
    key="T.0#1111-11",
    rec="T.0",
    edition="11/1111",
    title="Synthetic, later",
    status="test",
    artifact="none",
    sha256="",
    octets=0,
)

LONG = " ".join(f"Gadget number {n} shall be painted blue." for n in range(1, 41))
PAGES = [
    "1.1 Widgets are counted whole. A gadget may be skipped; see clause 1.2 and Rec. ITU-T T.9 for more.\n"
    "1.2 Gadgets are ordered by colour. They should be sorted before widgets, as in clause 1.1 and RFC 9999.\n"
    f"1.3 Painting rules. {LONG}\n"
    "1.4 Doohickeys are kept apart from widgets and from gadgets in every case.\n"
    "1.5 Thingamajigs are listed last and stand alone in this invented text.\n"
]


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    monkeypatch.setattr(sources, "IN_FORCE", (SYNTHETIC, *sources.IN_FORCE))
    monkeypatch.setattr(sources, "SUPERSEDED", (*sources.SUPERSEDED, LATER))
    monkeypatch.setattr(text, "pages", lambda _path: PAGES)
    for edition in (SYNTHETIC, LATER):
        pdf = corpus.pdf_path(edition)
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(edition.key.encode())
        index.build(edition)
    return core_cli.build_server(["itu"])


def _call(server: Any, name: str, **arguments: Any) -> Any:
    import anyio

    async def drive() -> Any:
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    return anyio.run(drive)


def _text(server: Any, name: str, **arguments: Any) -> str:
    result = _call(server, name, **arguments)
    assert result.is_error is False, result.content[0].text
    assert result.structured_content is None, "text only"
    return str(result.content[0].text)


def _footer(result: str) -> dict[str, str]:
    """The footer lines after the last blank line, checked to be known keys in the fixed order."""
    body, _, tail = result.rstrip("\n").rpartition("\n\n")
    lines = tail.splitlines() if body else []
    footer = dict(line.split(": ", 1) for line in lines if line.split(": ", 1)[0] in FOOTER_ORDER)
    if len(footer) != len(lines):
        return {}
    assert list(footer) == [key for key in FOOTER_ORDER if key in footer], "footer keys in FOOTER_ORDER"
    return footer


def _error_lines(server: Any, name: str, **arguments: Any) -> list[str]:
    result = _call(server, name, **arguments)
    assert result.is_error is True
    return list(result.content[0].text.splitlines()[1:])


# --- text results ------------------------------------------------------------------------------------------------


def test_a_read_is_text_with_cite_and_unit_footer_lines(server: Any) -> None:
    result = _text(server, "itu_read", ref="T.0§1.2")
    assert result.startswith("§1.2 Gadgets are ordered by colour  [¶1-2 of 2]\n\n[¶1] Gadgets are ordered")
    assert _footer(result) == {"cite": "Rec. ITU-T T.0 (00/0000) §1.2", "unit": "sentence"}


def test_one_sentence_carries_its_cite_and_the_hash_of_the_text(server: Any) -> None:
    result = _text(server, "itu_read", ref="T.0§1.2¶2")
    footer = _footer(result)
    assert result.startswith("They should be sorted before widgets")
    assert footer["cite"] == "Rec. ITU-T T.0 (00/0000) §1.2¶2" and footer["span"].startswith("sha256:")
    cite = _text(server, "itu_cite", ref="T.0§1.2¶2")
    assert _footer(cite)["span"] == footer["span"], "itu_cite hashes the same text itu_read returned"


def test_an_ambiguous_clause_number_says_warning(server: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        text, "pages", lambda _p: ["1.1 The first fragment, long enough.\n1.1 A second fragment, also long enough."]
    )
    index.build(SYNTHETIC)
    footer = _footer(_text(server, "itu_read", ref="T.0§1.1"))
    assert footer["warning"].startswith("1 other extracted fragment(s) carry the number 1.1")


def test_search_is_one_entry_per_hit_and_says_relaxed(server: Any) -> None:
    strict = _text(server, "itu_search", query="widgets counted", edition="T.0")
    assert strict.splitlines()[0] == "T.0§1.1  Widgets are counted whole  (Rec. ITU-T T.0 (00/0000) §1.1)"
    assert _footer(strict) == {}, "every term matched and everything fits: no footer"
    relaxed = _text(server, "itu_search", query="widgets zeppelin", edition="T.0")
    assert _footer(relaxed)["relaxed"] == "no clause holds every term; these hold some of them"


def test_an_empty_search_is_text_not_an_error(server: Any) -> None:
    result = _text(server, "itu_search", query="zeppelin dirigible", edition="T.0")
    assert result == "no clause of T.0#0000-00 matches 'zeppelin dirigible'\n"


# --- cursors -----------------------------------------------------------------------------------------------------


def test_a_read_next_is_a_ref_that_itu_read_takes_back_and_nothing_is_lost(server: Any) -> None:
    ref: str | None = "T.0§1.3"
    seen: list[str] = []
    pages = 0
    while ref is not None:
        result = _text(server, "itu_read", ref=ref, max_tokens=60)
        seen.append(result)
        ref = _footer(result).get("next")
        if ref is not None:
            assert ref.startswith("T.0§1.3¶") and ref.endswith("-"), "a ref: clause, then the ¶ the rest starts at"
        pages += 1
    joined = " ".join(seen)
    assert pages > 1, "a small budget must split a long clause"
    assert [n for n in range(1, 42) if joined.count(f"[¶{n}] ") != 1] == [], "every sentence exactly once"


def test_a_read_cursor_names_the_edition_it_came_from(server: Any) -> None:
    result = _text(server, "itu_read", ref="T.0#1111-11§1.3", max_tokens=60)
    assert _footer(result)["next"].startswith("T.0#1111-11§1.3¶"), "the later edition, not the default one"


def test_a_read_cursor_past_the_end_is_an_error_naming_the_way_back(server: Any) -> None:
    assert _error_lines(server, "itu_read", ref="T.0§1.2¶9-") == [
        "error: §1.2 has 2 sentences; ¶9 is outside 1..2",
        "hint: itu_read('1.2') reads the clause from its first sentence",
    ]


def test_a_pattern_that_never_finishes_gives_a_partial_footer_not_a_hang(
    server: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from primarysource.itu import mcp as itu_mcp

    rows = [("1.1", "", "a gadget is here"), ("1.2", "", "a" * 40 + "b"), ("1.3", "", "another gadget")]
    monkeypatch.setattr(index, "_rows", lambda _edition: rows)
    # Clause 1.2 never finishes, so the budget only decides how long the ready search process has to get through 1.1.
    # On a loaded machine it can go unscheduled for more than a second.
    monkeypatch.setattr(itu_mcp, "GREP_SECONDS", 10.0)
    result = _text(server, "itu_grep", pattern="gadget|(a+)+$", edition="T.0")
    footer = _footer(result)
    assert footer["partial"].startswith("grep stopped after 10s")
    assert "next" not in footer
    assert "T.0§1.1" in result and "T.0§1.2" not in result, "what was found before the stall is kept"


def test_a_grep_that_finishes_has_no_partial_footer(server: Any) -> None:
    assert "partial" not in _footer(_text(server, "itu_grep", pattern="gadget", edition="T.0"))


@pytest.mark.parametrize(
    ("tool", "arguments", "prefix"),
    [
        ("itu_search", {"query": "gadget", "edition": "T.0", "limit": 1}, "T.0§"),
        ("itu_outline", {"edition": "T.0", "max_tokens": 1}, "T.0§"),
        ("itu_browse", {"path": "T.0", "max_tokens": 1}, "T.0§"),
        ("itu_grep", {"pattern": "gadget", "edition": "T.0", "max_tokens": 1}, "T.0§"),
    ],
)
def test_a_list_next_is_start_n_and_following_it_loses_nothing(
    server: Any, tool: str, arguments: dict[str, Any], prefix: str
) -> None:
    unbounded = {**arguments, "max_tokens": 100_000, **({"limit": 100} if tool == "itu_search" else {})}
    whole = _text(server, tool, **unbounded)
    assert "next" not in _footer(whole)
    expected = [line.split()[0] for line in whole.splitlines() if line.startswith(prefix)]
    seen: list[str] = []
    start = 0
    for _ in range(50):
        result = _text(server, tool, **arguments, start=start)
        seen += [line.split()[0] for line in result.splitlines() if line.startswith(prefix)]
        cursor = _footer(result).get("next")
        if cursor is None:
            break
        start = parse_next_start(cursor)
    assert seen == expected and len(expected) > 1


# --- errors ------------------------------------------------------------------------------------------------------


def test_an_unknown_edition_names_the_tool_that_lists_them(server: Any) -> None:
    assert _error_lines(server, "itu_read", ref="Z.999§1") == [
        "error: unknown edition 'Z.999'",
        "hint: itu_info lists the registered editions",
    ]


def test_a_missing_clause_names_the_tools_that_find_one(server: Any) -> None:
    assert _error_lines(server, "itu_read", ref="T.0§9.9") == [
        "error: T.0#0000-00: no clause §9.9",
        "hint: itu_search for its words, or itu_outline('T.0') for the numbering",
    ]
    assert _error_lines(server, "itu_cite", ref="T.0§9.9")[0].endswith("refusing to cite what is not there")


def test_a_malformed_ref_names_the_ref_shapes(server: Any) -> None:
    lines = _error_lines(server, "itu_read", ref="banana")
    assert lines[0].startswith("error: 'banana' is not a clause reference")
    assert lines[1].startswith("hint: refs look like X.690§11.6")


def test_a_stale_index_puts_the_human_command_in_action(server: Any) -> None:
    corpus.pdf_path(SYNTHETIC).write_bytes(b"republished, and longer than before")
    assert _error_lines(server, "itu_search", query="widgets", edition="T.0") == [
        "error: T.0#0000-00: the corpus changed since the index was built",
        "hint: itu_info shows the registered digest of each edition",
        "action: primarysource itu index T.0#0000-00",
    ]


def test_parse_target_reads_the_cursor_form_and_parse_ref_refuses_it() -> None:
    assert text.parse_target("X.690#2021-02§11.6¶5-") == text.Target("X.690#2021-02", "11.6", 5, True)
    assert text.parse_target("11.6¶2") == text.Target(None, "11.6", 2, False)
    with pytest.raises(ValueError, match="read cursor"):
        text.parse_ref("X.690§11.6¶5-")
    with pytest.raises(ValueError, match="from 1"):
        text.parse_target("11.6¶0")


def test_a_bare_recommendation_number_is_refused_rather_than_split_into_a_shorter_one() -> None:
    # `T.123` used to parse as recommendation `T.12`, clause `3`; `X.224` read the 1988 edition of X.22.
    for bare in ("T.123", "X.224", "X.690#2021-02", " X.690 "):
        with pytest.raises(ValueError, match="names a recommendation, not a clause"):
            text.parse_target(bare)
    assert text.parse_target("T.123§1") == text.Target("T.123", "1", None, False)
    assert text.parse_target("X.690 11.6") == text.Target("X.690", "11.6", None, False)
    assert text.parse_target("A.1") == text.Target(None, "A.1", None, False)


# --- the edition the caller did not name -------------------------------------------------------------------------


@pytest.fixture
def default_t0(monkeypatch: pytest.MonkeyPatch) -> None:
    from primarysource.itu import mcp

    monkeypatch.setattr(mcp, "DEFAULT_EDITION", "T.0#0000-00")


def test_a_reply_that_used_the_default_edition_says_defaulted(server: Any, default_t0: None) -> None:
    for name, arguments in (
        ("itu_read", {"ref": "1.2"}),
        ("itu_read", {"ref": "1.2¶2"}),
        ("itu_read", {"ref": "1.2", "view": "refs"}),
        ("itu_cite", {"ref": "1.2"}),
        ("itu_links", {"ref": "1.2"}),
        ("itu_search", {"query": "widgets"}),
        ("itu_outline", {}),
        ("itu_grep", {"pattern": "gadget"}),
    ):
        footer = _footer(_text(server, name, **arguments))
        assert footer.get("defaulted") == "true", (name, arguments)


def test_naming_the_edition_or_the_recommendation_in_the_ref_is_not_defaulted(server: Any, default_t0: None) -> None:
    for name, arguments in (
        ("itu_read", {"ref": "1.2", "edition": "T.0"}),
        ("itu_read", {"ref": "T.0§1.2"}),
        ("itu_read", {"ref": "T.0§1.2", "view": "refs"}),
        ("itu_cite", {"ref": "T.0§1.2¶1"}),
        ("itu_links", {"ref": "T.0§1.2"}),
        ("itu_search", {"query": "widgets", "edition": "T.0"}),
        ("itu_outline", {"edition": "T.0"}),
        ("itu_grep", {"pattern": "gadget", "edition": "T.0"}),
    ):
        assert "defaulted" not in _footer(_text(server, name, **arguments)), (name, arguments)


def test_defaulted_sits_between_relaxed_and_warning_in_the_footer_order() -> None:
    assert FOOTER_ORDER.index("relaxed") < FOOTER_ORDER.index("defaulted") < FOOTER_ORDER.index("warning")


def test_errata_says_defaulted_only_when_no_recommendation_was_named(server: Any) -> None:
    assert _footer(_text(server, "itu_errata")).get("defaulted") == "true"
    assert "defaulted" not in _footer(_text(server, "itu_errata", rec="T.0"))


def test_search_is_budgeted_and_next_resumes_where_it_stopped(server: Any) -> None:
    whole = _text(server, "itu_search", query="gadget", edition="T.0", limit=10, max_tokens=5000)
    assert "next" not in _footer(whole)
    refs = [line.split("  ")[0] for line in whole.splitlines() if line.startswith("T.0§")]
    assert len(refs) >= 3

    seen: list[str] = []
    for start in range(len(refs) + 1):
        page = _text(server, "itu_search", query="gadget", edition="T.0", limit=10, start=start, max_tokens=1)
        seen += [line.split("  ")[0] for line in page.splitlines() if line.startswith("T.0§")]
        nxt = _footer(page).get("next")
        if nxt is None:
            break
        assert nxt == f"start={start + 1}", "a one-token budget keeps exactly one hit and says where the rest starts"
    assert seen == refs, "paging by budget loses and repeats nothing"


def test_grep_says_defaulted_only_when_it_chose_the_edition(server: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from primarysource.itu import mcp

    monkeypatch.setattr(mcp, "DEFAULT_EDITION", "T.0")
    assert _footer(_text(server, "itu_grep", pattern="gadget")).get("defaulted") == "true"
    assert "defaulted" not in _footer(_text(server, "itu_grep", pattern="gadget", edition="T.0"))


# --- ia.compare_editions (the tool, over two invented editions) --------------------------------------------------


def test_compare_tool_reports_changed_sentences_and_cuts_at_its_budget(
    server: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    later = [
        "1.1 Widgets are counted whole. A gadget may be skipped; see clause 1.2 and Rec. ITU-T T.9 for more.\n"
        "1.2 Gadgets are ordered by size. They should be sorted before widgets, as in clause 1.1 and RFC 9999. "
        "A brand new closing sentence is added here with several words.\n"
        "1.3 Painting rules. Gadget number 1 shall be painted blue.\n"
    ]
    monkeypatch.setattr(text, "pages", lambda _path: later)
    index.build(LATER)
    both = {"edition_a": "T.0", "edition_b": "T.0#1111-11"}

    same = _text(server, "itu_compare", number="1.1", **both)
    assert "identical" in same and "defaulted" not in _footer(same)

    changed = _text(server, "itu_compare", number="1.2", **both)
    assert "- [¶1] Gadgets are ordered by colour." in changed
    assert "+ [¶1] Gadgets are ordered by size." in changed
    assert "+ [¶3] A brand new closing sentence" in changed

    cut = _text(server, "itu_compare", number="1.3", max_tokens=1, **both)
    assert "removed" in _footer(cut)["warning"], "a tiny budget says how many sentences it left out"

    missing = _text(server, "itu_compare", number="1.4", **both)
    assert "not in T.0#1111-11" in missing


def test_compare_reports_a_changed_symbol_in_both_the_tool_and_the_command(
    server: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    before = ["1.1 The count of widgets is < 5 in every box of this kind.\n"]
    after = ["1.1 The count of widgets is > 5 in every box of this kind.\n"]
    for edition, pages in ((SYNTHETIC, before), (LATER, after)):
        monkeypatch.setattr(text, "pages", lambda _path, pages=pages: pages)
        index.build(edition)
    out = _text(server, "itu_compare", number="1.1", edition_a="T.0", edition_b="T.0#1111-11")
    assert "~ a [¶1] The count of widgets is < 5" in out and "~ b [¶1] The count of widgets is > 5" in out
    assert "identical" not in out
    assert core_cli.main(["itu", "compare", "1.1", "T.0", "T.0#1111-11"]) == 0
    printed = capsys.readouterr().out
    assert "~ a [¶1] The count of widgets is < 5" in printed and "~ b [¶1] The count of widgets is > 5" in printed


def test_compare_command_ignores_punctuation_and_says_so(
    server: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(text, "pages", lambda _path: [PAGES[0].replace("counted whole.", "counted, whole.")])
    index.build(LATER)
    assert core_cli.main(["itu", "compare", "1.1", "T.0", "T.0#1111-11"]) == 0
    assert "identical, ignoring case, whitespace and punctuation" in capsys.readouterr().out
    assert core_cli.main(["itu", "compare", "1.9", "T.0", "T.0#1111-11"]) == 1
    assert "does not exist in" in capsys.readouterr().out


def test_the_normative_view_keeps_obligations_recommendations_and_permissions(
    server: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """ia.normative_view: like the RFC view, which keeps MAY beside MUST and SHOULD, a permission is listed."""
    out = _text(server, "itu_read", ref="T.0§1.1", view="normative")
    assert "1.1¶2  A gadget may be skipped" in out and "Widgets are counted whole" not in out
    assert "1.2¶2  They should be sorted" in _text(server, "itu_read", ref="T.0§1.2", view="normative")
    painted = _text(server, "itu_read", ref="T.0§1.3", view="normative")
    assert "1.3¶2  Gadget number 1 shall be painted blue." in painted
    assert "no sentence with shall, should, must or may" in _text(server, "itu_read", ref="T.0§1.4", view="normative")
    assert core_cli.main(["itu", "read", "T.0§1.1", "--view", "normative"]) == 0
    printed = capsys.readouterr().out
    assert "A gadget may be skipped" in printed and "Widgets are counted whole" not in printed

"""The ethertypes parsers, importer and readers over invented files."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ethertypes_fixture import IANA, IEEE, FakeTransport, sources

from primarysource import registry, terms
from primarysource.errors import LibError
from primarysource.ethertypes import COLLECTION, fetcher, importer, tools
from primarysource.ethertypes.fetcher import Response
from primarysource.ethertypes.importer import import_ethertypes
from primarysource.ethertypes.parse import parse_iana, parse_ieee, parse_ref
from primarysource.ethertypes.sources import SOURCES

VARIABLE = "PRIMARYSOURCE_ETHERTYPES_ACCEPT_TERMS"
GATED = {VARIABLE: "1"}


def run(base: Path, transport: FakeTransport | None = None, **kwargs: object) -> importer.Result:
    kwargs.setdefault("sources", sources())
    kwargs.setdefault("environ", GATED)
    kwargs.setdefault("sleep", lambda _s: None)
    return import_ethertypes(base=base, transport=transport or FakeTransport(), **kwargs)  # type: ignore[arg-type]


@pytest.fixture
def base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.delenv("PRIMARYSOURCE_READONLY", raising=False)
    monkeypatch.delenv(VARIABLE, raising=False)
    root = tmp_path / "ethertypes"
    run(root)
    return root


# --- parsers ---------------------------------------------------------------------------------------------------


def test_the_ieee_parser_places_fixed_columns_wrapped_protocol_text_and_a_value_listed_twice() -> None:
    table = parse_ieee(IEEE)
    assert table.problem_count == 0 and table.quirks == 1
    first = table.get(0x0A0A, 0x0A0A)
    assert first is not None and first.owner == "Gizmo Works"
    assert first.name == "Frobnicator Protocol, first line continued on a second line"
    assert first.notes == "1 Main Street; Gizmoville ZZ; US"
    assert table.get(0x0A0C, 0x0A0C, 1).owner == "Gizmo Works"  # type: ignore[union-attr]
    second = table.get(0x0A0C, 0x0A0C, 2)
    assert second is not None and second.owner == "Sprocket Ltd." and second.ref == "ethertypes:ieee/0a0c/2"
    assert table.get(0x0A0D, 0x0A0D) is not None, "a stray quotation mark before a value is read and counted"


def test_an_ieee_line_that_belongs_to_no_record_is_a_problem_and_a_wrong_file_is_refused() -> None:
    stray = IEEE + b"\r\nnot indented text at the left margin\r\n"
    table = parse_ieee(stray)
    assert [p.line for p in table.problems] == [len(IEEE.split(b"\r\n")) + 1]
    with pytest.raises(LibError, match="header"):
        parse_ieee(b"<html>not the file</html>\n")
    with pytest.raises(LibError, match="NUL"):
        parse_ieee(IEEE + b"\x00")


def test_the_iana_parser_splits_wrapped_cells_centred_on_the_value_line_and_stops_at_the_next_registry() -> None:
    table = parse_iana(IANA)
    assert table.problem_count == 0 and len(table.records) == 8
    names = {r.hex: r for r in table.records}
    assert names["0200"].name == "Formerly Gizmo PUP. Invalid as an Ethertype since 1983. Use 0x0A00."
    assert names["0200"].notes == "[Boggs, D., Gizmo Notes, 1979.]; [Sprocket]"
    assert names["0200"].extra == "Exp. Ethernet 512 (octal 1000)"
    assert names["0201"].name == "Formerly Gizmo Addr Trans. Invalid as an Ethertype since 1983. Use 0x0A01."
    assert names["0a0b-0a0d"].low == 0x0A0B and names["0a0b-0a0d"].high == 0x0A0D
    assert names["b7ea"].name.endswith("it is handed to the Sprocket unit for processing.")
    assert names["ff00"].name == "Gizmo private protocol. Not for general use."
    assert all("Registration" not in r.name for r in table.records)


def test_a_row_whose_decimal_and_hex_disagree_or_a_table_that_cannot_be_split_is_a_problem() -> None:
    wrong = IANA.replace(b"2570 ", b"2571 ", 1)
    assert [p.reason for p in parse_iana(wrong).problems] == ["decimal 2571 and hex 0A0A disagree"]
    with pytest.raises(LibError, match="header"):
        parse_iana(b"Internet Assigned Numbers Authority\n")
    # two wrapped lines between rows that no centring of two rows can account for
    lines = IANA.decode().split("\n")
    at = next(i for i, line in enumerate(lines) if line.startswith("41197"))
    lines[at + 1 : at + 1] = [" " * 64 + "one extra line"] * 3
    assert parse_iana("\n".join(lines).encode()).problem_count >= 1


def test_a_ref_names_one_record_or_is_refused() -> None:
    assert parse_ref("ethertypes:ieee/0800") == ("ieee", 0x0800, 0x0800, 1)
    assert parse_ref("IANA/0000-05DC") == ("iana", 0, 0x5DC, 1)
    assert parse_ref("ethertypes:ieee/8100/2") == ("ieee", 0x8100, 0x8100, 2)
    for bad in (
        "ethertypes:0800",
        "ethertypes:ieee/80",
        "ethertypes:ieee/05dc-0000",
        "ethertypes:ieee/0800/0",
        "x/0800",
    ):
        with pytest.raises(LibError):
            parse_ref(bad)


# --- importer --------------------------------------------------------------------------------------------------


def test_the_default_import_checks_robots_first_paces_names_the_program_and_leaves_the_gated_file_out(
    tmp_path: Path,
) -> None:
    transport = FakeTransport()
    sleeps: list[float] = []
    result = run(tmp_path / "e", transport, environ={}, sleep=sleeps.append)
    assert [o.source for o in result.outcomes] == ["iana"] and result.requests == 2
    assert result.skipped and VARIABLE in result.skipped[0]
    urls = [u for u, _ in transport.calls]
    assert urls == ["https://www.iana.org/robots.txt", SOURCES["iana"].url]
    for _, headers in transport.calls:
        assert headers["User-Agent"].startswith("primarysource/") and "Mozilla" not in headers["User-Agent"]
    assert len(sleeps) == 1 and sleeps[0] > 0, "the second request waited"
    assert not (tmp_path / "e" / "eth.txt").exists()
    assert (tmp_path / "e" / "ieee-802-numbers.txt").read_bytes() == IANA


def test_the_ieee_file_is_refused_before_any_request_without_the_owners_variable(tmp_path: Path) -> None:
    transport = FakeTransport()
    with pytest.raises(terms.TermsRefused) as refused:
        run(tmp_path / "e", transport, source="ieee", environ={})
    assert VARIABLE in refused.value.message and transport.calls == []
    assert not (tmp_path / "e").exists()


def test_with_the_variable_both_files_install_exactly_as_served_and_the_acknowledgement_is_recorded(
    tmp_path: Path,
) -> None:
    root = tmp_path / "e"
    result = run(root)
    assert [o.source for o in result.outcomes] == ["ieee", "iana"] and all(o.pinned for o in result.outcomes)
    assert result.requests == 4, "robots.txt for each host, then the two files"
    assert (root / "eth.txt").read_bytes() == IEEE
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["sources"]["ieee"]["sha256"] == result.outcomes[0].sha256
    assert manifest["sources"]["iana"]["size"] == len(IANA) and manifest["sources"]["ieee"]["fetched"]
    assert manifest["terms_acknowledgement"]["variable"] == VARIABLE
    assert list(manifest["terms_acknowledgement"]["documents"]) == ["eth.txt"], "only the gated file is recorded"


def test_a_second_run_costs_a_304_and_another_snapshot_needs_latest(tmp_path: Path) -> None:
    root = tmp_path / "e"
    run(root)
    again = run(root, FakeTransport())
    assert [o.status for o in again.outcomes] == ["unchanged", "unchanged"]
    newer = IANA.replace(b"Gizmo encapsulation", b"Gizmo encapsulation II")
    with pytest.raises(LibError) as refused:
        run(tmp_path / "f", FakeTransport(bodies={SOURCES["iana"].url: newer}), source="iana")
    assert "--latest" in str(refused.value.hint) and not (tmp_path / "f" / "ieee-802-numbers.txt").exists()
    out = run(tmp_path / "f", FakeTransport(bodies={SOURCES["iana"].url: newer}), source="iana", latest=True)
    assert out.outcomes[0].pinned is False


def test_a_body_with_a_line_that_cannot_be_placed_or_over_the_ceiling_writes_nothing(tmp_path: Path) -> None:
    bad = IEEE + b"\r\nstray text at the margin\r\n"
    with pytest.raises(LibError, match="cannot be placed"):
        run(tmp_path / "a", FakeTransport(bodies={SOURCES["ieee"].url: bad}), source="ieee", latest=True)
    assert not (tmp_path / "a" / "eth.txt").exists()
    huge = Response(200, {}, b"x" * (fetcher.MAX_BYTES + 1))
    with pytest.raises(LibError, match="over"):
        run(tmp_path / "b", FakeTransport(plan={SOURCES["iana"].url: huge}), source="iana")
    assert not (tmp_path / "b" / "ieee-802-numbers.txt").exists()


def test_robots_disallow_or_an_unreachable_robots_file_stops_the_fetch_and_a_404_allows_it(tmp_path: Path) -> None:
    deny = Response(200, {}, b"User-agent: *\nDisallow: /assignments/\n")
    transport = FakeTransport(plan={"https://www.iana.org/robots.txt": deny})
    with pytest.raises(LibError, match="robots.txt disallows"):
        run(tmp_path / "a", transport, source="iana")
    assert [u for u, _ in transport.calls] == ["https://www.iana.org/robots.txt"]
    down = FakeTransport(plan={"https://www.iana.org/robots.txt": Response(503, {}, b"")})
    with pytest.raises(LibError, match="not allowed"):
        run(tmp_path / "b", down, source="iana")
    assert run(tmp_path / "c", FakeTransport(), source="ieee").outcomes[0].source == "ieee", "a 404 means no rules"


@pytest.mark.parametrize("status", [401, 403, 429])
def test_a_refused_robots_file_closes_the_host(status: int) -> None:
    transport = FakeTransport(plan={"https://www.iana.org/robots.txt": Response(status, {}, b"")})
    pacer = fetcher.Pacer(transport, sleep=lambda _: None)
    with pytest.raises(LibError, match=f"HTTP {status}.*not allowed") as refused:
        pacer.fetch(SOURCES["iana"].url)
    assert "try again later" in str(refused.value.hint)
    assert [u for u, _ in transport.calls] == ["https://www.iana.org/robots.txt"]


@pytest.mark.parametrize("status", [400, 404, 410])
def test_another_4xx_for_the_robots_file_means_no_rules(status: int) -> None:
    transport = FakeTransport(plan={"https://www.iana.org/robots.txt": Response(status, {}, b"")})
    pacer = fetcher.Pacer(transport, sleep=lambda _: None)
    assert pacer.fetch(SOURCES["iana"].url).status == 200


def test_a_crawl_delay_in_robots_txt_raises_the_spacing(tmp_path: Path) -> None:
    slow = Response(200, {}, b"User-agent: *\nCrawl-delay: 30\n")
    waits: list[float] = []
    run(
        tmp_path / "e",
        FakeTransport(plan={"https://www.iana.org/robots.txt": slow}),
        source="iana",
        sleep=waits.append,
    )
    assert waits and waits[0] >= 5
    pacer = fetcher.Pacer(FakeTransport(plan={"https://www.iana.org/robots.txt": slow}), sleep=waits.append)
    pacer.fetch(SOURCES["iana"].url)
    assert pacer.interval == 30.0


def test_a_crawl_delay_over_a_day_refuses_the_host_and_sleeps_for_none_of_it() -> None:
    endless = Response(200, {}, b"User-agent: *\nCrawl-delay: 1e308\n")
    transport = FakeTransport(plan={"https://www.iana.org/robots.txt": endless})
    waits: list[float] = []
    pacer = fetcher.Pacer(transport, sleep=waits.append)
    with pytest.raises(LibError, match="seconds between requests"):
        pacer.fetch(SOURCES["iana"].url)
    assert not waits and [u for u, _ in transport.calls] == ["https://www.iana.org/robots.txt"]


@pytest.mark.parametrize(
    ("robots", "allowed"),
    [
        ("User-agent: *\nDisallow: /elsewhere/\n\nUser-agent: *\nDisallow: /assignments/\n", False),
        ("User-agent: primarysource\nAllow: /\n\nUser-agent: primarysource\nDisallow: /assignments/ieee\n", False),
        ("User-agent: *\nAllow: /\nDisallow: /assignments/\n", False),
        ("User-agent: *\nDisallow: /assignments/\nAllow: /assignments/ieee-802-numbers/\n", True),
        ("User-agent: *\nDisallow: /*/ieee-802-numbers.txt$\n", False),
        ("User-agent: *\nAllow: /\n\nUser-agent: primarysource\nDisallow: /\n", False),
        ("User-agent: *\nDisallow: /\n\nUser-agent: primarysource\nDisallow:\n", True),
    ],
    ids=["repeated-star", "repeated-named", "longest-disallow", "longest-allow", "wildcard", "named", "named-open"],
)
def test_repeated_groups_are_combined_and_the_longest_rule_wins(robots: str, allowed: bool) -> None:
    plan = {"https://www.iana.org/robots.txt": Response(200, {}, robots.encode())}
    transport = FakeTransport(plan=plan)
    pacer = fetcher.Pacer(transport, sleep=lambda _: None)
    if allowed:
        assert pacer.fetch(SOURCES["iana"].url).status == 200
    else:
        with pytest.raises(LibError, match="robots.txt disallows"):
            pacer.fetch(SOURCES["iana"].url)
    assert len(transport.calls) == (2 if allowed else 1)


def test_a_crawl_delay_over_the_shared_cap_is_still_honoured_in_full() -> None:
    slow = Response(200, {}, b"User-agent: *\nCrawl-delay: 120\n")
    pacer = fetcher.Pacer(FakeTransport(plan={"https://www.iana.org/robots.txt": slow}), sleep=lambda _: None)
    pacer.fetch(SOURCES["iana"].url)
    assert pacer.interval == 120.0


def test_only_the_two_https_hosts_are_fetched_and_a_faster_interval_or_a_read_only_library_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for url in ("http://www.iana.org/x", "https://example.com/x", "https://www.iana.org.evil.test/x"):
        with pytest.raises(LibError, match="refusing"):
            fetcher.check_url(url)
    with pytest.raises(LibError, match="interval"):
        run(tmp_path / "e", interval=1.0)
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    with pytest.raises(LibError, match="read-only"):
        run(tmp_path / "e")


# --- readers ---------------------------------------------------------------------------------------------------


def test_lookup_by_hex_value_names_both_sources_a_range_that_holds_it_and_cites_the_retrieval(base: Path) -> None:
    out = tools.lookup("0x0A0A")
    assert "ethertypes:iana/0a0a  0a0a  Frobnicator Protocol (FP)" in out
    assert (
        "ethertypes:ieee/0a0a  0a0a  Frobnicator Protocol, first line continued on a second line  [Gizmo Works]"
        in out
    )
    assert (
        "cite: EtherType registry: IEEE eth.txt retrieved " in out and "IANA ieee-802-numbers.txt retrieved " in out
    )
    inside = tools.lookup("0a0c")
    assert "ethertypes:ieee/0a0c  " in inside and "ethertypes:ieee/0a0c/2  " in inside
    assert "ethertypes:iana/0a0b-0a0d" in inside and "is inside this range" in inside
    assert "ethertypes:iana/0000-05dc" in tools.lookup("0100", source="iana")


def test_lookup_by_ref_and_by_name_and_an_unlisted_value_is_an_error_with_a_hint(base: Path) -> None:
    one = tools.lookup("ethertypes:ieee/0a0c/2")
    assert (
        one.startswith("ethertypes:ieee/0a0c/2  0a0c  Frobnicator Bulk, second holder")
        and "owner: Sprocket Ltd." in one
    )
    assert (
        "cite: EtherType registry: IEEE eth.txt retrieved" in one and "ethertypes:ieee/0a0c/2" in one.splitlines()[-2]
    )
    named = tools.lookup("frobnicator bulk")
    assert named.index("ethertypes:ieee/0a0c  ") < named.index("ethertypes:ieee/0a0c/2  ")
    assert "ethertypes:iana/0a0a" not in tools.lookup("bulk")
    with pytest.raises(LibError, match="0xdead is not in") as missing:
        tools.lookup("dead")
    assert "unassigned" in str(missing.value.hint)
    with pytest.raises(LibError, match="no EtherType name or holder matches"):
        tools.lookup("nonesuch", by="name")
    with pytest.raises(LibError, match="not in IEEE"):
        tools.lookup("ethertypes:ieee/ffff")
    with pytest.raises(LibError, match="hex value"):
        tools.lookup("zzz", by="value")


def test_a_name_lookup_does_not_match_addresses_but_search_does(base: Path) -> None:
    assert "ethertypes:ieee/0a0a" in tools.search("gizmoville")
    with pytest.raises(LibError, match="no EtherType name or holder matches") as err:
        tools.lookup("gizmoville", by="name")
    assert "addresses" in str(err.value.hint)
    assert "ethertypes:ieee/0a0a" in tools.lookup("gizmo works")


def test_search_list_and_sources_page_with_the_next_cursor(base: Path) -> None:
    hits = tools.search("gizmo")
    assert "ethertypes:iana/a0ed" in hits and "ethertypes:ieee/0a0a" in hits
    assert "no record matches" in tools.search("nonesuch")
    first = tools.listing(limit=3)
    assert "span: 1-3 of " in first and "next: start=3" in first
    assert "next:" not in tools.listing(start=0, limit=200)
    assert tools.listing(source="iana", limit=1).startswith("ethertypes:iana/0000-05dc")
    summary = tools.sources()
    assert "ieee: IEEE EtherType registry" in summary and "pinned snapshot" in summary
    with pytest.raises(LibError):
        tools.search("x", limit=0)


def test_a_missing_import_is_an_error_whose_action_is_the_import_command(tmp_path: Path) -> None:
    with pytest.raises(LibError) as err:
        tools.lookup("0800", base=tmp_path / "none")
    assert err.value.action == "primarysource ethertypes import"
    with pytest.raises(LibError, match="not imported"):
        tools.search("arp", source="ieee", base=tmp_path / "none")


def test_a_file_changed_after_import_is_refused(base: Path) -> None:
    (base / "ieee-802-numbers.txt").write_bytes(IANA + b"\n")
    with pytest.raises(LibError, match="changed after import"):
        tools.search("gizmo", source="iana")


def test_the_collection_is_registered_with_its_prefix_and_its_refs_round_trip() -> None:
    assert registry.BUILTIN["ethertypes"].startswith("primarysource.ethertypes:COLLECTION")
    assert COLLECTION.prefix == "ethertypes_" and COLLECTION.name == "ethertypes"
    ref = COLLECTION.grammar.parse("ethertypes:IANA/0000-05DC")
    assert ref.doc == "ethertypes" and ref.section == "iana/0000-05dc"
    assert COLLECTION.grammar.format(ref) == "ethertypes:iana/0000-05dc"

"""Typed aliases and the ranking of a whole-file lookup. Real file and registry names appear (an alias is made of
them); every row is invented."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from iana_fixture import NAME, install, table

from primarysource import registry
from primarysource.errors import LibError
from primarysource.iana import COLLECTION, aliases, catalogue, reader
from primarysource.iana import cli as iana_cli


@pytest.fixture(autouse=True)
def _writable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_READONLY", raising=False)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    return tmp_path


def _put(home: Path, name: str, registry_id: str, rows: list[dict[str, str]]) -> None:
    install(home, name, body=table(name, registry_id, rows), manifest=False)


def _lines(text: str) -> list[str]:
    return text.split("\n\ncite: ")[0].splitlines()


def test_every_alias_names_a_catalogued_file_and_collides_with_no_file_name() -> None:
    files = {e.name for e in catalogue.ENTRIES}  # an alias's file need not be catalogued: any name imports
    for alias in aliases.ALIASES.values():
        assert catalogue.NAME.fullmatch(alias.file), alias.name
        assert alias.name not in files
        assert catalogue.NAME.fullmatch(alias.name)
        assert alias.registry and alias.columns
    assert {"dhcp-option", "pxe-arch", "dhcpv6-option", "ethertype", "port", "dns-rr-type"} <= set(aliases.ALIASES)
    assert {"http-status", "http-method", "protocol-number"} <= set(aliases.ALIASES)


def test_an_alias_parses_to_the_registry_it_stands_for() -> None:
    assert reader.parse_ref("dhcp-option") == reader.Target(
        "bootp-dhcp-parameters", "options", None, None, "dhcp-option"
    )
    assert reader.parse_ref("iana:dhcp-option#93").value == "93"
    assert reader.parse_ref("dhcp-option#93¶2").para == 2
    assert reader.parse_ref("dhcp-option¶5").para == 5
    assert reader.parse_ref("port").registry == "service-names-port-numbers"
    with pytest.raises(LibError, match="already names") as caught:
        reader.parse_ref("dhcp-option§options")
    assert "dhcp-option#<value>" in caught.value.hint
    assert COLLECTION.grammar.format(COLLECTION.grammar.parse("dhcp-option#93")) == (
        "bootp-dhcp-parameters§options#93"
    )


def test_dhcp_option_looks_up_by_value_and_reads_the_registry(home: Path) -> None:
    rows = [
        {"value": "0", "name": "Pad"},
        {"value": "93", "name": "Client System", "description": "invented arch"},
        {"value": "100-199", "description": "Unassigned"},
    ]
    _put(home, "bootp-dhcp-parameters", "options", rows)
    out = reader.lookup("dhcp-option", "93")
    assert _lines(out) == [
        "bootp-dhcp-parameters§options¶2  Invented Table: "
        "value: 93 | name: Client System | description: invented arch"
    ]
    assert "name: Pad" in reader.lookup("dhcp-option", "0")
    # a per-registry lookup is unchanged: the range is a result there
    assert "description: Unassigned" in reader.lookup("dhcp-option", "150")
    assert reader.read("dhcp-option#93").count("¶") >= 1 and "Client System" in reader.read("dhcp-option#93")
    assert "¶3 value: 100-199" in reader.read("dhcp-option¶3")
    assert "Pad" in reader.read(
        "dhcp-option"
    ) and "source: https://www.iana.org/assignments/bootp-dhcp-parameters" in (reader.read("dhcp-option"))
    assert reader.read("dhcp-option#999").startswith("no record in options has value '999'")


def test_pxe_arch_matches_bytes_written_apart(home: Path) -> None:
    _put(
        home,
        "dhcpv6-parameters",
        "processor-architecture",
        [
            {"value": "0x00 0x06", "description": "invented six"},
            {"value": "0x00 0x07", "description": "invented seven"},
        ],
    )
    assert "invented seven" in reader.lookup("pxe-arch", "7")
    assert "invented seven" in reader.lookup("pxe-arch", "0x0007")
    assert "invented six" not in reader.lookup("pxe-arch", "7")


def test_dhcpv6_option_dns_rr_type_http_and_protocol_aliases(home: Path) -> None:
    _put(home, "dhcpv6-parameters", "dhcpv6-parameters-2", [{"value": "23", "description": "INVENTED_DNS"}])
    _put(
        home,
        "dns-parameters",
        "dns-parameters-4",
        [{"type": "ZZ", "value": "28"}, {"type": "Reserved", "value": "0"}],
    )
    _put(home, "http-status-codes", "http-status-codes-1", [{"value": "404", "description": "Invented Gone"}])
    _put(home, "http-methods", "methods", [{"value": "FETCH", "safe": "yes"}])
    _put(home, "protocol-numbers", "protocol-numbers-1", [{"value": "6", "name": "INV", "description": "x"}])
    assert "INVENTED_DNS" in reader.lookup("dhcpv6-option", "23")
    assert "type: ZZ" in reader.lookup("dns-rr-type", "28")
    assert "type: ZZ" in reader.lookup("dns-rr-type", "zz")  # by mnemonic
    assert "Invented Gone" in reader.lookup("http-status", "404")
    assert "value: FETCH" in reader.lookup("http-method", "fetch")
    assert "name: INV" in reader.lookup("protocol-number", "6")
    assert "name: INV" in reader.lookup("protocol-number", "inv")


def test_ethertype_matches_decimal_or_bare_hex_in_the_hex_column(home: Path) -> None:
    _put(
        home,
        "ieee-802-numbers",
        "ieee-802-numbers-1",
        [
            {"type_decimal": "0000-1500", "type_hex": "0000-05DC", "description": "invented length"},
            {"type_decimal": "2048", "type_hex": "0800", "description": "invented v4"},
            {"type_decimal": "34525", "type_hex": "86DD", "description": "invented v6"},
        ],
    )
    assert "invented v4" in reader.lookup("ethertype", "2048")
    assert "invented v4" in reader.lookup("ethertype", "0x0800")
    assert "invented v6" in reader.lookup("ethertype", "0x86dd")
    assert "invented length" in reader.lookup("ethertype", "0x05dc")  # a hex range counts
    assert "invented v4" not in reader.lookup("ethertype", "0x0801")


def test_port_matches_the_number_column_across_transports(home: Path) -> None:
    _put(
        home,
        "service-names-port-numbers",
        "service-names-port-numbers",
        [
            {"name": "invented", "protocol": "tcp", "number": "4242"},
            {"name": "invented", "protocol": "udp", "number": "4242"},
            {"name": "other", "protocol": "tcp", "number": "4243", "description": "mentions 4242"},
            {"name": "span", "protocol": "tcp", "number": "5000-5009"},
        ],
    )
    out = reader.lookup("port", "4242")
    assert [line.split("  ")[0] for line in _lines(out)] == [
        "service-names-port-numbers§service-names-port-numbers¶1",
        "service-names-port-numbers§service-names-port-numbers¶2",
    ]
    assert "protocol: tcp" in out and "protocol: udp" in out
    assert "name: span" in reader.lookup("port", "5005")
    assert "name: invented" in reader.lookup("port", "invented")  # a service name finds it too
    assert reader.read("port#4242").count("protocol:") == 2
    assert reader.lookup("port", "1").startswith("no record has value '1'")


def test_an_unknown_alias_names_the_known_ones_but_a_missing_file_still_names_the_import(home: Path) -> None:
    with pytest.raises(LibError, match="neither an imported registry file nor a known alias") as caught:
        reader.lookup("dhcp-optoin", "93")
    assert not caught.value.action
    for name in aliases.ALIASES:
        assert name in caught.value.hint
    with pytest.raises(LibError, match="is not imported") as missing:
        reader.lookup("dhcp-option", "93")
    assert missing.value.action == "primarysource iana import bootp-dhcp-parameters"
    with pytest.raises(LibError, match="is not imported") as catalogued:
        reader.read("dns-parameters")
    assert catalogued.value.action == "primarysource iana import dns-parameters"


def test_the_listing_shows_the_aliases_and_whether_their_file_is_imported(home: Path) -> None:
    _put(home, "http-methods", "methods", [{"value": "FETCH"}])
    out = reader.listing()
    assert "aliases (accepted wherever a ref is" in out
    assert "http-method  ->  http-methods§methods" in out and out.count("[not imported]") >= 1
    for name in aliases.ALIASES:
        assert f"\n{name}  ->  " in out
    line = next(x for x in out.splitlines() if x.startswith("http-method  ->"))
    assert line.endswith("[imported]")


def test_the_cli_and_the_server_take_an_alias(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _put(home, "http-status-codes", "http-status-codes-1", [{"value": "404", "description": "Invented Gone"}])
    assert iana_cli.main(["lookup", "http-status", "404"]) == 0
    assert "Invented Gone" in capsys.readouterr().out
    assert iana_cli.main(["lookup", "nope-alias", "404"]) == 1
    assert "known alias" in capsys.readouterr().err
    pytest.importorskip("mcp")
    server = registry.attribute(COLLECTION, COLLECTION.server, "server")
    result = asyncio.run(server.call_tool("iana_lookup", {"registry": "http-status", "value": "404"}))
    assert "Invented Gone" in str(result)
    result = asyncio.run(server.call_tool("iana_read", {"ref": "http-status#404"}))
    assert "Invented Gone" in str(result)


GADGETS = (
    ("g-0", "Gadget Placeholders", [{"value": "0-255", "description": "Unassigned"}]),
    ("g-1", "Gadget Options", [{"value": "93", "description": "invented real"}]),
    (
        "g-2",
        "Gadget Subtypes",
        [{"value": "90-99", "description": "invented span record"}, {"value": "80-255", "description": "Unassigned"}],
    ),
    (
        "g-3",
        "Gadget Kinds",
        [{"value": "10-200", "description": "Reserved"}, {"value": "93", "description": "invented twin"}],
    ),
    ("g-4", "Gadget Zero", [{"value": "0", "description": "Reserved"}]),
)


def _gadgets(home: Path) -> None:
    """An invented file of five registries, three of which hold placeholder ranges around the value 93."""
    parts = "".join(
        f'<registry id="{rid}"><title>{title}</title>'
        + "".join("<record>" + "".join(f"<{k}>{v}</{k}>" for k, v in row.items()) + "</record>" for row in rows)
        + "</registry>"
        for rid, title, rows in GADGETS
    )
    xml = (
        '<registry xmlns="http://www.iana.org/assignments" id="demo-gadgets"><title>Gadgets</title>'
        f"<updated>2031-02-03</updated>{parts}</registry>"
    )
    install(home, "demo-gadgets", body=xml.encode("utf-8"), manifest=False)


def test_a_whole_file_lookup_ranks_exact_values_first_and_drops_unassigned_ranges(home: Path) -> None:
    _gadgets(home)
    out = reader.lookup("demo-gadgets", "93")
    rows = _lines(out)
    # exact values first (file order), then the real range; the two placeholder ranges are left out and counted
    assert [r.split("  ")[0] for r in rows[:3]] == ["demo-gadgets§g-1¶1", "demo-gadgets§g-3¶2", "demo-gadgets§g-2¶1"]
    assert "invented span record" in rows[2]
    assert rows[3] == "note: 3 Unassigned or Reserved range(s) also contain 93; left out"
    assert len(rows) == 4 and "Unassigned" not in "\n".join(rows[:3])
    # a single registry is not filtered
    assert "description: Unassigned" in reader.lookup("demo-gadgets§g-0", "93")


def test_an_exact_reserved_row_is_kept_and_a_lookup_of_only_placeholders_says_so(
    home: Path,
) -> None:
    _gadgets(home)
    zero = _lines(reader.lookup("demo-gadgets", "0"))
    assert zero[0].startswith("demo-gadgets§g-4¶1") and "description: Reserved" in zero[0]  # its own value: kept
    assert zero[1] == "note: 1 Unassigned or Reserved range(s) also contain 0; left out"
    only = reader.lookup("demo-gadgets", "150")
    rows = _lines(only)
    assert rows[-1] == "note: no assigned record has value 150; only Unassigned or Reserved ranges contain it"
    assert len(rows) == 4 and all("Unassigned" in r or "Reserved" in r for r in rows[:-1])


def test_the_fixture_whole_file_lookup_is_unchanged_for_a_value_with_one_record(home: Path) -> None:
    install(home)
    assert "name: ALL" in reader.lookup(NAME, "65535")
    out = reader.lookup(NAME, "150")  # only the Unassigned range holds it: shown, with the note
    assert "name: Unassigned" in out and "no assigned record has value 150" in out


def test_an_alias_value_ref_finds_a_row_by_name_as_lookup_does(home: Path) -> None:
    _put(home, "dns-parameters", "dns-parameters-4", [{"type": "ZZ", "value": "28"}])
    _put(home, "protocol-numbers", "protocol-numbers-1", [{"value": "6", "name": "INV"}])
    assert "type: ZZ" in reader.read("dns-rr-type#zz")
    assert "name: INV" in reader.read("protocol-number#inv")
    assert "type: ZZ" in reader.read("dns-parameters§dns-parameters-4#ZZ")
    assert "value 28" in reader.cite("dns-rr-type#zz")


def test_citing_a_value_no_record_has_is_an_error(home: Path) -> None:
    _put(home, "protocol-numbers", "protocol-numbers-1", [{"value": "6", "name": "INV"}])
    with pytest.raises(LibError, match="nothing to cite") as caught:
        reader.cite("protocol-number#77")
    assert "protocol-numbers§protocol-numbers-1" in caught.value.hint
    assert reader.read("protocol-number#77").startswith("no record")  # a read still says so in its result


def test_an_alias_number_is_not_found_in_a_column_the_alias_does_not_name(home: Path) -> None:
    _put(
        home,
        "ieee-802-numbers",
        "ieee-802-numbers-1",
        [{"type_decimal": "1536", "type_hex": "0600", "exp_octal": "3000", "description": "invented"}],
    )
    assert reader.lookup("ethertype", "3000").startswith("no record has value '3000'")
    assert reader.read("ethertype#3000").startswith("no record")
    assert "invented" in reader.lookup("ieee-802-numbers§ieee-802-numbers-1", "3000")  # no alias: any column


def test_bare_hex_that_also_reads_as_decimal_finds_the_hex_row(home: Path) -> None:
    _put(
        home,
        "ieee-802-numbers",
        "ieee-802-numbers-1",
        [
            {"type_decimal": "0000-1500", "type_hex": "0000-05DC", "description": "invented length"},
            {"type_decimal": "2054", "type_hex": "0806", "description": "invented resolver"},
        ],
    )
    out = reader.lookup("ethertype", "0806")  # decimal 806 is in the range; 0806 is also how the type is written
    assert "invented resolver" in out and "invented length" in out
    assert "invented resolver" in reader.read("ethertype#0806")


def test_search_file_refuses_an_alias_or_unknown_name_without_suggesting_its_import(home: Path) -> None:
    with pytest.raises(LibError, match="is an alias") as aliased:
        reader.search("x", file="pxe-arch")
    assert "dhcpv6-parameters" in aliased.value.hint and not aliased.value.action
    with pytest.raises(LibError, match="neither an imported registry file nor a known alias") as unknown:
        reader.search("x", file="nosuch")
    assert not unknown.value.action
    with pytest.raises(LibError, match="is not imported") as missing:
        reader.search("x", file="dns-parameters")
    assert missing.value.action == "primarysource iana import dns-parameters"

"""pciids QA regressions on an invented file: id search, ranking, `decode`, and tolerant refs. No real entries."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.pciids import server, tools
from primarysource.pciids.parse import parse_ref

BODY = (
    b"# Version: 2099.02.03\n"
    b"# Date:    2099-02-03 00:00:00\n"
    b"aaa1  Acme Virtual Labs\n"
    b"\t1000  Acme virtual network device\n"
    b"\t1041  Acme 1.0 network device\n"
    b"\t\taaa1 1100  Acme guest\n"
    b"\t1050  Acme 1.0 display\n"
    b"bbb2  Bolt Systems\n"
    b"\t0001  Bolt bridge\n"
    b"\t1041  Bolt widget 1041 controller\n"
    b"\t\taaa1 1100  Acme guest\n"
    b"\t\tbbb2 0042  Bolt OEM\n"
    b"cccc  Acme virtual cousins\n"
    b"\t0009  Cousin Acme network device\n"
    b"1041  Numeric Vendor\n"
    b"\t0001  Numeric thing\n"
    b"\n"
    b"C 0c  Serial bus controller\n"
    b"\t03  USB controller\n"
    b"\t\t30  XHCI\n"
    b"C 03  Display controller\n"
    b"\t00  VGA compatible controller\n"
    b"\t\t00  VGA controller\n"
)


@pytest.fixture
def base(tmp_path: Path) -> Path:
    (tmp_path / "pci.ids").write_bytes(BODY)
    return tmp_path


def refs(text: str) -> list[str]:
    return [line.split("  ")[0] for line in text.split("\n\n")[0].splitlines()]


def test_a_four_digit_word_matches_ids_with_the_vendor_first_then_its_devices(base: Path) -> None:
    hits = refs(tools.search("aaa1", base=base))
    assert hits[0] == "pciids:aaa1" and hits[1:4] == ["pciids:aaa1:1000", "pciids:aaa1:1041", "pciids:aaa1:1050"]


def test_the_0x_prefix_and_capitals_are_ignored_in_a_search(base: Path) -> None:
    assert refs(tools.search("0xAAA1 0x1041", base=base))[0] == "pciids:aaa1:1041"
    assert refs(tools.search("AAA1:1041", base=base))[0] == "pciids:aaa1:1041"


def test_a_device_id_found_under_every_vendor_and_the_vendor_with_that_id_ranks_first(base: Path) -> None:
    hits = refs(tools.search("1041", base=base))
    assert hits[0] == "pciids:1041", "the vendor that owns the id comes before devices that carry it"
    assert {"pciids:aaa1:1041", "pciids:bbb2:1041"} <= set(hits)


def test_a_word_that_is_only_letters_is_a_name_unless_written_with_0x(base: Path) -> None:
    assert "no entry matches" in tools.search("cccd", base=base)
    assert refs(tools.search("0xcccc", base=base))[0] == "pciids:cccc"


def test_an_absent_id_says_so_by_name_of_the_kind_of_id(base: Path) -> None:
    out = tools.search("9999", base=base)
    assert "no entry matches '9999'" in out and "no vendor, device or subsystem id 9999 in pci.ids 2099.02.03" in out


def test_a_word_in_the_entrys_own_name_outranks_one_found_only_in_the_vendor_above(base: Path) -> None:
    hits = refs(tools.search("acme network", base=base))
    assert hits[0] in {"pciids:aaa1:1000", "pciids:cccc:0009"}
    assert hits.index("pciids:aaa1:1000") < hits.index("pciids:aaa1:1041:aaa1:1100")


def test_a_vendor_ranks_before_its_devices_and_devices_before_subsystems(base: Path) -> None:
    hits = refs(tools.search("bolt", base=base))
    assert hits[0] == "pciids:bbb2"
    assert hits.index("pciids:bbb2:0001") < hits.index("pciids:bbb2:1041:bbb2:0042")


def test_decode_names_vendor_device_and_subsystem_in_one_answer(base: Path) -> None:
    out = tools.decode("0xAAA1:0x1041 aaa1:1100", base=base)
    assert out.splitlines()[:3] == [
        "vendor aaa1  Acme Virtual Labs  [pciids:aaa1]",
        "device aaa1:1041  Acme 1.0 network device  [pciids:aaa1:1041]",
        "subsystem aaa1:1100  Acme guest  (subsystem vendor aaa1: Acme Virtual Labs)  [pciids:aaa1:1041:aaa1:1100]",
    ]
    assert "cite: PCI ID Database pci.ids 2099.02.03" in out
    assert tools.decode("[aaa1:1041]", base=base).splitlines()[1].startswith("device aaa1:1041")


def test_decode_of_a_bare_vendor_and_of_a_class_code(base: Path) -> None:
    assert tools.decode("BBB2", base=base).splitlines()[0] == "vendor bbb2  Bolt Systems  [pciids:bbb2]"
    xhci = tools.decode("0x0c0330", base=base).splitlines()
    assert xhci[:3] == [
        "pciids:class/0c  Serial bus controller  [class]",
        "pciids:class/0c/03  USB controller  [subclass]",
        "pciids:class/0c/03/30  XHCI  [programming interface]",
    ]
    assert tools.decode("class 0c03", base=base).splitlines()[1].startswith("pciids:class/0c/03  USB")


def test_decode_marks_what_pci_ids_lacks_but_refuses_an_unknown_vendor_or_class(base: Path) -> None:
    missing_device = tools.decode("aaa1:ffff", base=base)
    assert (
        "device aaa1:ffff  not listed in pci.ids" in missing_device
        and "pciids_lookup('pciids:aaa1')" in missing_device
    )
    missing_sub = tools.decode("aaa1:1041 bbb2:ffff", base=base)
    assert "subsystem bbb2:ffff  not listed under that device (subsystem vendor bbb2: Bolt Systems)" in missing_sub
    assert "(not listed in pci.ids)" in tools.decode("0c0399", base=base)
    with pytest.raises(LibError, match="vendor dead is not in pci.ids 2099.02.03") as gone:
        tools.decode("dead:0001", base=base)
    assert "pciids_search" in str(gone.value.hint)
    with pytest.raises(LibError, match="class 7f is not in pci.ids"):
        tools.decode("7f0000", base=base)


def test_decode_refuses_what_it_cannot_read_instead_of_guessing(base: Path) -> None:
    for bad in ("", "hello", "aaa1:1041 zz", "aaa1:1041 aaa1:1100 aaa1:1100"):
        with pytest.raises(LibError):
            tools.decode(bad, base=base)


def test_refs_take_0x_capitals_brackets_and_a_class_written_together() -> None:
    assert parse_ref("pciids:0xAAA1:0x1041") == ("vendor", ("aaa1", "1041"))
    assert parse_ref("[aaa1:1041]") == ("vendor", ("aaa1", "1041"))
    assert parse_ref("pciids:class/0c0330") == ("class", ("0c", "03", "30"))
    assert parse_ref("pciids:class/0x0c03") == ("class", ("0c", "03"))
    assert parse_ref("pciids:class/0c/03") == ("class", ("0c", "03"))
    with pytest.raises(LibError):
        parse_ref("pciids:class/0c03300")


def test_lookup_accepts_a_0x_ref_and_a_missing_vendor_points_at_id_search(base: Path) -> None:
    assert tools.lookup("pciids:0xaaa1:0x1041", base=base).startswith("pciids:aaa1:1041  Acme 1.0 network device")
    with pytest.raises(LibError) as gone:
        tools.lookup("pciids:dead", base=base)
    assert "id" in str(gone.value.hint) and "pciids_decode" in str(gone.value.hint)


def test_the_server_registers_decode_and_names_it_in_its_instructions() -> None:
    assert hasattr(server, "pciids_decode") and "pciids_decode(" in server.INSTRUCTIONS
    assert "pciids_decode" in {tool.name for tool in server.server._tool_manager.list_tools()}

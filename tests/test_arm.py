"""arm: the source list, the local-only manuals, and the machine-readable data on an invented archive.

Nothing is fetched and no document text is used: the archive is built here from invented registers, one
instruction and
one feature, in the shape the real Arm JSON has (`_type` names, ranges as start and width).
"""

from __future__ import annotations

import gzip
import io
import json
import tarfile
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from primarysource import registry
from primarysource.arm import paths
from primarysource.arm.mrs import bundles, fetch, library, render, store
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.refdocs import load_sources, parse_sources

LICENCE = {"copyright": "Copyright (c) invented", "info": "invented BSD notice"}
META = {"license": LICENCE, "version": {"architecture": "vINV", "ref": "inv_rel", "build": "1", "schema": "9.9"}}
TRUE = {"_type": "AST.Bool", "value": True}


def _field(name: str, start: int, width: int, values: list[str]) -> dict[str, object]:
    return {
        "_type": "Fields.Field",
        "name": name,
        "rangeset": [{"_type": "Range", "start": start, "width": width}],
        "values": {
            "_type": "Valuesets.Values",
            "values": [{"_type": "Values.Value", "value": f"'{v}'"} for v in values],
        },
    }


def _feature_call(name: str) -> dict[str, object]:
    return {
        "_type": "AST.Function",
        "name": "IsFeatureImplemented",
        "arguments": [{"_type": "AST.Identifier", "value": name}],
        "parameters": [],
    }


def _register(name: str, state: str) -> dict[str, object]:
    return {
        "_type": "Register",
        "name": name,
        "state": state,
        "condition": TRUE,
        "accessors": [
            {
                "_type": "Accessors.SystemAccessor",
                "name": "A64.MRS",
                "condition": TRUE,
                "encoding": [
                    {
                        "asmvalue": name,
                        "encodings": {
                            "op0": {"_type": "Values.Value", "value": "'11'"},
                            "op1": {"_type": "Values.Value", "value": "'100'"},
                            "CRn": {"_type": "Values.Value", "value": "'0001'"},
                            "CRm": {"_type": "Values.Value", "value": "'0001'"},
                            "op2": {"_type": "Values.Value", "value": "'000'"},
                        },
                    }
                ],
            }
        ],
        "bitfields": [
            {
                "_type": "Fields.ConditionalBitfields",
                "options": [
                    {"condition": _feature_call("FEAT_ZED"), "bitfields": [_field("ZEDBIT", 1, 3, ["000", "111"])]},
                    {
                        "condition": TRUE,
                        "bitfields": [
                            {"_type": "Fields.Reserved", "value": "RES0", "rangeset": [{"start": 1, "width": 3}]}
                        ],
                    },
                ],
            },
            _field("ENABLE", 0, 1, ["0", "1"]),
        ],
    }


def _literal(text: str) -> dict[str, str]:
    return {"_type": "Instruction.Symbols.Literal", "value": text}


def _ref(rule: str) -> dict[str, str]:
    return {"_type": "Instruction.Symbols.RuleReference", "rule_id": rule}


def _instructions() -> dict[str, object]:
    def bits(start: int, width: int, value: str, name: str | None = None) -> dict[str, object]:
        item: dict[str, object] = {
            "_type": "Instruction.Encodeset.Field" if name else "Instruction.Encodeset.Bits",
            "range": {"start": start, "width": width},
            "value": {"_type": "Values.Value", "value": f"'{value}'"},
        }
        if name:
            item["name"] = name
        return item

    encoding = {
        "_type": "Instruction.Instruction",
        "name": "FROB_32_inv",
        "operation_id": "FROB_inv",
        "condition": TRUE,
        "assembly": {"symbols": [_literal("FROB"), _ref("SPACE"), _ref("dest"), _ref("COMMA"), _ref("opt")]},
        "_meta": {"encoded_in": {"<Wd>": [{"_type": "AST.Identifier", "value": "Rd"}]}},
        "encoding": {
            "values": [bits(28, 4, "1010"), bits(4, 24, "x" * 24, "imm"), bits(0, 4, "xxxx", "Rd")],
        },
        "children": [
            {
                "_type": "Instruction.InstructionAlias",
                "name": "NIL",
                "condition": TRUE,
                "assembly": {"symbols": [_literal("NIL"), _ref("SPACE"), _ref("dest")]},
                "preferred": {
                    "condition": {
                        "_type": "AST.BinaryOp",
                        "left": {"_type": "AST.Identifier", "value": "imm"},
                        "op": "==",
                        "right": {"_type": "Values.Value", "value": "'0'"},
                    }
                },
            }
        ],
    }
    return {
        "instructions": [
            {
                "_type": "Instruction.InstructionSet",
                "name": "A64",
                "children": [{"_type": "Instruction.InstructionGroup", "name": "dpimm", "children": [encoding]}],
            }
        ],
        "assembly_rules": {
            "SPACE": {"_type": "Instruction.Rules.Token", "default": "  ", "pattern": "\\s+"},
            "COMMA": {"_type": "Instruction.Rules.Token", "default": ", ", "pattern": "\\s*,\\s*"},
            "dest": {"_type": "Instruction.Rules.Rule", "display": "<Wd>", "symbols": None},
            "opt": {
                "_type": "Instruction.Rules.Choice",
                "display": None,
                "choices": [None, {"symbols": [_literal("#"), _ref("imm")]}],
            },
            "imm": {"_type": "Instruction.Rules.Rule", "display": "<imm>", "symbols": None},
        },
        "operations": {"FROB_inv": {"_type": "Instruction.Operation", "operation": "// Not specified"}},
    }


def make_archive(extra_register: bool = True) -> bytes:
    registers = [_register("ZED_EL2", "AArch64"), _register("ZED", "AArch32")]
    if extra_register:
        registers.append(_register("ZED", "ext"))
    features = {
        "_meta": META,
        "parameters": [
            {
                "_type": "Parameters.Boolean",
                "name": "FEAT_ZED",
                "constraints": [
                    {
                        "_type": "AST.BinaryOp",
                        "left": {"_type": "AST.Identifier", "value": "FEAT_ZED"},
                        "op": "==>",
                        "right": {"_type": "AST.Identifier", "value": "v9Ap9"},
                    }
                ],
            }
        ],
    }
    members = {
        "Features.json": features,
        "Registers.json": registers,
        "Instructions.json": _instructions(),
        "docs/notice.html": None,
    }
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as archive:
        for name, body in members.items():
            data = json.dumps(body).encode() if body is not None else b"<html>invented notice</html>"
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return raw.getvalue()


@pytest.fixture
def home(tmp_path: Path) -> Path:
    data = make_archive()
    mrs = tmp_path / "mrs"
    mrs.mkdir()
    store.archive_path(mrs, "inv").write_bytes(data)
    import hashlib

    store.write_record(mrs, {"bundles": {"inv": {"sha256": hashlib.sha256(data).hexdigest(), "version": "v"}}})
    assert store.Store(mrs).rebuild_index() > 0
    return mrs


def test_the_source_list_has_thirteen_pinned_abi_pdfs_from_github_and_eight_local_only_manuals() -> None:
    listed = load_sources(paths.sources_file())
    open_ones = [s for s in listed.sources if not s.manual]
    manuals = [s for s in listed.sources if s.manual]
    assert len(open_ones) == 13 and len(manuals) == 8
    for source in open_ones:
        assert urlsplit(source.urls[0]).hostname == "github.com" and source.sha256 and not source.restricted
        assert "CC-BY-SA-4.0" in source.licence
    assert {s.doc_id for s in manuals} == {"arm-arm", "gic", "smmu", "psci", "smccc", "sbsa", "acpi-arm", "ffa"}
    assert all(s.restricted and s.urls == () and s.url == "" for s in manuals)
    assert "developer.arm.com" not in listed.hosts


def test_a_manual_may_have_no_address_but_only_when_it_is_manual() -> None:
    row = (
        'doc_id = "x"\nnumber = "N"\ntitle = "T"\nversion = "v"\ndate = "2026-01"\nstatus = "final"\n'
        'format = "pdf"\nlicence = "l"\npublisher = "p"\nurls = []\n'
    )
    assert parse_sources("[[source]]\n" + row + "manual = true\n").sources[0].urls == ()
    with pytest.raises(LibError, match="urls must be a non-empty list"):
        parse_sources("[[source]]\n" + row)


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("arm")
    assert (collection.prefix, collection.server, collection.cli) == (
        "arm_",
        "primarysource.arm.server:mcp",
        "primarysource.arm.cli:main",
    )


def test_the_bundle_list_names_one_archive_from_developer_arm_com_only() -> None:
    listed = bundles.load(paths.bundles_file())
    assert listed.hosts == ("developer.arm.com",) and len(listed.bundles) == 1
    assert urlsplit(listed.bundles[0].url).hostname == "developer.arm.com" and "BSD" in listed.bundles[0].licence


def test_a_condition_is_printed_with_the_precedence_of_its_operators() -> None:
    names = {"a": "A", "b": "B", "c": "C"}

    def ident(key: str) -> dict[str, str]:
        return {"_type": "AST.Identifier", "value": names[key]}

    inner = {"_type": "AST.BinaryOp", "left": ident("a"), "op": "||", "right": ident("b")}
    outer = {"_type": "AST.BinaryOp", "left": inner, "op": "&&", "right": ident("c")}
    assert render.ast(outer) == "(A || B) && C"
    assert render.bit_range([{"start": 60, "width": 4}]) == "[63:60]"
    assert render.bit_range([{"start": 0, "width": 1}]) == "[0]"


def test_a_register_has_its_encoding_and_every_field_with_the_condition_that_defines_it(home: Path) -> None:
    text = library.read("arm:reg/zed_el2", home=home)
    assert "MRS <Xt>, ZED_EL2  op0=0b11 op1=0b100 CRn=0b0001 CRm=0b0001 op2=0b000" in text
    assert (
        "if IsFeatureImplemented(FEAT_ZED):\n  [3:1] ZEDBIT  values: 0b000, 0b111\notherwise:\n  [3:1] RES0" in text
    )
    assert "[0] ENABLE  values: 0b0, 0b1" in text
    assert "cite: " in text and "vINV inv_rel" in text and "invented BSD notice" in text


def test_a_name_shared_by_two_registers_is_the_one_in_the_better_state_and_the_other_takes_its_state(
    home: Path,
) -> None:
    assert "state AArch32" in library.read("reg/ZED", home=home)
    assert "state ext" in library.read("reg/ZED.ext", home=home)


def test_an_instruction_has_its_syntax_bit_layout_and_alias_and_a_mnemonic_lists_its_encodings(home: Path) -> None:
    text = library.read("arm:insn/FROB_32_inv", home=home)
    assert "syntax: FROB <Wd>{#<imm>}" in text.replace(", ", "")
    assert "encoding: 1010 xxxx xxxx xxxx xxxx xxxx xxxx xxxx" in text
    assert "[31:28] 1010 fixed" in text and "[27:4] imm=" in text and "[3:0] Rd=xxxx" in text
    assert "alias NIL: NIL <Wd>  preferred if imm == 0b0" in text
    listing = library.read("insn/frob", home=home)
    assert "A64 FROB_32_inv: FROB" in listing
    assert "NIL" in library.read("insn/NIL", home=home)


def test_a_feature_lists_its_constraints(home: Path) -> None:
    assert "constraint: FEAT_ZED ==> v9Ap9" in library.read("feat/FEAT_ZED", home=home)


def test_search_finds_a_field_and_ranks_the_named_register_first(home: Path) -> None:
    found = library.search("ZEDBIT", home=home)
    assert found.splitlines()[0].startswith("arm:reg/")
    assert library.search("ZED_EL2", kind="reg", home=home).splitlines()[0].startswith("arm:reg/ZED_EL2")
    assert library.search("nothing like this", home=home).startswith("no matches")
    with pytest.raises(LibError, match="kind is one of"):
        library.search("x", kind="bogus", home=home)


def test_an_unknown_name_suggests_names_that_begin_the_same_way(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        library.read("reg/ZED_E", home=home)
    assert "arm:reg/ZED_EL2" in raised.value.hint


def test_a_paragraph_ref_reads_from_that_unit_and_cite_gives_one(home: Path) -> None:
    assert library.read("reg/ZED_EL2¶2", home=home).startswith("accessed by")
    assert "span: sha256:" in library.cite("reg/ZED_EL2¶1", home=home)


def test_without_an_import_the_error_names_the_fetch_command(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        library.read("reg/ZED", home=tmp_path)
    assert "primarysource arm mrs fetch" in raised.value.as_text()


def test_the_fetch_refuses_other_bytes_than_the_pin_and_keeps_the_archive_as_fetched(tmp_path: Path) -> None:
    data = make_archive()
    seen: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        seen.append(url)
        return data

    listed = bundles.BundleList(
        ("example.test",),
        (bundles.Bundle("inv", "N", "T", "1", "2026-12", "https://example.test/a.tar.gz", "BSD"),),
        1.0,
    )
    fetcher = Fetcher(listed.hosts, transport, min_interval=1.0, sleep=lambda _s: None)
    outcomes = fetch.fetch(tmp_path, list(listed.bundles), fetcher)
    assert [o.status for o in outcomes] == ["imported"] and seen == ["https://example.test/a.tar.gz"]
    assert store.archive_path(tmp_path, "inv").read_bytes() == data
    assert (tmp_path / store.INDEX_FILE).is_file()
    # different bytes than the first fetch are held at the pin, and the stored archive is left alone
    other = gzip.compress(b"not a tar")
    changed = Fetcher(listed.hosts, lambda u, n: other, min_interval=1.0, sleep=lambda _s: None)
    assert fetch.fetch(tmp_path, list(listed.bundles), changed, force=True)[0].status == "changed"
    assert store.archive_path(tmp_path, "inv").read_bytes() == data

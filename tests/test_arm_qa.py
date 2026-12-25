"""arm, the questions a hypervisor or OS developer asks: an encoding, an instruction word, `REG.FIELD`, a numbered
register, `DC ZVA`, an ABI identifier, a phrase the standards word differently.

Every case is on invented data: an archive of invented registers and instructions in the shape of Arm's JSON, and a
corpus of invented ABI sections. The names (`ZED_EL2`, `R_AARCH64_ZAPLO12`) are not real, so that a pass cannot come
from the real index being on the machine.
"""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path
from typing import Any

import pytest
from test_arm import META, TRUE, _field, _literal, _register

from primarysource import index
from primarysource.arm import paths, search
from primarysource.arm.mrs import curated, library, lookup, render, store
from primarysource.errors import LibError
from primarysource.pdfcorpus import fts, tools
from primarysource.pdfcorpus.corpus import load_corpus
from primarysource.pdfcorpus.spec import CorpusSpec


def _value(bits: str) -> dict[str, str]:
    return {"_type": "Values.Value", "value": f"'{bits}'"}


def _sysreg(
    name: str, op1: str, crn: str, crm: str, op2: str, fields: list[Any], op0: str = "11", state: str = "AArch64"
) -> dict[str, Any]:
    """A register with one MRS accessor whose five fields are constants."""
    register = _register(name, state)
    register["accessors"] = [
        {
            "_type": "Accessors.SystemAccessor",
            "name": "A64.MRS",
            "condition": TRUE,
            "encoding": [
                {
                    "asmvalue": name,
                    "encodings": {
                        "op0": _value(op0),
                        "op1": _value(op1),
                        "CRn": _value(crn),
                        "CRm": _value(crm),
                        "op2": _value(op2),
                    },
                }
            ],
        }
    ]
    register["bitfields"] = fields
    return register


def _array() -> dict[str, Any]:
    """`ZLR_EL2`, an array of 16: CRm is 0b110 then bit 3 of the index, op2 is its low three bits."""
    register = _sysreg("ZLR_EL2", "100", "1100", "0000", "000", [_field("PRIO", 0, 8, ["00000000"])])
    register["_type"] = "RegisterArray"
    register["length"] = 16
    register["index_variable"] = "n"
    encodings = register["accessors"][0]["encoding"][0]["encodings"]
    encodings["CRm"] = {
        "_type": "Values.Group",
        "meaning": None,
        "value": "'110':m[3]",
        "values": {"_type": "Valuesets.Values", "values": []},
    }
    encodings["op2"] = {
        "_type": "Values.EquationValue",
        "meaning": None,
        "slice": [{"_type": "Range", "start": 0, "width": 3}],
        "value": "m",
    }
    register["accessors"][0]["encoding"][0]["asmvalue"] = "ZLR<m>_EL2"
    return register


def _syscache() -> dict[str, Any]:
    """A system instruction in the data's register list: `ZAP CIVAC` is SYS #3, C7, C14, #1 (op0 = 1)."""
    register = _sysreg("ZAP CIVAC", "011", "0111", "1110", "001", [_field("VA", 0, 64, ["0"])], op0="01")
    register["accessors"][0]["name"] = "A64.ZAP"
    return register


def _esr() -> dict[str, Any]:
    """`ESR_EL2`: an EC field and an ISS with one layout for each of two exception classes, long enough to split."""

    def reserved(count: int) -> list[Any]:
        return [
            {"_type": "Fields.Reserved", "value": "RES0", "rangeset": [{"start": i, "width": 1}]}
            for i in range(count)
        ]

    def condition(code: str) -> dict[str, Any]:
        return {
            "_type": "AST.BinaryOp",
            "left": {"_type": "Types.Field", "value": {"state": "AArch64", "name": "ESR_EL2", "field": "EC"}},
            "op": "==",
            "right": {"_type": "Values.Value", "value": f"'{code}'"},
        }

    layouts = {
        "_type": "Fields.ConditionalBitfields",
        "options": [
            {"condition": condition("010110"), "bitfields": [_field("IMM16", 0, 16, ["0"]), *reserved(18)]},
            {"condition": condition("011000"), "bitfields": [_field("Direction", 0, 1, ["0", "1"]), *reserved(18)]},
        ],
    }
    iss = {
        "_type": "Fields.NestedBitfields",
        "name": "ISS",
        "rangeset": [{"start": 0, "width": 25}],
        "bitfields": [layouts],
    }
    return _sysreg("ESR_EL2", "100", "0101", "0010", "000", [_field("EC", 26, 6, ["000000", "010110"]), iss])


def _insn(name: str, iset: str, literal: str, pattern: str, group: str) -> dict[str, Any]:
    fields = [
        {
            "_type": "Instruction.Encodeset.Bits",
            "range": {"start": 32 - len(pattern), "width": len(pattern)},
            "value": _value(pattern),
        }
    ]
    return {
        "_type": "Instruction.InstructionSet",
        "name": iset,
        "children": [
            {
                "_type": "Instruction.InstructionGroup",
                "name": group,
                "children": [
                    {
                        "_type": "Instruction.Instruction",
                        "name": name,
                        "operation_id": "none",
                        "condition": TRUE,
                        "assembly": {"symbols": [_literal(literal)]},
                        "encoding": {"values": fields},
                        "children": [],
                    }
                ],
            }
        ],
    }


def _archive() -> bytes:
    registers = [
        _sysreg(
            "ZED_EL2",
            "100",
            "0001",
            "0001",
            "000",
            [_field("ENABLE", 0, 1, ["0", "1"]), _field("TRAP", 13, 1, ["0", "1"])],
        ),
        _sysreg("ZED_EL1", "000", "0001", "0001", "000", [_field("ENABLE", 0, 1, ["0", "1"])]),
        _array(),
        _syscache(),
        _esr(),
    ]
    registers[1]["accessors"][0]["encoding"].append(
        {
            "asmvalue": "ZED_EL12",
            "encodings": {
                "op0": _value("11"),
                "op1": _value("101"),
                "CRn": _value("0001"),
                "CRm": _value("0001"),
                "op2": _value("000"),
            },
        }
    )
    bits32 = "11010100000" + "x" * 16 + "00010"
    instructions = {
        "instructions": [
            _insn("FROB_A1", "A32", "FROB", "0001" + "0" * 28, "dp"),
            _insn("FROB_T1", "T32", "FROB", "1011" + "0" * 28, "n"),
            _insn("FROB_HV_exception", "A64", "FROB", bits32, "control"),
            _insn("GLIB_A1", "A32", "GLIB", "0010" + "0" * 28, "dp"),
        ],
        "assembly_rules": {},
        "operations": {},
    }
    features = {"_meta": META, "parameters": [{"_type": "Parameters.Boolean", "name": "FEAT_ZED", "constraints": []}]}
    members = {"Features.json": features, "Registers.json": registers, "Instructions.json": instructions}
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as archive:
        for name, body in members.items():
            data = json.dumps(body).encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return raw.getvalue()


@pytest.fixture
def home(tmp_path: Path) -> Path:
    data = _archive()
    mrs = tmp_path / "mrs"
    mrs.mkdir()
    store.archive_path(mrs, "inv").write_bytes(data)
    store.write_record(mrs, {"bundles": {"inv": {"sha256": hashlib.sha256(data).hexdigest(), "version": "v"}}})
    assert store.Store(mrs).rebuild_index() > 0
    return mrs


def _refs(text: str) -> list[str]:
    return [line.split("  ")[0] for line in text.splitlines() if line.startswith("arm:")]


# --- encodings ---------------------------------------------------------------------------------------------------


def test_an_accessor_line_carries_the_name_an_assembler_accepts_for_the_same_encoding(home: Path) -> None:
    text = library.read("reg/ZED_EL2", home=home)
    assert "op0=0b11 op1=0b100 CRn=0b0001 CRm=0b0001 op2=0b000  (S3_4_C1_C1_0)" in text
    assert "(SYS #3, C7, C14, #1)" in library.read("reg/ZAP CIVAC", home=home)


def test_an_array_accessor_prints_the_index_bits_instead_of_the_data_tree(home: Path) -> None:
    text = library.read("reg/ZLR_EL2", home=home)
    assert "CRm=0b110:m[3] op2=m[2:0]" in text
    assert '"_type"' not in text


def test_a_register_is_found_by_its_encoding_in_each_spelling_people_write(home: Path) -> None:
    for query in (
        "S3_4_C1_C1_0",
        "s3_4_c1_c1_0",
        "op0=3 op1=4 CRn=1 CRm=1 op2=0",
        "op0=0b11, op1=0x4, crn=c1, crm=1, op2=0",
        "sys_reg(3, 4, 1, 1, 0)",
        "3 4 1 1 0",
        "MRS x0, S3_4_C1_C1_0",
    ):
        assert _refs(library.search(query, home=home))[0] == "arm:reg/ZED_EL2", query
    assert _refs(library.search("op1=4 CRn=1", home=home))[:1] == ["arm:reg/ZED_EL2"]  # any subset of the fields


def test_a_system_instruction_is_found_by_sys_operands_and_an_array_element_by_its_index_bits(home: Path) -> None:
    assert _refs(library.search("SYS #3, C7, C14, #1", home=home)) == ["arm:reg/ZAP CIVAC"]
    # element 9 of ZLR: CRm = 0b110 then 1, op2 = 1
    assert _refs(library.search("S3_4_C12_C13_1", home=home)) == ["arm:reg/ZLR_EL2"]
    assert _refs(library.search("S3_4_C12_C12_1", home=home)) == ["arm:reg/ZLR_EL2"]
    assert "no register has an accessor with" in library.search("S3_7_C15_C15_7", home=home)


def test_the_encoding_parser_reads_only_what_states_an_encoding() -> None:
    assert lookup.parse_encoding("what is SCTLR_EL1") is None
    assert lookup.parse_encoding("op0=3 trap bits") is None
    assert lookup.parse_encoding("op2=7 CRm=0b0100") == {"op2": 7, "CRm": 4}
    assert lookup.parse_word("0xd4000002") == 0xD4000002
    assert lookup.parse_word("d4000002") == 0xD4000002
    assert lookup.parse_word("12345678") is None  # eight decimal digits are a number, not an instruction word


# --- names ---------------------------------------------------------------------------------------------------------


def test_a_numbered_element_reads_its_array_and_says_which_element_it_is(home: Path) -> None:
    text = library.read("reg/ZLR3_EL2", home=home)
    assert text.startswith("ZLR3_EL2 is element 3 of the register array ZLR_EL2 (n = 3)")
    assert "array of 16 (n)" in text
    assert _refs(library.search("ZLR3_EL2", home=home))[0] == "arm:reg/ZLR_EL2"


def test_the_el12_name_of_a_register_reads_the_register_that_lists_it(home: Path) -> None:
    text = library.read("reg/ZED_EL12", home=home)
    assert text.startswith("ZED_EL12 is an accessor of ZED_EL1")
    assert "MRS <Xt>, ZED_EL12  op0=0b11 op1=0b101" in text


def test_a_system_instruction_name_reads_with_a_space_an_underscore_or_the_wrong_kind(home: Path) -> None:
    for ref in ("arm:reg/ZAP CIVAC", "reg/zap_civac", "insn/ZAP CIVAC", "ZAP CIVAC"):
        assert library.read(ref, home=home).startswith("ZAP CIVAC (Register")
    assert "arm:reg/ZAP CIVAC" in library.cite("reg/ZAP CIVAC", home=home)


def test_a_wrong_name_suggests_across_kinds(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        library.read("insn/ZED_E", home=home)
    assert "arm:reg/ZED_EL2" in raised.value.hint


# --- fields --------------------------------------------------------------------------------------------------------


def test_reg_dot_field_reads_the_header_the_accessors_and_the_field_only(home: Path) -> None:
    text = library.read("reg/zed_el2.trap", home=home)
    assert "[13] TRAP  values: 0b0, 0b1" in text and "ENABLE" not in text
    assert "S3_4_C1_C1_0" in text and "ZED_EL2.TRAP" in text
    with pytest.raises(LibError, match="has no field NOPE") as raised:
        library.read("reg/ZED_EL2.NOPE", home=home)
    assert "ENABLE" in raised.value.hint


def test_a_search_for_reg_dot_field_answers_with_the_field_line(home: Path) -> None:
    first = library.search("ZED_EL2.TRAP", home=home).splitlines()[0]
    assert first.startswith("arm:reg/ZED_EL2.TRAP  [13] TRAP")


def test_the_exception_classes_are_named_beside_the_ec_field_and_the_iss_layouts_are_reachable(home: Path) -> None:
    text = library.read("reg/ESR_EL2.EC", home=home, max_tokens=4000)
    assert "0x16 (0b010110)  HVC in AArch64" in text and "0x24 (0b100100)  data abort from a lower" in text
    line = library.search("ESR_EL2 EC 0x16", home=home).splitlines()
    assert line[0].startswith("arm:reg/ESR_EL2.EC  EC 0x16 (0b010110) is HVC in AArch64")
    assert any(x.startswith("arm:reg/ESR_EL2¶") and "0b010110" in x for x in line)
    layouts = library.read("reg/ESR_EL2.ISS", home=home, max_tokens=4000)
    assert "IMM16" in layouts and "Direction" in layouts


def test_every_named_exception_class_is_a_six_bit_number() -> None:
    assert all(0 <= code < 64 for code in curated.ESR_EC) and curated.ESR_EC[0x16] == "HVC in AArch64"
    assert curated.ec_unit("HCR_EL2") is None and curated.ec_unit("ESR_EL1")


# --- instructions --------------------------------------------------------------------------------------------------


def test_a_mnemonic_lists_its_a64_encoding_before_the_a32_and_t32_ones(home: Path) -> None:
    lines = library.read("insn/FROB", home=home).splitlines()
    entries = [x.split(" ")[0] for x in lines if x[:3] in ("A64", "A32", "T32")]
    assert entries == ["A64", "A32", "T32"]


def test_a_search_ranks_the_a64_encoding_above_the_a32_and_t32_ones(home: Path) -> None:
    found = _refs(library.search("FROB", home=home))
    assert found[0] == "arm:insn/FROB" and found.index("arm:insn/FROB_HV_exception") < found.index("arm:insn/FROB_A1")
    assert found.index("arm:insn/FROB_HV_exception") < found.index("arm:insn/FROB_T1")
    hit = index.Hit("insn", "FROB_A1", "t", "FROB_A1", "", 1.0)
    assert library.adjust(hit, "FROB thumb") > library.adjust(hit, "FROB")  # asking for the 32-bit sets lifts them


def test_an_instruction_word_names_the_encodings_that_allow_it_most_specific_first(home: Path) -> None:
    word = int("11010100000" + "0" * 16 + "00010", 2)
    found = library.search(f"0x{word:08x}", home=home)
    assert found.splitlines()[0].startswith("arm:insn/FROB_HV_exception  FROB  (16 fixed bits of 32)")
    assert "no A64 encoding allows" in library.search("0x00000000", home=home)


def test_decoding_a_word_ignores_an_encoding_that_fixes_a_different_bit() -> None:
    body = "FROB_X (A64 instruction encoding)\n\nsyntax: FROB\n\nencoding: 1111 0000 0000 0000 0000 0000 0000 0000"
    assert lookup.decode_word([("FROB_X", body)], 0xF0000000)[0][:2] == (32, "FROB_X")
    assert lookup.decode_word([("FROB_X", body)], 0xF0000001) == []


# --- phrases -------------------------------------------------------------------------------------------------------


def test_a_plain_phrase_finds_the_register_it_means_and_drops_the_unrelated_text_hits(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(curated, "CONCEPTS", ((("zed trap switch", "the zed knob"), ("ZED_EL2", "FEAT_ZED")),))
    found = library.search("where is the zed knob", home=home)
    assert _refs(found)[:2] == ["arm:reg/ZED_EL2", "arm:feat/FEAT_ZED"]
    assert "relaxed" not in found


def test_every_phrase_of_the_table_is_written_once_and_names_something() -> None:
    seen: set[str] = set()
    for phrases, names in curated.CONCEPTS:
        assert names and not seen.intersection(phrases)
        seen.update(phrases)
    assert curated.concept_names("Which register is the thread pointer?")[0] == "TPIDR_EL0"
    assert (
        curated.concept_names("the virtual-timer?")[0] == "CNTV_CTL_EL0"
        and curated.concept_names("virtualtimer") == []
    )


def test_the_registers_a_query_names_exactly_are_shown_and_a_sentence_names_none(home: Path) -> None:
    assert library.related("ZED_EL2 trap bits", home=home)[0].startswith("arm:reg/ZED_EL2")
    assert library.related("FEAT_ZED", home=home)[0].startswith("arm:feat/FEAT_ZED")
    assert library.related("S3_4_C1_C1_0", home=home)[0].startswith("arm:reg/ZED_EL2")
    assert library.related("add a frob to the glib", home=home) == []
    assert library.related("FROB the glib", home=home)[0].startswith("arm:insn/FROB")


def test_a_render_of_an_equation_value_is_a_pattern() -> None:
    assert render.ast({"_type": "Values.Group", "value": "'110':m[3]"}) == "0b110:m[3]"
    assert (
        render.ast({"_type": "Values.EquationValue", "value": "m", "slice": [{"start": 0, "width": 3}]}) == "m[2:0]"
    )
    assert render.generic_name({"op0": _value("11"), "op1": _value("100"), "CRn": _value("0001")}) == ""


# --- the ABI search --------------------------------------------------------------------------------------------


def _write_corpus(root: Path) -> None:
    docs = {
        "aaelf64": [
            (
                "5.7.2",
                "Mentions",
                "The relocation R_AARCH64_ZAPLO12 is used by some code. It is described elsewhere.",
            ),
            (
                "5.7.6",
                "Static relocations",
                "\n".join(
                    ["Table of relocations."]
                    + [
                        f"filler line {n} about nothing in particular, only padding the section out"
                        for n in range(300)
                    ]
                    + [f"row {n} R_AARCH64_ZAPLO12 fixes up an instruction field" for n in range(1, 5)]
                ),
            ),
            (
                "5.7.9",
                "Optimisation",
                "A linker may rewrite R_AARCH64_ZAPLO12 when the symbol is near. Nothing else.",
            ),
        ],
        "aapcs64": [
            ("6.4.5", "The stack", "The inactive region of the stack must not be accessed by any thread."),
            ("6.8", "Parameter passing", "A composite type larger than sixteen bytes is copied to memory."),
        ],
        "aapcs32": [
            ("6.4", "Result return", "A composite type larger than sixteen bytes is copied to memory."),
        ],
    }
    entries = []
    for doc_id, sections in docs.items():
        lines: list[str] = []
        located = []
        for number, heading, body in sections:
            first = len(lines) + 1
            lines.extend([f"{number} {heading}", *body.split("\n"), ""])
            located.append({"id": number, "heading": heading, "start_line": first, "end_line": len(lines)})
        (root / f"{doc_id}.txt").write_text("\n".join(lines), encoding="utf-8")
        entries.append(
            {
                "doc_id": doc_id,
                "number": doc_id.upper(),
                "title": f"Invented {doc_id}",
                "date": "2000-01",
                "status": "final",
                "url": f"https://example.invalid/{doc_id}.pdf",
                "sha256": "0" * 64,
                "text_file": f"{doc_id}.txt",
                "sections": located,
            }
        )
    (root / "index.json").write_text(json.dumps({"schema": 1, "documents": entries}), encoding="utf-8")


@pytest.fixture
def abi(tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    root = tmp_path / "corpus"
    root.mkdir()
    _write_corpus(root)
    spec = CorpusSpec(
        name="arm",
        server_name="arm",
        env_var="PRIMARYSOURCE_ARM_CORPUS",
        fetch_command="primarysource arm fetch",
        index_command="primarysource arm index",
        default_dir=lambda: root,
        instructions="invented",
        cite_example="x",
    )
    corpus = load_corpus(spec, root)
    fts.build(corpus)
    monkeypatch.setattr(paths, "mrs_dir", lambda: home)
    return corpus


def _sections(text: str) -> list[str]:
    return [line.split("  ")[0] for line in text.splitlines() if "§" in line.split("  ")[0] and line[0].isalpha()]


def test_the_section_that_defines_an_identifier_outranks_short_sections_that_only_mention_it(abi: Any) -> None:
    plain = _sections(tools.search(abi, "R_AARCH64_ZAPLO12"))
    assert plain[0] != "aaelf64§5.7.6", "the shared ranking already leads with the table: this test proves nothing"
    assert _sections(search.search(abi, "R_AARCH64_ZAPLO12"))[0] == "aaelf64§5.7.6"


def test_a_32_bit_document_ranks_below_the_64_bit_one_unless_the_query_names_it(abi: Any) -> None:
    both = _sections(search.search(abi, "composite type larger than sixteen bytes"))
    assert both.index("aapcs64§6.8") < both.index("aapcs32§6.4")
    wanted = _sections(search.search(abi, "composite type larger than sixteen bytes r0"))
    assert "aapcs32§6.4" in wanted


def test_a_phrase_the_standard_words_differently_still_finds_the_section(abi: Any) -> None:
    assert tools.search(abi, "red zone").startswith("No passages match")
    assert _sections(search.search(abi, "red zone"))[0] == "aapcs64§6.4.5"
    assert _sections(search.search(abi, "struct larger than sixteen bytes"))[0] == "aapcs64§6.8"


def test_the_first_page_names_the_register_the_query_names_and_a_later_page_does_not(abi: Any) -> None:
    first = search.search(abi, "ZED_EL2 composite type", limit=1)
    assert "Also in the register, instruction and feature data" in first and "  arm:reg/ZED_EL2" in first
    assert "Also in the register" not in search.search(abi, "ZED_EL2 composite type", limit=1, start=1)
    assert "Also in the register" not in search.search(abi, "ZED_EL2 composite type", doc="aapcs64")
    only = search.search(abi, "S3_4_C1_C1_0")
    assert only.startswith("No passages match 'S3_4_C1_C1_0' in the documents.") and "arm:reg/ZED_EL2" in only


def test_a_search_with_no_data_import_is_the_plain_search(
    abi: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(paths, "mrs_dir", lambda: tmp_path / "nowhere")
    text = search.search(abi, "composite type")
    assert "Also in the register" not in text and "aapcs64§6.8" in text


def test_the_search_tool_the_server_offers_is_this_one() -> None:
    from primarysource.arm import server

    assert "register, instruction or feature the query names" in (server.search.__doc__ or "")
    assert server.SERVER.search is server.search and index.query_terms("a b")


def test_a_register_the_query_names_is_shown_before_the_registers_a_phrase_of_it_means(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(curated, "CONCEPTS", ((("zed stage", "zed phase"), ("FEAT_ZED", "ZED_EL2", "FEAT_ZED")),))
    # three lines are shown: the named register leads, the phrase's names follow, none twice
    lines = library.related("zed stage ZED_EL2 trap", home=home)
    assert lines[0].startswith("arm:reg/ZED_EL2") and sum(x.startswith("arm:reg/ZED_EL2") for x in lines) == 1
    assert any(x.startswith("arm:feat/FEAT_ZED") for x in lines)

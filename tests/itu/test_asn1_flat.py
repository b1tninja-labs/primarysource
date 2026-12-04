"""ASN.1 modules whose line breaks were lost (ia.asn1_from_clause_text).

A clause body is tidied into running prose, so an embedded module arrives on one line. The text here is
invented and shaped like that failure.
"""

from __future__ import annotations

import pytest

from primarysource.itu import asn1mod

LINES = """Gadgets {1 2 3} DEFINITIONS AUTOMATIC TAGS ::= BEGIN
IMPORTS Thing FROM Other-Module {4 5};
Count ::= INTEGER (0..9) -- how many -- 
Label ::= UTF8String ("a ::= b")
limit INTEGER ::= 5
id-gadget OBJECT IDENTIFIER ::= { 1 2 3 4 }
Pair {T} ::= SEQUENCE { first T, second T }
Bag ::= SET SIZE (1..4) OF Label
Rows ::= SEQUENCE OF Other-Module.Thing
Kit ::= SEQUENCE { count Count, nest SEQUENCE { a [0] INTEGER, b CHOICE { c NULL, d BOOLEAN } } }
Widgets GADGET-CLASS ::= { { &id 1 } | { &id 2 } }
GADGET-CLASS ::= CLASS { &id INTEGER UNIQUE }
tag BIT STRING ::= '0101'B
END
"""
NAMES = [
    "Count",
    "Label",
    "limit",
    "id-gadget",
    "Pair",
    "Bag",
    "Rows",
    "Kit",
    "Widgets",
    "GADGET-CLASS",
    "tag",
]


def _flatten(source: str) -> str:
    return " ".join(source.split())


def test_normal_text_is_unchanged() -> None:
    module = asn1mod.parse_modules(LINES)[0]
    assert [a.name for a in module.assignments] == NAMES


def test_flattened_module_yields_every_assignment() -> None:
    module = asn1mod.parse_modules(_flatten(LINES))[0]
    assert [a.name for a in module.assignments] == NAMES
    assert [a.kind for a in module.assignments] == [
        "type",
        "type",
        "value",
        "value",
        "type",
        "type",
        "type",
        "type",
        "set",
        "class",
        "value",
    ]
    assert module.assignment("Pair").parameterised  # type: ignore[union-attr]
    assert module.assignment("Kit").text.endswith("} } }")  # type: ignore[union-attr]
    assert module.imports[0].module == "Other-Module"


def test_string_literal_with_assignment_token_is_not_a_boundary() -> None:
    module = asn1mod.parse_modules(_flatten(LINES))[0]
    assert module.assignment("Label").text == 'Label ::= UTF8String ("a ::= b")'  # type: ignore[union-attr]


def test_flattened_closed_comment_is_dropped() -> None:
    module = asn1mod.parse_modules(_flatten(LINES))[0]
    assert module.assignment("Count").text == "Count ::= INTEGER (0..9)"  # type: ignore[union-attr]


def test_header_words_and_link_definitions() -> None:
    for header in (
        "M {1 2} DEFINITIONS XER INSTRUCTIONS AUTOMATIC TAGS ::= BEGIN",
        "M {1 2} DEFINITIONS PER INSTRUCTIONS ::= BEGIN",
        "M {1 2} LINK-DEFINITIONS ::= BEGIN",
    ):
        module = asn1mod.parse_modules(f"{header} A ::= INTEGER b A ::= 1 END")[0]
        assert [a.name for a in module.assignments] == ["A", "b"]


def test_unknown_header_word_is_still_refused() -> None:
    with pytest.raises(asn1mod.ModuleError):
        asn1mod.parse_modules("M DEFINITIONS WIBBLE ::= BEGIN A ::= INTEGER END")

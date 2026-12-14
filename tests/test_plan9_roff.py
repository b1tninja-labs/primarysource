"""The roff reader and the `plan9` build, over invented pages. No Plan 9 text anywhere."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, opener_for

from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library
from primarysource.plan9 import catalogue
from primarysource.plan9.roff import read_roff

PAGE = rb""".TH WIDGET 1
.SH NAME
widget, gadget \- frob the widgets
.SH SYNOPSIS
.B widget
[
.B -v
]
.I file
.br
.B gadget
.SH DESCRIPTION
.PP
.I Widget
frobs each
.IR file ,
then prints \fBdone\fP with a \(em dash and a \(bu bullet.
.TP
.B -v
Verbose.
Prints the \e escape.
.IP "\(bu" 3
A list item.
.SS Details
.EX
% widget a b
.EE
.PP
.RI ( name )
.so other/page
.if n .ds x y
.de XX
hidden text
..
.SH SEE ALSO
.IR gadget (1)
"""

PAPER = rb""".TL
A Paper About Nothing
.AU
Ann Author
.AB
Words in the abstract.
.AE
.NH
First Heading
.PP
Body text with \f(CWmono\fP.
.NH 2
Sub Heading
.LP
More text.
.P1
code line one
code line two
.P2
.TS
c l.
a	b
_
c	d
.TE
.PS
box "x"
.PE
.SH
Last
.PP
End.
"""


def test_a_manual_page_becomes_sections_labelled_paragraphs_and_examples() -> None:
    doc = read_roff(PAGE, "widget.1", kind="man")
    assert doc.title == "WIDGET(1)" and doc.meta["th_name"] == "WIDGET"
    assert [(s.id, s.title) for s in doc.sections] == [
        ("1", "NAME"),
        ("2", "SYNOPSIS"),
        ("3", "DESCRIPTION"),
        ("3.1", "Details"),
        ("4", "SEE ALSO"),
    ]
    assert doc.sections[0].units == ("widget, gadget - frob the widgets",)
    assert doc.sections[1].units == ("widget [ -v ] file\ngadget",)
    body = doc.sections[2].units
    assert body[0] == "Widget frobs each file, then prints done with a \u2014 dash and a \u2022 bullet."
    assert body[1] == "-v\nVerbose. Prints the \\ escape."
    assert body[2] == "\u2022\nA list item."
    assert doc.sections[3].units == ("% widget a b", "(name)", "[include] other/page")
    assert doc.sections[4].units == ("gadget(1)",)
    assert "hidden text" not in " ".join(u for s in doc.sections for u in s.units)
    assert any("conditional .if" in w for w in doc.warnings)
    assert doc.sections[2].anchor == "description"


def test_a_paper_has_numbered_headings_a_preamble_code_tables_and_a_figure_note() -> None:
    doc = read_roff(PAPER, "doc/nothing", kind="ms")
    assert doc.title == "A Paper About Nothing"
    ids = [(s.id, s.title) for s in doc.sections]
    assert ids == [("0", "A Paper About Nothing"), ("1", "First Heading"), ("1.1", "Sub Heading"), ("2", "Last")]
    assert doc.sections[0].units == ("A Paper About Nothing", "Ann Author", "Words in the abstract.")
    assert doc.sections[1].units == ("Body text with mono.",)
    assert doc.sections[2].units == (
        "More text.",
        "code line one\ncode line two",
        "a | b\nc | d",
        "[figure: pic source omitted]",
    )
    assert doc.sections[3].units == ("End.",)
    assert any("pic figure" in w for w in doc.warnings)


def test_unknown_requests_and_bad_bytes_are_reported_not_fatal() -> None:
    doc = read_roff(b".TH X 1\n.SH NAME\n.ZZ what\nx \\- y caf\xe9\n", "x.1", kind="man")
    assert doc.sections[0].units == ("x - y caf\u00e9",)
    assert "request .ZZ: 1 line(s) dropped" in doc.warnings and "not UTF-8: read as Latin-1" in doc.warnings


def test_a_multi_line_group_and_an_unterminated_definition_do_not_swallow_the_page() -> None:
    text = b".TH X 1\n.SH A\n.if t \\{\nhidden\n.\\}\nshown\n.SH B\nmore\n"
    doc = read_roff(text, "x.1", kind="man")
    assert [s.title for s in doc.sections] == ["A", "B"]
    assert doc.sections[0].units == ("shown",) and doc.sections[1].units == ("more",)


def test_a_figure_that_is_a_file_has_no_body_to_wait_for() -> None:
    doc = read_roff(b".NH\nOne\n.PS < fig.pic\n.PP\nafter\n.NH\nTwo\n.PP\nlater\n", "doc/x", kind="ms")
    assert [s.title for s in doc.sections] == ["One", "Two"]
    assert doc.sections[0].units == ("[figure: pic source omitted]", "after")


FILES = {
    "sys/man/1/0intro": b".TH INTRO 1\n.SH NAME\nintro \\- introduction to the thing\n.SH DESCRIPTION\nWords.\n",
    "sys/man/2/0intro": b".TH INTRO 2\n.SH NAME\nintro \\- library introduction\n.SH DESCRIPTION\nLibrary words.\n",
    "sys/man/5/attach": b".TH ATTACH 5\n.SH NAME\nattach, auth \\- open a thing\n.SH DESCRIPTION\nAttach words.\n",
    "sys/man/5/INDEX": b"not a page\n",
    "sys/man/3/dev": b".TH DEV 3\n.SH NAME\ndev \\- devices\n.SH DESCRIPTION\nDev words.\n",
    "sys/doc/net/net.ms": PAPER,
    "sys/doc/8\u00bd/8\u00bd.ms": PAPER,
    "sys/man/index.html": b"<html>",
    "README": b"x",
}


def _spec(tmp_path: Path):  # type: ignore[no-untyped-def]
    tree = catalogue.SPEC.trees[0]
    source = replace(tree.pins[0].sources[0], url="https://forge.invalid/p9.tar.gz")
    kept = {n: d for n, d in FILES.items() if tree.include(n)}
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(kept), sources=(source,))
    spec = replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),))
    return Library(spec, tmp_path), {source.url: make_tar(FILES, prefix="p9-1/")}


def test_the_build_names_pages_by_name_and_section_and_every_name_on_the_name_line(tmp_path: Path) -> None:
    library, served = _spec(tmp_path)
    [report] = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert report.pinned and report.docs == 5
    assert sorted(library.docs().splitlines()[:5]) == [
        "attach.5  attach(5) - open a thing",
        "dev.3  dev(3) - devices",
        "doc/net  A Paper About Nothing",
        "intro.1  intro(1) - introduction to the thing",
        "intro.2  intro(2) - library introduction",
    ]
    assert "Words." in library.read("intro.1§DESCRIPTION")
    assert "Library words." in library.read("plan9:intro.2§description")
    assert "Attach words." in library.read("auth.5§DESCRIPTION")  # a second name on the NAME line
    assert "Attach words." in library.read("5/attach§DESCRIPTION")  # the path spelling
    assert "First Heading" in library.read("doc/net§1")
    assert "attach.5" in library.search("attach words")
    assert "sys/man/1/0intro" in library.cite("intro.1§NAME")
    with pytest.raises(LibError):
        library.read("INDEX.5")


def test_the_pin_is_a_full_commit_and_a_digest_and_the_licence_is_read_from_the_source() -> None:
    pin = catalogue.PIN
    assert (
        re.fullmatch(r"[0-9a-f]{40}", pin.commit)
        and pin.files_sha256
        and re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256)
    )
    assert all(pin.commit in s.url and s.url.startswith("https://") for s in pin.sources)
    assert catalogue.LICENCE.spdx == "MIT" and "LICENSE" in catalogue.LICENCE.evidence


def test_a_title_over_several_lines_uses_the_defined_strings_and_the_first_one_wins() -> None:
    text = b""".ds N \\\\s-1WIDGET\\\\s0
.ds L "\\*N Language
.TL
Using \\*N*
.br
and the \\*L
.AU
Ann Author
.PP
About \\*(zz\\*N.
.TL
A Later Part
"""
    doc = read_roff(text, "doc/x", kind="ms")
    assert doc.title == "Using WIDGET* and the WIDGET Language"
    assert "About WIDGET." in doc.sections[0].units


def test_a_paper_with_no_title_block_takes_its_html_title() -> None:
    doc = read_roff(b'.HTML "The Invented Volume\n.PP\ntext\n', "doc/x", kind="ms")
    assert doc.title == "The Invented Volume"

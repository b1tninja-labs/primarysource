"""The `man(7)` reader, lifted with its tests from `claude/man-info-corpus-deae11` (`tests/test_man_info.py`,
commit e7aaa26) for the `truststore` collection. Invented pages only."""

from __future__ import annotations

from primarysource.pkgdocs.readers.roff import read_roff, so_target, split_args, unescape

PAGE = r""".\" SPDX-License-Identifier: MIT
.TH WIDGET 3 2026-01-01 "Invented pages 1.0"
.SH NAME
widget, gadget \- frobnicate a widget
.SH SYNOPSIS
.nf
.B #include <widget.h>
.PP
.BI "int widget(int " handle ", char *" name );
.fi
.SH DESCRIPTION
The \fBwidget\fP function frobnicates the \fIhandle\fR.
It never returns \(lqearly\(rq and costs 5\-10 units\e.
.SS Return values
.TP
.B WIDGET_OK
The widget was
.IR frobnicated .
.TQ
.B WIDGET_DONE
Same as above.
.TP
.BR \-\-flag " \fIvalue\fP"
A flag.
.IP \[bu] 2
bullet text
.EX
code (line 1)
    indented line 2
.EE
.TS
tab(;);
l l.
Name;Meaning
alpha;first
beta;second
.TE
.\" a comment that must not appear
.SH SEE ALSO
.BR gadget (3),
.BR other (7)
"""


def test_a_man_page_reads_as_sections_blocks_and_a_title() -> None:
    doc = read_roff(PAGE.encode(), "widget(3)")
    assert doc.title == "widget(3) - frobnicate a widget"
    assert [(s.id, s.title) for s in doc.sections] == [
        ("1", "NAME"),
        ("2", "SYNOPSIS"),
        ("3", "DESCRIPTION"),
        ("3.1", "Return values"),
        ("4", "SEE ALSO"),
    ]
    description = doc.section("3")
    assert description is not None
    assert (
        description.units[0]
        == "The widget function frobnicates the handle. It never returns \u201cearly\u201d and costs 5-10 units\\."
    )
    returns = doc.section("3.1")
    assert returns is not None
    assert returns.units[0] == "WIDGET_OK\n    The widget was frobnicated."
    assert returns.units[1].startswith("WIDGET_DONE\n")  # a .TQ tag shares the next body
    assert returns.units[2] == "--flag value\n    A flag."
    assert returns.units[3] == "\u2022\n    bullet text" or returns.units[3].startswith("\u2022")
    assert "```\ncode (line 1)\n    indented line 2\n```" in returns.units
    assert "```\nName | Meaning\nalpha | first\nbeta | second\n```" in returns.units
    synopsis = doc.section("2")
    assert synopsis is not None and synopsis.units[0].startswith("```\n#include <widget.h>")
    assert "a comment" not in " ".join(u for s in doc.sections for u in s.units)
    assert doc.meta["th_source"] == "Invented pages 1.0"


def test_a_stub_redirects_and_a_page_does_not() -> None:
    assert so_target(b'.\\" note\n.so man2/widget.2\n') == "man2/widget.2"
    assert so_target(PAGE.encode()) is None
    assert so_target(b"\xff\xfe") is None


def test_escapes_arguments_and_unknown_requests_are_handled_not_guessed() -> None:
    assert unescape(r"\fBbold\fP \(em \[u2192] \*(lq\N'65'\s-2x\s0") == "bold \u2014 \u2192 \u201cA" + "x"
    assert split_args('"two words" plain "a ""quoted"" b"') == ["two words", "plain", 'a "quoted" b']
    doc = read_roff(b".TH X 1\n.SH NAME\nx \\- y\n.zzz\nbody \\(zz here\n", "x(1)")
    assert "unknown request .zzz" in doc.warnings
    assert any("unknown special character" in w for w in doc.warnings)


def test_a_conditional_or_a_macro_definition_is_skipped_with_a_warning() -> None:
    doc = read_roff(b".TH X 1\n.SH NAME\nx \\- y\n.de ZZ\nhidden\n..\nshown\n", "x(1)")
    text = " ".join(u for s in doc.sections for u in s.units)
    assert "hidden" not in text and "shown" in text
    assert "skipped a .de definition" in doc.warnings

"""The roff and Texinfo readers, and the `man` and `info` collections over invented archives. No real text."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, opener_for

from primarysource.errors import LibError
from primarysource.info import catalogue as info
from primarysource.man import catalogue as man
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.roff import read_roff, so_target, split_args, unescape
from primarysource.pkgdocs.readers.texinfo import read_texinfo
from primarysource.pkgdocs.runtime import Library, Pin, Spec, TreeSpec, matching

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


def test_the_man_catalogue_names_pages_and_licences() -> None:
    assert man.doc_id("man/man5/elf.5") == "elf(5)"
    assert man.doc_id("man/man2const/FLAG_X.2const") == "FLAG_X(2const)"
    assert man.doc_id("man/man0/x.h.0") is None and man.doc_id("man/man9/x.9") is None
    assert man.licence_of('.\\" SPDX-License-Identifier: GPL-2.0-or-later\n') == "GPL-2.0-or-later"
    assert man.licence_of('.\\" %%%LICENSE_START(PUBLIC_DOMAIN)\n') == "legacy:PUBLIC_DOMAIN"
    assert man.licence_of(".TH x 1\n") == "unstated"


FILES = {
    "man/man3/widget.3": PAGE.encode(),
    "man/man3/gadget.3": b".so man3/widget.3\n",
    "man/man3/gizmo.3": b".so man3/gadget.3\n",
    "man/man1/widget.1": b'.\\" SPDX-License-Identifier: BSD-2-Clause\n.TH WIDGET 1\n.SH NAME\nwidget \\- the tool\n',
    "man/man3/lost.3": b".so man3/missing.3\n",
    "man/man5/bad.name!.5": b".TH X 5\n",
    "README": b"not a page",
}
URL = "https://kernel.invalid/man-pages-9.9.tar.gz"
INCLUDE = matching(r"man/man([1-8][a-z]*)/[^/]+\.\1")


def _man_spec(tar: bytes, *, commit: str | None = None) -> Spec:
    got = fetch.read_tree(__import__("io").BytesIO(tar), Source(URL, strip=1), include=INCLUDE)
    tree = TreeSpec(
        "pages",
        "pages",
        (
            Pin(
                commit or hashlib.sha256(tar).hexdigest(),
                "9.9",
                "2026-01-01",
                got.files_sha256,
                (Source(URL, strip=1),),
                kind="sha256",
            ),
        ),
        INCLUDE,
        man.build,
    )
    return replace(man.SPEC, trees=(tree,))


def test_the_man_build_aliases_stubs_and_bare_names_by_section_order() -> None:
    built = man.build({k: v for k, v in FILES.items() if INCLUDE(k) or k.startswith("man/")}, man.PIN)
    assert sorted(d.id for d in built.docs) == ["widget(1)", "widget(3)"]
    assert built.aliases["gadget(3)"] == "widget(3)"
    assert built.aliases["gizmo(3)"] == "widget(3)", "a stub of a stub"
    assert built.aliases["widget"] == "widget(1)", "section 1 before section 3, as man(1) searches"
    assert built.aliases["gadget"] == "widget(3)"
    assert "lost(3)" not in built.aliases
    skipped = dict(built.skipped)
    assert skipped[".so stub whose target is not a page"] == 1
    assert skipped["page name this collection does not address"] == 1
    licences = {d.id: d.meta["licence"] for d in built.docs}
    assert licences == {"widget(1)": "BSD-2-Clause", "widget(3)": "MIT"}


def test_a_man_import_reads_cites_and_searches_by_page_name_and_heading(tmp_path: Path) -> None:
    tar = make_tar(FILES, prefix="man-pages-9.9/")
    library = Library(_man_spec(tar), tmp_path / "home")
    [report] = library.import_edition(opener=opener_for({URL: tar}), throttle=no_wait())
    assert report.docs == 2 and report.pinned
    read = library.read("man:widget(3)§Return values", max_tokens=400)
    assert "WIDGET_OK" in read and "cite: man:widget(3)@" in read
    assert "licence MIT" in read and "sha256" in read.splitlines()[-1] or "sha256" in read
    assert "WIDGET_OK" in library.read("man:gadget§Return values")
    assert "the tool" in library.read("man:widget(1)§NAME")
    assert "licence BSD-2-Clause" in library.cite("man:widget(1)§NAME")
    hits = library.search("frobnicates handle")
    assert "man:widget(3)@" in hits and "DESCRIPTION" in hits
    with pytest.raises(LibError, match="no document"):
        library.read("man:nothing(3)§NAME")


def test_a_tarball_whose_sha256_is_not_the_pin_installs_nothing(tmp_path: Path) -> None:
    tar = make_tar(FILES, prefix="man-pages-9.9/")
    library = Library(_man_spec(tar, commit="c" * 64), tmp_path / "home")
    with pytest.raises(LibError, match="pinned for"):
        library.import_edition(opener=opener_for({URL: tar}), throttle=no_wait())
    assert not (tmp_path / "home" / "man" / "pages").exists() or not any(
        (tmp_path / "home" / "man" / "pages").iterdir()
    )


def test_the_man_ref_grammar_takes_a_section_and_a_commit() -> None:
    grammar = man.SPEC.grammar
    ref = grammar.parse("elf(5)@46f325713f2f§Program header (Phdr)¶2")
    assert (ref.doc, ref.section, ref.para) == ("elf(5)@46f325713f2f", "Program header (Phdr)", 2)
    assert grammar.parse("ld.so(8)§DESCRIPTION").doc == "ld.so(8)"
    assert grammar.parse("epoll_event(3type)").doc == "epoll_event(3type)"


TEXI = {
    "doc/main.texi": b"""\\input texinfo
@setfilename main.info
@settitle The Invented Manual
@set EDITION 3
@include version.texi
@macro cmd{name}
@code{\\name\\} (a tool)
@end macro
@copying
Copying text that is not a section.
@end copying
@titlepage
@title Not a section
@end titlepage
@node Top
@top The Invented Manual

Welcome to edition @value{EDITION}, version @value{VERSION}.
@menu
* Tools::  The tools.
@end menu

@node Tools
@chapter Tools
@cindex tools

Use @cmd{widget} and @samp{gadget}; see @ref{Options}. Escapes: @@ @{ @} @dots{} @var{x}.

@ifset EDITION
Edition is set.
@end ifset
@ifclear EDITION
Never shown.
@end ifclear
@iftex
Only for TeX.
@end iftex
@ifnottex
Not for TeX.
@end ifnottex

@node Options
@section Options

@table @option
@item -a
@itemx --all
Show everything,
across two lines.

@item -b
Show less.
@end table

@itemize @bullet
@item
first bullet
@item
second bullet
@end itemize

@example
widget --all    @c a comment
  indented @{braced@}
@end example

@multitable @columnfractions .5 .5
@headitem Name @tab Meaning
@item one @tab first
@item two @tab second
@end multitable

@deffn {Special Form} lambda args @dots{}
Makes a function.
@deffnx Command widget [-a]
Runs it.
@end deffn

@lowersections
@include extra.texi
@raisesections

@include gone.texi

@appendix Notes

@verbatim
raw @code{kept} text
@end verbatim
@bye
""",
    "doc/extra.texi": b"""@node Extra
@chapter Extra
Extra words.
""",
    "doc/version.texi": b"@set VERSION 1.2\n",
}


def test_texinfo_reads_nodes_includes_conditionals_macros_and_blocks() -> None:
    doc = read_texinfo(TEXI, "doc/main.texi", "main")
    assert doc.title == "The Invented Manual"
    titles = [(s.id, s.title, s.anchor) for s in doc.sections]
    assert titles == [
        ("0", "The Invented Manual", "Top"),
        ("1", "Tools", "Tools"),
        ("1.1", "Options", "Options"),
        ("1.2", "Extra", "Extra"),
        ("2", "Notes", "Notes"),
    ]
    top, tools, options, extra, notes = (doc.sections[i] for i in range(5))
    assert top.units == ("Welcome to edition 3, version 1.2.",), "the menu and the copying block are gone"
    body = tools.units[0]
    assert body.startswith("Use widget (a tool) and gadget; see Options.")
    assert "Escapes: @ { } ... x." in body
    assert tools.units[1:] == ("Edition is set. Not for TeX.",)
    assert options.units[0] == "-a\n--all\n    Show everything, across two lines."
    assert options.units[1] == "-b\n    Show less."
    assert options.units[2] == "\u2022 first bullet" and options.units[3] == "\u2022 second bullet"
    assert options.units[4] == "```\nwidget --all\n  indented {braced}\n```"
    assert options.units[5] == "```\nName | Meaning\none | first\ntwo | second\n```"
    assert options.units[
        6
    ] == "Special Form: lambda args ...\nCommand: widget [-a]\n    Makes a function. Runs it." or options.units[
        6
    ].startswith("Special Form: lambda args ...")
    assert extra.units == ("Extra words.",)
    assert notes.units == ("```\nraw @code{kept} text\n```",)
    assert "@include not found: gone.texi" in doc.warnings


def test_texinfo_never_opens_a_path_and_survives_a_cycle() -> None:
    loop = {"a.texi": b"@node Top\n@top T\n@include b.texi\n", "b.texi": b"@include a.texi\ntext\n"}
    doc = read_texinfo(loop, "a.texi", "loop")
    assert "@include nests too deeply" in doc.warnings
    escape = {"a.texi": b"@node Top\n@top T\n@include ../../etc/passwd\n"}
    assert "@include not found: ../../etc/passwd" in read_texinfo(escape, "a.texi", "x").warnings


def test_the_info_catalogue_pins_every_release_by_tarball_digest() -> None:
    for tree in info.SPEC.trees:
        [pin] = tree.pins
        assert pin.kind == "sha256" and len(pin.commit) == 64 and pin.files_sha256 and len(pin.files_sha256) == 64
        assert pin.sources[0].url.startswith("https://ftp.gnu.org/gnu/")
    assert {m.id for c in info._TREES for m in c.manuals} >= {"binutils", "ld", "as", "gdb", "libc", "gcc", "make"}


def test_the_info_build_supplies_the_files_a_release_leaves_to_the_makefile() -> None:
    chapters = b"chapters = $(addsuffix .texi, \\\n  alpha beta)\nappendices = gamma.texi\nlicenses = fdl.texi\n"
    files = {
        "manual/Makefile": chapters,
        "manual/libc.texinfo": b"@node Top\n@top Lib\n@include version.texi\n@include chapters.texi\n",
        "manual/alpha.texi": b"@node Alpha\n@chapter Alpha\nA text.\n",
        "manual/beta.texi": b"@node Beta\n@chapter Beta\nB text.\n",
        "manual/gamma.texi": b"@node Gamma\n@appendix Gamma\nG text.\n",
    }
    extras = info._glibc_extras(files, "9.9")
    assert extras["manual/chapters.texi"] == b"@include alpha.texi\n@include beta.texi\n@include gamma.texi\n"
    assert extras["manual/version.texi"] == b"@set VERSION 9.9\n"
    config = next(c for c in info._TREES if c.name == "glibc")
    built = info._build(config)(files, info._tree(config).pins[0])
    [doc] = built.docs
    assert [s.title for s in doc.sections] == ["Lib", "Alpha", "Beta", "Gamma"]
    assert "generated" in doc.meta


def _man_units(source: str) -> dict[str, tuple[str, ...]]:
    doc = read_roff(source.encode(), "x(1)")
    return {s.title: s.units for s in doc.sections}


def test_a_heading_ends_an_unclosed_no_fill_or_example_block() -> None:
    units = _man_units(
        ".TH X 1\n.SH SYNOPSIS\n.nf\nint frob(void);\n.SH DESCRIPTION\nFirst words\nsame paragraph.\n"
        ".EX\ncode\n.SS Later\nMore words\non two lines.\n.EX\nlast code\n"
    )
    assert units["SYNOPSIS"] == ("```\nint frob(void);\n```",)
    assert units["DESCRIPTION"] == ("First words same paragraph.", "```\ncode\n```")
    assert units["Later"] == ("More words on two lines.", "```\nlast code\n```"), "kept at the end of the page too"


def test_a_second_no_fill_request_does_not_discard_the_open_block() -> None:
    units = _man_units(".TH X 1\n.SH A\n.nf\nfirst\n.EX\nsecond\n.EE\n.fi\n")
    assert units["A"] == ("```\nfirst\nsecond\n```",)


def test_requests_inside_table_cells_are_rendered_not_printed() -> None:
    units = _man_units(
        ".TH X 1\n.SH A\n.TS\ntab(;);\nl l.\nT{\n.na\n.nh\n.BR frob (3),\n.br\n.B bold words\nT};second\n"
        ".T&\nl s.\nspanned\n.TE\n"
    )
    assert units["A"] == ("```\nfrob(3), bold words | second\nspanned\n```",)


def test_comments_are_not_text() -> None:
    units = _man_units(
        '.TH X 1\n.SH A\nvisible \\" hidden one\n  \\" hidden two\nstill the same\\# hidden three\n'
        '.BR frob (3), \\" hidden four\nan escaped backslash \\\\"quoted"\n'
        '.TS\ntab(;);\nl l.\ncell;other \\" hidden five\n.TE\n'
    )
    assert units["A"] == (
        'visible still the same frob(3), an escaped backslash \\"quoted"',
        "```\ncell | other\n```",
    )


def test_strings_and_special_characters_are_mapped_or_left_visible() -> None:
    doc = read_roff(
        b'.TH X 1\n.SH A\n.ds d " degrees\n.ie t .ds m \\(fm\n.el .ds m min\n'
        b"40\\*d 2\\*m \\('a \\(:A \\(12 \\[fm] \\z= \\o'ab' \\(zz \\*(zz \\*[long]\n",
        "x(1)",
    )
    assert doc.sections[0].units == ("40 degrees 2min á Ä ½ ′ = ab \\(zz \\*[zz] \\*[long]",)
    assert "unknown special character \\(zz" in doc.warnings
    assert "unknown string \\*[long]" in doc.warnings


def _texi_units(body: str, **more: bytes) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The units of the only chapter of an invented manual, and the warnings."""
    files = {"a.texi": f"@node Top\n@top T\n@node C\n@chapter C\n{body}".encode(), **more}
    doc = read_texinfo(files, "a.texi", "a")
    return tuple(u for s in doc.sections[1:] for u in s.units), doc.warnings


def test_conditionals_inside_a_macro_body_are_evaluated() -> None:
    body = (
        "@macro pick{name}\n@ifset FROB\nfor frob, \\name\\\n@end ifset\n@ifclear FROB\nfor others, \\name\\\n"
        "@end ifclear\n@end macro\n@set FROB\n@pick{one}\n\n@clear FROB\n@pick{two}\n"
    )
    units, warnings = _texi_units(body)
    assert units == ("for frob, one", "for others, two")
    assert warnings == ()


def test_a_multitable_cell_may_continue_with_an_inline_command() -> None:
    body = (
        "@multitable @columnfractions .5 .5\n@item left\n@tab starts here\n@code{FROB} goes on\n"
        "@cindex not text\n@example\nsample\n@end example\n@end multitable\n"
    )
    units, warnings = _texi_units(body)
    assert units == ("```\nleft\n | starts here\nFROB goes on\nsample\n```",)
    assert warnings == ()


def test_a_braced_command_may_wrap_across_lines() -> None:
    body = (
        "Use @code{frob\n--all} here, @pxref{Other Node, , A\nTitle, other, The Other\nManual}.\n\n"
        "Note@footnote{first\n\nsecond} end.\n\n"
        "@macro opts{list}\n@example\n\\list\\\n@end example\n@end macro\n"
        "@opts{\n-a, -b\n-c}\n"
    )
    units, warnings = _texi_units(body)
    assert units == (
        "Use frob --all here, see Other Node in The Other Manual.",
        "Note [footnote: first second] end.",
        "```\n-a, -b\n-c\n```",
    )
    assert warnings == ()


def test_braces_wrap_over_a_blank_line_inside_an_included_example() -> None:
    included = b"int x; /* @r{one\n\n   two} */\n"
    units, warnings = _texi_units("@example\n@include c.texi\n@end example\n", **{"c.texi": included})
    assert units == ("```\nint x; /* one\n\n   two */\n```",)
    assert warnings == ()


def test_a_brace_that_never_closes_does_not_swallow_what_follows() -> None:
    body = "An @code{open brace\nsecond line.\n\nNext paragraph.\n@footnote{open\n@node D\n@chapter D\nD } text.\n"
    files = {"a.texi": f"@node Top\n@top T\n@node C\n@chapter C\n{body}".encode()}
    doc = read_texinfo(files, "a.texi", "a")
    assert [s.title for s in doc.sections] == ["T", "C", "D"]
    assert doc.sections[1].units[1].startswith("Next paragraph.")
    assert "a braced command is not closed" in doc.warnings

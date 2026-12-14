"""What the `POSIX` profile does with superscripts, declaration listings, italics and option shading.

The markup imitates The Open Group's; every name, number and word is invented.
"""

from __future__ import annotations

from primarysource.ieee._html import POSIX, convert
from primarysource.ieee.posix import _plain
from primarysource.readers.html import GENERIC

SHADE_ON = '<img src="../images/opt-start.gif" alt="[Option Start]" border="0">'
SHADE_OFF = '<img src= "../images/opt-end.gif" border="0">'
CODE = "<sup>[<a href=\"javascript:open_code('ZZ')\">ZZ</a>]</sup>"


def _blocks(body: str) -> list[str]:
    return convert(f"<html><body>{body}</body></html>", "functions/frob", POSIX).blocks


def test_a_superscript_keeps_its_position() -> None:
    body = (
        "<p>From 0 to 2<sup><small>31</small></sup>-1, at most <i>x</i><sup><i>n</i>+1</sup> or n<sub>0</sub>.</p>"
        "<table><tr><td>2<sup>12</sup></td><td>frobs</td></tr></table>"
    )
    first, table = _blocks(body)
    assert first == "From 0 to 2^31-1, at most x^{n+1} or n_0."
    assert "| 2^12 | frobs |" in table


def test_a_superscript_keeps_its_position_inside_a_pre() -> None:
    body = "<pre><tt>F(z)=</tt><i>z</i><tt><sup><small>32</small></sup>+</tt><i>z</i><sup>5</sup></pre>"
    assert _blocks(body) == ["```\nF(z)=z^32+z^5\n```"]


def test_a_margin_code_or_a_symbol_is_not_a_superscript() -> None:
    assert _blocks(f"<p>{CODE} A frob. Frobco<sup>&trade;</sup></p>") == ["[ZZ] A frob. Frobco™"]


def test_a_synopsis_keeps_its_lines_and_its_asterisks() -> None:
    body = (
        '<h4>SYNOPSIS</h4><blockquote class="synopsis"><p><code><tt>#include\n'
        '&lt;<a href="../basedefs/frob.h.html">frob.h</a>&gt;<br>\n<br>\n'
        "int frob(const char *</tt><i>path</i><tt>, int</tt> <i>oflag</i><tt>,<br>\n"
        "&nbsp;&nbsp;&nbsp;&nbsp;char **</tt><i>rest</i><tt>);<br></tt></code></p>\n"
        f"<p><code><tt>{CODE} {SHADE_ON} int twiddle(void); {SHADE_OFF}</tt></code></p></blockquote>"
        "<p>After <i>it</i>.</p>"
    )
    blocks = _blocks(body)
    assert blocks[1:] == [
        "```\n#include <frob.h>\n\nint frob(const char *path, int oflag,\n    char **rest);\n```",
        "```\n[ZZ] [Option Start] int twiddle(void); [Option End]\n```",
        "After it.",
    ]
    assert _plain(blocks[1]).endswith("int frob(const char *path, int oflag, char **rest);")


def test_italic_and_bold_add_no_asterisks_to_prose() -> None:
    block = _blocks("<p>Bytes start at *<i>s</i>; (*<b>fn</b>)() is <em>not</em> <strong>called</strong>.</p>")[0]
    assert block == "Bytes start at *s; (*fn)() is not called."
    assert _plain(block) == block
    assert _plain("**F\\_A \\*p**") == "F\\_A *p"


def test_option_shading_is_read_as_text_in_prose_and_in_a_pre() -> None:
    prose, pre = _blocks(f"<p>{SHADE_ON} shaded {SHADE_OFF}</p><pre>{SHADE_ON}\nfrob -x\n{SHADE_OFF}</pre>")
    assert prose == "[Option Start] shaded [Option End]"
    assert pre == "```\n[Option Start]\nfrob -x\n[Option End]\n```"


def test_the_generic_profile_reads_the_same_markup_as_before() -> None:
    body = '<blockquote class="synopsis"><p><i>a</i><br>2<sup>3</sup></p></blockquote><pre>x<sup>2</sup></pre>'
    assert convert(f"<body>{body}</body>", "", GENERIC).blocks == ["> *a* 23", "```\nx2\n```"]

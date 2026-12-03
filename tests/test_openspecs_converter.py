"""What the openspecs conversion keeps of a Learn page: figures, scripts, cross-references, cell structure.

The HTML is invented; only its shape follows the Learn pages."""

from __future__ import annotations

import json
from pathlib import Path

from primarysource.openspecs import sync
from primarysource.readers.html import GENERIC, convert, resolve_href, to_plain

URL = "https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-zzz/11111111-2222-3333-4444-555555555555"


def stored(html: str, tmp_path: Path) -> list[str]:
    path = tmp_path / "page.json"
    sync._write_page(path, sync.Page("MS-ZZZ", "1", "1 Widget", URL, 1), html.encode())
    blocks: list[str] = json.loads(path.read_text(encoding="utf-8"))["blocks"]
    return blocks


def test_a_figure_keeps_its_alt_text_and_caption(tmp_path: Path) -> None:
    html = (
        '<main><figure><img src="a.png" alt="Invented sequence"><figcaption>Figure 3: Invented flow</figcaption>'
        '</figure><p><img src="b.png"></p></main>'
    )
    assert stored(html, tmp_path) == ["[image: Invented sequence]", "Figure 3: Invented flow", "[image]"]


def test_superscripts_and_subscripts_keep_their_position(tmp_path: Path) -> None:
    html = (
        "<main><p>Up to 2<sup>32</sup> and x<sub>1</sub> or y<sub>i+1</sub>,"
        " see<a href='#a'><sup>&lt;3&gt;</sup></a>."
        "</p><table><tr><td>2<sup>8</sup></td></tr></table></main>"
    )
    blocks = stored(html, tmp_path)
    assert blocks[0] == "Up to 2^32 and x_1 or y_{i+1}, see<3>."
    assert "2^8" in blocks[1]


def test_scripts_are_untouched_without_the_profile() -> None:
    assert convert("<main><p>2<sup>32</sup></p></main>", "", GENERIC).blocks == ["232"]


def test_a_cell_keeps_its_paragraphs_lines_and_items(tmp_path: Path) -> None:
    html = (
        "<main><table><tr><th>Name</th><th>Meaning</th></tr>"
        "<tr><td>A</td><td><p>first</p><p>second</p></td></tr>"
        "<tr><td>B</td><td>one<br>two | three</td></tr>"
        "<tr><td>C</td><td><ul><li>x</li><li>y</li></ul></td></tr></table></main>"
    )
    rows = stored(html, tmp_path)[0].split("\n")
    assert rows[2] == "| A | first<br>second |"
    assert rows[3] == r"| B | one<br>two \| three |"
    assert rows[4] == "| C | - x<br>- y |"


def test_a_cell_is_one_run_without_the_profile() -> None:
    html = "<main><table><tr><td>A</td><td><p>first</p><p>second</p></td></tr></table></main>"
    assert convert(html, "", GENERIC).blocks == ["| A | first second |\n| --- | --- |"]


def test_code_keeps_lines_and_indentation_and_a_no_break_space_becomes_a_space(tmp_path: Path) -> None:
    html = "<main><pre>struct {\n    int a;\n}</pre><pre>&nbsp;&nbsp;x\n&nbsp;y</pre></main>"
    assert stored(html, tmp_path) == ["struct {\n    int a;\n}", "  x\n y"]


def test_a_bracketed_reference_link_reduces_to_its_label(tmp_path: Path) -> None:
    html = (
        '<main><p>See <a href="https://example.test/x">[ABC]</a> and <a href="../ms-yyy/abc">[MS-YYY]</a>.</p></main>'
    )
    assert stored(html, tmp_path) == ["See [ABC] and [MS-YYY]."]
    assert to_plain("a [[X]](http://h/p) b [y](z)") == "a [X] b y"


def test_a_relative_link_on_a_url_page_resolves_to_a_url() -> None:
    assert resolve_href(URL, "../ms-yyy/abc#top") == (
        "https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-yyy/abc",
        "top",
    )
    assert resolve_href("a/b.html", "c.html") == ("a/c.html", "")

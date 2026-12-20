"""The converter fixes the sandbox prototypes' DEFECTS.md files asked for (`zl.converter_backlog`), the last batch.

The markup is invented, in the shape of each generator's output. The earlier fixes are pinned in
`test_converter_structure.py` and `test_regions.py`. These need no libzim.
"""

from __future__ import annotations

from primarysource.zim import markdown


def _convert(body: str) -> markdown.Document:
    return markdown.convert(f"<html><body>{body}</body></html>", "x.html")


def test_material_tab_labels_each_head_their_own_panel() -> None:
    tabs = (
        '<div class="tabbed-set tabbed-alternate"><input type="radio" id="a" checked><input type="radio" id="b">'
        '<div class="tabbed-labels"><label for="a">pip</label><label for="b">conda</label></div>'
        '<div class="tabbed-content"><div class="tabbed-block"><pre>pip install x</pre></div>'
        '<div class="tabbed-block"><pre>conda install x</pre></div></div></div><p>end</p>'
    )
    assert _convert(tabs).blocks == [
        "**pip**",
        "```\npip install x\n```",
        "**conda**",
        "```\nconda install x\n```",
        "end",
    ]


def test_a_doxygen_signature_table_is_one_declaration() -> None:
    table = (
        '<div class="memproto"><table class="memname"><tr><td class="memname">void event_active </td><td>(</td>'
        '<td class="paramtype">struct event *&#160;</td><td class="paramname"><em>ev</em>, </td></tr>'
        '<tr><td></td><td></td><td class="paramtype"><a href="t.html">int</a>&#160;</td>'
        '<td class="paramname"><em>res</em>&#160;</td></tr>'
        "<tr><td></td><td>)</td><td></td><td></td></tr></table></div>"
    )
    assert _convert(table).blocks == ["```\nvoid event_active(struct event *ev, int res)\n```"]


def test_a_texinfo_index_is_one_line_per_entry_and_has_no_jump_bar() -> None:
    jump = (
        '<table class="cp-letters-{}-printindex"><tr><th>Jump to: &nbsp; </th>'
        '<td><a href="#a">-</a> <a href="#b">A</a></td></tr></table>'
    )
    entries = (
        '<table class="cp-entries-printindex"><tr><td></td><th>Index Entry</th>'
        "<td>&nbsp;</td><th>Section</th></tr>"
        '<tr><td colspan="4"><hr></td></tr><tr><th><a id="letter">-</a></th></tr>'
        '<tr><td></td><td><a href="#index-e">-e, example</a>:</td>'
        '<td>&nbsp;</td><td><a href="#Over">Overview</a></td>'
        "</tr></table>"
    )
    page = "<h2>Index</h2>" + jump.format("header") + entries + jump.format("footer")
    assert _convert(page).blocks == ["## Index", "- [-e, example](x.html#index-e): [Overview](x.html#Over)"]


def test_a_caption_comes_before_its_table() -> None:
    table = (
        '<table><caption><span>Nested Classes</span><span class="tabEnd">&nbsp;</span></caption>'
        "<tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table><p>after</p>"
    )
    assert _convert(table).blocks == ["Nested Classes", "| A | B |\n| --- | --- |\n| 1 | 2 |", "after"]


def test_a_zero_width_space_is_removed_from_text_and_code() -> None:
    page = _convert("<pre>put&#8203;(int a)</pre><p>put&#8203;(int a)</p>")
    assert page.blocks == ["```\nput(int a)\n```", "put(int a)"]


def test_links_inside_code_stay_links() -> None:
    page = _convert(
        '<p><code><a href="X.html#add(E)">add</a>, <a href="X.html#clear()">clear</a>()</code> and '
        "<code>a[0](1)</code></p>"
        '<table><tr><th>t</th></tr><tr><td><code><a href="y.html">Y</a></code></td></tr></table>'
    )
    assert page.blocks == [
        "[`add`](X.html#add(E)), [`clear`](X.html#clear())`()` and `a[0](1)`",
        "| t |\n| --- |\n| [`Y`](y.html) |",
    ]


def test_the_old_javadoc_navigation_bar_is_not_content() -> None:
    page = _convert(
        '<TABLE><TR><TD CLASS="NavBarCell1"><A NAME="navbar_top_firstrow"></A>'
        '<table><tr><td><A href="o.html">Overview</A></td></tr></table></TD></TR>'
        '<TR><TD CLASS="NavBarCell2">PREV CLASS</TD></TR></TABLE><h2>Class X</h2>'
    )
    assert page.blocks == ["## Class X"]


def test_a_typedoc_badge_is_not_glued_to_the_name() -> None:
    page = _convert('<h3><code class="tsd-tag">Optional</code><span>absolute</span></h3>')
    assert page.blocks == ["### `Optional` absolute"]


def test_typedoc_and_javadoc_signatures_are_code_blocks() -> None:
    typedoc = (
        '<ul class="tsd-signatures"><li class="tsd-signature">f(<br/>&#160;&#160;a: <span>string</span>,<br/>'
        "&#160;&#160;b: number<br/>)</li></ul><p>after</p>"
    )
    assert _convert(typedoc).blocks == ["```\nf(\n  a: string,\n  b: number\n)\n```", "after"]
    javadoc = (
        '<div class="member-signature"><span class="modifiers">public</span>&nbsp;<span>void</span>&nbsp;'
        '<span class="element-name">put</span>&#8203;<span class="parameters">(T item,\n int count)</span></div>'
        '<div class="block">Stores it.</div>'
    )
    assert _convert(javadoc).blocks == ["```\npublic void put(T item,\n int count)\n```", "Stores it."]


def test_an_alabaster_footer_and_ribbon_are_dropped_but_an_articles_footer_div_is_not() -> None:
    page = _convert(
        '<p>x</p><a href="h"><img alt="Fork me on GitHub" src="f.png"></a>'
        '<div class="footer">Powered by Sphinx</div><p>y</p>'
    )
    assert page.blocks == ["x", "y"]
    assert _convert('<article><div class="footer">byline</div></article>').blocks == ["byline"]


def test_a_typedoc_alert_keeps_its_kind() -> None:
    page = _convert('<div class="tsd-alert tsd-alert-note"><p class="tsd-alert-title">Note</p><p>Body</p></div>')
    assert page.blocks == ["**Note:** Body"]


def test_dokkas_copy_popup_is_not_content() -> None:
    page = _convert(
        '<pre>a<br>b</pre><span class="copy-tooltip"><div class="copy-popup-wrapper">'
        "<span>Content copied to clipboard</span></div></span>"
    )
    assert page.blocks == ["```\na\nb\n```"]


def test_scaladocs_package_tree_and_search_results_are_not_content() -> None:
    page = _convert(
        '<div id="search"><span id="doc-title">Lib<span id="doc-version">1.0</span></span></div>'
        '<div id="search-results"><p>results</p></div>'
        '<div id="subpackage-spacer"><div id="packages"><h1>Packages</h1></div></div>'
        '<div id="content"><h1>Try</h1></div>'
    )
    assert page.blocks == ["# Try"]


def test_rustdocs_since_badge_is_labelled_and_its_source_link_dropped() -> None:
    page = _convert(
        '<span class="rightside"><span class="since">1.0.0</span> · '
        '<a class="src" href="../src/x.rs.html#10">Source</a></span><h4>pub fn f()</h4>'
    )
    assert page.blocks == ["since 1.0.0", "#### pub fn f()"]
    assert page.links == []


def test_a_mandoc_page_has_its_name_above_its_sections() -> None:
    page = _convert(
        '<table class="head"><tr><td class="head-ltitle">LS(1)</td><td class="head-vol">User Commands</td>'
        '<td class="head-rtitle">LS(1)</td></tr></table><h1 class="Sh">NAME</h1><p>ls</p><h2 class="Ss">Sub</h2>'
        '<table class="foot"><tr><td class="foot-date">2025</td><td class="foot-os">GNU</td></tr></table>'
    )
    assert page.blocks == ["# LS(1)", "User Commands", "## NAME", "ls", "### Sub"]
    assert page.title == "LS(1)"
    assert page.span(0) == (0, 5)  # the page name owns every section


def test_javadocs_wrapper_lists_do_not_indent_the_body_into_a_code_block() -> None:
    page = _convert(
        '<ul class="blockList"><li class="blockList"><section><ul class="blockListLast"><li class="blockList">'
        '<h4>of</h4><div class="block"><span class="deprecatedLabel">Deprecated.</span>&nbsp;'
        '<div class="deprecationComment">Unsupported operation.</div></div>'
        "<dl><dt>Throws:</dt><dd><code>X</code> - always</dd></dl></li></ul></section></li></ul>"
        "<ul><li>a real list</li></ul>"
    )
    assert page.blocks == [
        "#### of",
        "**Deprecated.**",
        "Unsupported operation.",
        "**Throws:**",
        "`X` - always",
        "- a real list",
    ]

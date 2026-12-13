"""Structure defects found by the documentation-generator prototypes (docs/prototypes/*/DEFECTS.md).

The HTML is invented, in the shape the generators emit; none of it is upstream text.
"""

from __future__ import annotations

from primarysource.readers.html import GENERIC, Profile, convert, fence_language


def blocks(html: str) -> list[str]:
    return convert(f"<main>{html}</main>", "x.html").blocks


# --- 1. line breaks inside <pre> ---------------------------------------------------------------------------


def test_br_inside_pre_is_a_newline() -> None:
    """TypeDoc, Dokka and javadoc 8 separate the lines of a snippet with <br> and no newline character."""
    html = "<pre><code>import a.B<br>import a.C<br><br>fun test() {<br>  B().run()<br>}</code></pre>"
    assert blocks(html) == ["```\nimport a.B\nimport a.C\n\nfun test() {\n  B().run()\n}\n```"]
    old_javadoc = "<PRE>public class Folder<BR>extends Resource<BR>implements Rule</PRE>"
    assert blocks(old_javadoc) == ["```\npublic class Folder\nextends Resource\nimplements Rule\n```"]


def test_a_br_followed_by_a_newline_is_one_break_and_images_in_pre_are_not_code() -> None:
    doc = convert("<main><pre>a<br>\nb<br/>\n<img src='t.gif' alt='tree'>c</pre></main>", "x")
    assert doc.blocks == ["```\na\nb\nc\n```"], "no '[image: tree]' paragraph after the fence"
    assert doc.dropped_images == 1


def test_line_wrappers_inside_pre_end_a_line() -> None:
    no_newlines = "<pre><code><span class='line'>one</span><span class='line'>two</span></code></pre>"
    assert blocks(no_newlines) == ["```\none\ntwo\n```"]
    shiki = "<pre><code><span class='line'>one</span>\n<span class='line'>two</span>\n</code></pre>"
    assert blocks(shiki) == ["```\none\ntwo\n```"], (
        "the newline between the spans is the same break, not a blank line"
    )
    chroma = (
        "<pre><code><span class='line'><span class='cl'>one\n</span></span>"
        "<span class='line'><span class='cl'>two\n</span></span></code></pre>"
    )
    assert blocks(chroma) == ["```\none\ntwo\n```"]
    divs = "<pre><div class='line'>x = 1</div><div class='line'>  y = 2</div></pre>"
    assert blocks(divs) == ["```\nx = 1\n  y = 2\n```"]
    per_code = "<pre><code>first</code><code>second</code></pre>"
    assert blocks(per_code) == ["```\nfirst\nsecond\n```"]


def test_inline_markup_inside_pre_does_not_break_lines() -> None:
    assert blocks("<pre>a <span>b</span> <code>c</code> <em>d</em></pre>") == ["```\na b c d\n```"]
    assert blocks("<pre><code>x</code></pre>") == ["```\nx\n```"], "a single <code> is the code, not a line"


# --- 2. implied end tags ----------------------------------------------------------------------------------


def test_table_with_omitted_end_tags_keeps_its_body() -> None:
    html = (
        "<table><caption>Encodings</caption><tr><th>Encoding<th>Alphabet"
        "<tr><td>base16<td>0-9 A-F<tr><td>base32<td>A-Z 2-7</table>"
    )
    table = next(b for b in blocks(html) if b.startswith("|"))
    assert table.split("\n") == [
        "| Encoding | Alphabet |",
        "| --- | --- |",
        "| base16 | 0-9 A-F |",
        "| base32 | A-Z 2-7 |",
    ]


def test_cells_without_a_row_and_sections_close_rows() -> None:
    table = next(b for b in blocks("<table><thead><th>a<th>b<tbody><td>1<td>2<tr><td>3<td>4</table>") if b[0] == "|")
    assert table.split("\n")[2:] == ["| 1 | 2 |", "| 3 | 4 |"]


def test_a_table_inside_a_cell_is_text_of_that_cell() -> None:
    html = "<table><tr><td>outer<table><tr><td>in1</td><td>in2</td></tr></table></td><td>side</td></tr></table>"
    table = next(b for b in blocks(html) if b[0] == "|")
    assert table.split("\n")[0] == "| outer in1 in2 | side |"


# --- 3. <pre> in table cells ------------------------------------------------------------------------------


def test_pre_in_a_data_table_stays_an_inline_code_span() -> None:
    html = "<table><tr><th>Field</th><th>Example</th></tr><tr><td>a</td><td><pre>x = 1\ny = 2</pre></td></tr></table>"
    assert blocks(html)[0].split("\n")[2] == "| a | `x = 1<br>y = 2` |"


def test_a_cartouche_is_emitted_as_blocks() -> None:
    """Texinfo @cartouche: a one-cell table around prose and an example."""
    html = (
        "<table class='cartouche'><tr><td><p>Intro text.</p><div class='example'><pre class='language-sh'>"
        "#!/bin/sh\necho hello\n</pre></div><p>Outro.</p></td></tr></table>"
    )
    assert blocks(html) == ["Intro text.", "```sh\n#!/bin/sh\necho hello\n```", "Outro."]


def test_a_single_column_table_of_values_is_still_a_pipe_table() -> None:
    assert blocks("<table><tr><th>Name</th></tr><tr><td>one</td></tr></table>")[0].startswith("| Name |")


def test_a_multitable_row_with_a_pre_keeps_the_pipe_table() -> None:
    html = "<table><tr><td>Shell script:</td><td><pre>echo a\necho b</pre></td></tr></table>"
    assert blocks(html) == ["| Shell script: | `echo a<br>echo b` |\n| --- | --- |"]


# --- 4. javadoc 17 div grids ------------------------------------------------------------------------------


def test_summary_table_divs_become_a_pipe_table() -> None:
    html = (
        "<div class='caption'><span>Methods</span></div>"
        "<div class='summary-table three-column-summary'>"
        "<div class='table-header col-first'>Modifier and Type</div><div class='table-header col-second'>Method</div>"
        "<div class='table-header col-last'>Description</div>"
        "<div class='col-first even-row-color'><code>int</code></div>"
        "<div class='col-second even-row-color'><code>size()</code></div>"
        "<div class='col-last even-row-color'><div class='block'>Number of items.</div></div>"
        "<div class='col-first odd-row-color'><code>void</code></div>"
        "<div class='col-second odd-row-color'><code>clear()</code></div>"
        "<div class='col-last odd-row-color'><div class='block'>Removes all.</div></div></div><p>After.</p>"
    )
    assert blocks(html) == [
        "Methods",
        "| Modifier and Type | Method | Description |\n| --- | --- | --- |\n"
        "| `int` | `size()` | Number of items. |\n| `void` | `clear()` | Removes all. |",
        "After.",
    ]


def test_two_column_constructor_grid_and_plain_div_grids() -> None:
    grid = (
        "<div class='summary-table two-column-summary'><div class='table-header col-first'>Constructor</div>"
        "<div class='table-header col-last'>Description</div>"
        "<div class='col-constructor-name'><code>Box()</code></div>"
        "<div class='col-last'>Makes one.</div></div>"
    )
    assert blocks(grid) == ["| Constructor | Description |\n| --- | --- |\n| `Box()` | Makes one. |"]
    plain = "<div class='grid'><div class='col-first'>a</div><div class='col-second'>b</div></div>"
    assert blocks(plain) == ["a", "b"], "a div grid that is not a summary-table is left alone"


# --- 5. fence languages -----------------------------------------------------------------------------------


def test_fence_language_sources() -> None:
    cases = {
        '<pre><code class="language-bash">pip install x</code></pre>': "bash",
        '<pre class="language-go"><code>x := 1</code></pre>': "go",
        '<pre data-language="rust">fn main() {}</pre>': "rust",
        '<div class="highlight-python notranslate"><div class="highlight"><pre>print(2)</pre></div></div>': "python",
        '<div class="language-python highlight"><pre><span></span><code>print(1)</code></pre></div>': "python",
        '<div class="sourceCode" id="cb1"><pre class="sourceCode python"><code>x</code></pre></div>': "python",
        '<pre><code class="hljs javascript">let a</code></pre>': "javascript",
        '<div class="highlight highlight-source-yaml"><pre>a: 1</pre></div>': "yaml",
        '<div class="highlight-default notranslate"><div class="highlight"><pre>plain</pre></div></div>': "",
        '<body class="language-en"><div class="content"><pre>text</pre></div></body>': "",
        '<pre><code class="hljs">text</code></pre>': "",
    }
    for html, lang in cases.items():
        assert blocks(html)[0].split("\n")[0] == "```" + lang, html


def test_fence_language_function() -> None:
    assert fence_language("brush: python") == "python"
    assert fence_language("lang-js prettyprint") == "js"
    assert fence_language("highlight-shell-session notranslate", wrapper=True) == "shell-session"
    assert fence_language("language-en", wrapper=True) == ""


# --- 6. details, definition links, tabs, admonitions --------------------------------------------------------


def test_details_id_is_an_anchor_named_by_its_summary() -> None:
    html = (
        '<h2 id="a">A</h2><details id="example-X" class="example"><summary>Example (X)</summary><pre>code()</pre>'
        '</details><h2 id="b">B</h2><p>after</p>'
    )
    doc = convert(f"<main>{html}</main>", "x.html")
    assert doc.blocks == ["## A", "**Example (X)**", "```\ncode()\n```", "## B", "after"]
    span = doc.section("example-X")
    assert span is not None and doc.blocks[span[0] : span[1]] == ["**Example (X)**", "```\ncode()\n```"]
    plain = blocks("<details><summary>More</summary><p>text</p></details>")
    assert plain == ["More", "text"], "a summary without an id stays a plain line"


def test_dt_link_is_kept_when_the_term_has_no_id() -> None:
    html = '<dl><dt><a class="struct" href="struct.Widget.html">Widget</a></dt><dd>A widget.</dd></dl>'
    assert blocks(html) == ["**[Widget](struct.Widget.html)**", "A widget."]
    anchored = '<dl><dt id="w"><a href="struct.Widget.html">Widget</a></dt><dd>A widget.</dd></dl>'
    assert blocks(anchored) == ["**Widget**", "A widget."], "a term with its own id is an anchor, not a link"


def test_sphinx_tab_labels_lead_their_panels() -> None:
    html = (
        '<div class="sphinx-tabs"><div role="tablist"><button role="tab" id="t0" aria-controls="p0">Bash</button>'
        '<button role="tab" id="t1" aria-controls="p1">Zsh</button></div>'
        '<div role="tabpanel" id="p0"><p>Add this to bashrc.</p></div>'
        '<div role="tabpanel" id="p1" aria-labelledby="t1" hidden><p>Add this to zshrc.</p></div></div>'
    )
    assert blocks(html) == ["**Bash**", "Add this to bashrc.", "**Zsh**", "Add this to zshrc."]


def test_tab_labels_match_panels_by_id_not_only_by_order() -> None:
    html = (
        '<button role="tab" id="t0" aria-controls="p0">Bash</button>'
        '<button role="tab" id="t1" aria-controls="p1">Zsh</button>'
        '<div role="tabpanel" id="p1"><p>zsh text</p></div><div role="tabpanel" id="p0"><p>bash text</p></div>'
    )
    assert blocks(html) == ["**Zsh**", "zsh text", "**Bash**", "bash text"]


def test_admonition_kind_leads_its_paragraph() -> None:
    html = (
        '<div class="admonition warning"><p class="admonition-title">Warning</p>'
        "<p>Do not do this.</p></div><p>Next.</p>"
    )
    assert blocks(html) == ["**Warning:** Do not do this.", "Next."]
    code_first = '<div class="admonition note"><p class="admonition-title">Note</p><pre>x</pre></div>'
    assert blocks(code_first) == ["**Note:**", "```\nx\n```"]
    empty = '<div class="admonition note"><p class="admonition-title">Note</p></div><p>Next.</p>'
    assert blocks(empty) == ["**Note:**", "Next."]


# --- 7. rustdoc glyphs --------------------------------------------------------------------------------------


def test_section_sign_permalink_is_dropped_from_headings() -> None:
    doc = convert(
        '<main><h2 id="examples"><a href="#examples" class="doc-anchor">§</a>Examples</h2>'
        '<h2 id="structs">Structs<a href="#structs" class="anchor">§</a></h2>'
        "<h2 id='legal'>§ 5 Scope</h2></main>",
        "x.html",
    )
    assert doc.blocks == ["## Examples", "## Structs", "## § 5 Scope"]
    assert [h.text for h in doc.headings] == ["Examples", "Structs", "§ 5 Scope"]


def test_expand_description_summary_is_dropped() -> None:
    html = (
        '<details class="toggle top-doc" open><summary class="hideme"><span>Expand description</span></summary>'
        '<div class="docblock"><p>Real text.</p></div></details>'
    )
    assert blocks(html) == ["Real text."]


# --- 8. literal asterisks in a definition ------------------------------------------------------------------


def test_star_args_in_a_definition_survive() -> None:
    html = (
        '<dl><dt id="f"><em class="sig-param"><span class="o">*</span><span class="n">args</span></em>, '
        '<em class="sig-param"><span class="o">**</span><span class="n">kwargs</span></em></dt><dd>Body.</dd></dl>'
    )
    assert blocks(html)[0] == "**\\*args, \\*\\*kwargs**"
    code = '<dl><dt id="r"><code>widget.run(speed)</code></dt><dd>Runs.</dd></dl>'
    assert blocks(code)[0] == "**`widget.run(speed)`**"
    in_code = '<dl><dt id="k"><code>f(**kwargs)</code></dt><dd>x</dd></dl>'
    assert blocks(in_code)[0] == "**`f(**kwargs)`**"


# --- an optional </head> -----------------------------------------------------------------------------------


def test_a_head_with_no_end_tag_ends_at_the_body() -> None:
    """HTML does not require `</head>`; Bikeshed, which writes W3C's specifications, leaves it out. The head is
    skipped as chrome, so without this the whole page was read as still being inside it and came out empty."""
    page = "<!doctype html><html><head><title>T</title><style>p { x: y }</style><body><h2 id=a>One</h2><p>Text.</p>"
    doc = convert(page, "x.html")
    assert doc.blocks == ["## One", "Text."]
    assert [h.anchor for h in doc.headings] == ["a"]
    linked = convert(page.replace("Text.", "<a href='#a'>go</a>"), "x.html")
    assert [link.anchor for link in linked.links] == ["a"]


def test_a_head_with_neither_end_tag_nor_body_ends_at_the_first_content_element() -> None:
    page = "<!doctype html><html><head><title>T</title><link rel=canonical href=x><h2 id=a>One</h2><p>Text.</p>"
    assert convert(page, "x.html").blocks == ["## One", "Text."]


# --- 4. colspan and rowspan ---------------------------------------------------------------------------------


def _table(html: str) -> list[str]:
    return next(b for b in blocks(html) if b.startswith("|")).split("\n")


def test_colspan_marks_the_covered_columns() -> None:
    html = "<table><tr><th>a<th>b<th>c<tr><td colspan=2>wide<td>x<tr><td>y<td colspan=2>wider</table>"
    assert _table(html) == [
        "| a | b | c |",
        "| --- | --- | --- |",
        "| wide | < | x |",
        "| y | wider | < |",
    ]


def test_rowspan_marks_the_covered_rows_and_shifts_the_next_cells() -> None:
    html = "<table><tr><th>a<th>b<tr><td rowspan=2>tall<td>1<tr><td>2</table>"
    assert _table(html) == ["| a | b |", "| --- | --- |", "| tall | 1 |", "| ^ | 2 |"]


def test_a_cell_with_both_spans_and_a_literal_marker() -> None:
    html = "<table><tr><th>a<th>b<th>c<tr><td colspan=2 rowspan=2>big<td><<tr><td>^</table>"
    assert _table(html)[2:] == ["| big | < | \\< |", "| ^ | ^ | \\^ |"]


def test_bad_span_values_are_ignored() -> None:
    html = "<table><tr><th colspan=x>a<th colspan=0>b<tr><td rowspan=-1>1<td>2</table>"
    assert _table(html) == ["| a | b |", "| --- | --- |", "| 1 | 2 |"]


def test_a_table_without_spans_is_unchanged() -> None:
    assert _table("<table><tr><th>a<th>b<tr><td>1</table>") == ["| a | b |", "| --- | --- |", "| 1 |  |"]


def _ruler(n: int) -> str:
    return "".join(f"<td>{i}</td>" for i in range(n))


def test_a_bit_diagram_becomes_one_row_per_field() -> None:
    html = (
        f"<table><tr>{_ruler(8)}</tr>"
        "<tr><td colspan=3>kind</td><td colspan=5>size</td></tr>"
        "<tr><td colspan=4 rowspan=2>payload</td><td>f</td><td colspan=3></td></tr>"
        "<tr><td colspan=4>tail</td></tr></table>"
    )
    assert _table(html) == [
        "| Row | Bits | Field |",
        "| --- | --- | --- |",
        "| 1 | 0-2 | kind |",
        "| 1 | 3-7 | size |",
        "| 2-3 | 0-3 | payload |",
        "| 2 | 4 | f |",
        "| 2 | 5-7 | - |",
        "| 3 | 4-7 | tail |",
    ]


def test_the_ruler_may_spell_tens_as_two_digits() -> None:
    cells = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "1 0", "1"]
    ruler = "".join(f"<td>{c}</td>" for c in cells)
    rows = _table(f"<table><tr>{ruler}</tr><tr><td colspan=12>all</td></tr></table>")
    assert rows[2:] == ["| 1 | 0-11 | all |"]


def test_a_row_of_other_numbers_is_not_a_ruler() -> None:
    cells = "".join(f"<td>{i + 1}</td>" for i in range(8))
    assert _table(f"<table><tr>{cells}</tr><tr><td colspan=8>x</td></tr></table>")[0].startswith("| 1 | 2 |")


def _ruler_cells(count: int, *, nbsp: str = " ") -> list[str]:
    """Ruler cells as Microsoft prints them: the tens digit, a space, the units digit, then bare units."""
    cells = []
    for i in range(count):
        cells.append(f"{i // 10}{nbsp}{i % 10}" if i and i % 10 == 0 else str(i % 10 if i >= 10 else i))
    return cells


def _row(cells: list[str], tag: str = "td") -> str:
    return "<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>"


def test_a_ruler_without_spans_is_a_bit_diagram_16_wide() -> None:
    data = _row(["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p"])
    rows = _table(f"<table>{_row(_ruler_cells(16))}{data}</table>")
    assert rows[:3] == ["| Row | Bits | Field |", "| --- | --- | --- |", "| 1 | 0 | a |"]
    assert rows[-1] == "| 1 | 15 | p |"
    assert len(rows) == 2 + 16


def test_a_ruler_without_spans_is_a_bit_diagram_32_wide() -> None:
    rows = _table(f"<table>{_row(_ruler_cells(32))}{_row(['x'] * 32)}</table>")
    assert rows[-1] == "| 1 | 31 | x |"


def test_a_ruler_in_header_cells_or_with_non_breaking_spaces_is_still_a_ruler() -> None:
    header = _row(_ruler_cells(16, nbsp=" "), "th")
    rows = _table(f"<table>{header}{_row(['v'] * 16)}</table>")
    assert rows[0] == "| Row | Bits | Field |"


def test_a_ruler_with_a_spanned_cell_is_not_a_ruler() -> None:
    cells = _ruler_cells(8)
    row = "".join(f"<td>{c}</td>" for c in cells[:-2]) + "<td colspan=2>6</td>"
    rows = _table(f"<table><tr>{row}</tr><tr><td colspan=8>x</td></tr></table>")
    assert rows[0].startswith("| 0 | 1 |")


def test_a_ruler_with_a_leading_label_cell_or_a_gap_is_not_a_ruler() -> None:
    label = _row(["bit", *_ruler_cells(8)])
    assert _table(f"<table>{label}{_row(['x'] * 9)}</table>")[0].startswith("| bit |")
    gap = _row(["0", "1", "2", "4", "5", "6", "7", "8"])
    assert _table(f"<table>{gap}{_row(['x'] * 8)}</table>")[0].startswith("| 0 | 1 |")


def test_a_ruler_with_nothing_below_it_stays_a_table() -> None:
    assert _table(f"<table>{_row(_ruler_cells(8))}</table>")[0].startswith("| 0 | 1 |")


HEADERLESS = Profile(headerless_tables=True)


def _profiled(html: str, profile: Profile) -> list[str]:
    return [b for b in convert(html, "", profile).blocks if b.startswith("|")][0].splitlines()


def test_a_table_without_th_gets_an_empty_header_row_under_the_profile() -> None:
    rows = _profiled("<table><tr><td>a<td>b<tr><td>1<td>2</table>", HEADERLESS)
    assert rows == ["|  |  |", "| --- | --- |", "| a | b |", "| 1 | 2 |"]


def test_a_table_with_th_keeps_its_header_under_the_profile() -> None:
    rows = _profiled("<table><tr><th>a<th>b<tr><td>1<td>2</table>", HEADERLESS)
    assert rows == ["| a | b |", "| --- | --- |", "| 1 | 2 |"]


def test_the_generic_profile_keeps_a_td_first_row_as_the_header() -> None:
    rows = _profiled("<table><tr><td>a<td>b<tr><td>1<td>2</table>", GENERIC)
    assert rows[0] == "| a | b |"


def test_a_headerless_table_with_spans_gets_an_empty_header_row() -> None:
    rows = _profiled("<table><tr><td colspan=2>a<tr><td>1<td>2</table>", HEADERLESS)
    assert rows == ["|  |  |", "| --- | --- |", "| a | < |", "| 1 | 2 |"]


def test_a_ruler_whose_tens_are_split_by_a_break_is_still_a_ruler_with_cell_breaks() -> None:
    # With `cell_breaks` a `<br>` inside a cell is kept as `<br>`, so Learn's "1 0" arrives as "1<br>0".
    cells = [c if c != "1 0" else "1<br>0" for c in _ruler_cells(16)]
    cells = [f"{i // 10}<br>{i % 10}" if i and i % 10 == 0 else cells[i] for i in range(16)]
    html = f"<table>{_row(cells)}{_row(['v'] * 16)}</table>"
    rows = _profiled(html, Profile(cell_breaks=True))
    assert rows[0] == "| Row | Bits | Field |"
    assert rows[-1] == "| 1 | 15 | v |"


def test_a_ruler_with_a_two_column_zero_and_a_trailing_empty_cell_is_still_a_ruler() -> None:
    # Microsoft's FSCC diagrams: the ruler's first cell spans two columns and the row ends in an empty cell.
    cells = _ruler_cells(16)
    html = (
        "<table><tr><td colspan=2>0" + "".join(f"<td>{c}" for c in cells[1:]) + "<td></tr>"
        "<tr><td colspan=16>whole</tr></table>"
    )
    rows = _profiled(html, Profile())
    assert rows[0] == "| Row | Bits | Field |"
    assert rows[-1] == "| 1 | 0-15 | whole |"


def test_a_definition_term_inside_a_list_item_is_indented_with_the_item() -> None:
    """Bikeshed's `dl.switch` sits inside an algorithm step: its terms belong under the step, not at the margin."""
    html = "<ol><li>Switch on mode:<dl><dt>manual<dd><ol><li>Do it.</li></ol></dl></li></ol>"
    out = blocks(html)
    assert any(b.startswith("  **manual**") for b in out), out
    assert blocks("<dl><dt>manual<dd>Do it.</dl>")[0] == "**manual**"


def test_a_code_block_in_a_list_item_stays_under_its_item() -> None:
    out = blocks("<ol><li>One:<pre>x = 1\ny = 2</pre></li><li>Two.</li></ol>")
    assert out == ["1. One:", "  ```\n  x = 1\n  y = 2\n  ```", "2. Two."]
    assert blocks("<pre>x</pre>") == ["```\nx\n```"]

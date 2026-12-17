"""The `m17` collection over invented LaTeX shaped like the real `M17_spec.tex`: one root file, chapters and an
appendix, tables, a licence chapter, equations. No real specification text anywhere."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource.errors import LibError
from primarysource.m17 import catalogue as m17
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library

SPEC_TEX = r"""% build note
\documentclass{article}
\begin{document}
\title{Invented Widget Protocol}

\chapter{Licenses}
\label{ch:licenses}

Copyright nobody. Widgets may be freely copied under the Invented Documentation License.

\chapter{Data Link Layer}
\label{ch:dll}

\section{Frame}
A frame holds a widget.

\section{CRC}
\label{sec:crc}

The check uses the polynomial $x^{3} + x + 1$ with initial value \texttt{0xFFFF}; see Table~\ref{tab:vectors}.

\begin{tabular}{ll}
\hline
Message & Check \\
\hline
(empty) & 0xFFFF \\
\end{tabular}

\subsection{Packet Mode}
\label{sec:packet}
Packets carry gaskets.

\chapter{Last}
\appendix
\chapter{Address Encoding}
\label{app:address}

Callsigns are packed in base 40.

\section{Alphabet}
Letters, digits and a dash.

\chapter{Golay Encoder}

Extended code with $g(x) = x^{11} + 1$.
\end{document}
"""


def archive_for(spec_tex: str = SPEC_TEX) -> dict[str, bytes]:
    return {"M17_spec.tex": spec_tex.encode(), "README.md": b"ignored", "img/logo.png": b"\x89PNG"}


def test_the_pin_is_a_commit_with_a_digest_and_the_licence_names_where_it_was_read() -> None:
    [tree] = m17.SPEC.trees
    [pin] = tree.pins
    assert len(pin.commit) == 40 and pin.files_sha256 and len(pin.files_sha256) == 64
    assert all(pin.commit in s.url for s in pin.sources)
    assert m17.SPEC.licence.spdx == "GFDL-1.3-or-later"
    assert "Licenses" in m17.SPEC.licence.evidence and pin.commit[:12] in m17.SPEC.licence.evidence
    assert "GPL-2.0-or-later" in m17.SPEC.licence.attribution
    assert m17.SPEC.prefix == "m17_" and "Loop:" in m17.SPEC.instructions


def test_the_root_is_one_numbered_document_with_chapters_then_lettered_appendices() -> None:
    build = m17.build(archive_for(), m17.PIN)
    [doc] = build.docs
    assert doc.id == "m17-spec" and doc.meta["licence"] == "GFDL-1.3-or-later" and doc.meta["path"] == "M17_spec.tex"
    ids = [s.id for s in doc.sections]
    assert ids == ["0", "1", "2", "2.1", "2.2", "2.2.1", "3", "A", "A.1", "B"]
    assert [s.title for s in doc.sections if s.id in {"2.2", "2.2.1", "B"}] == ["CRC", "Packet Mode", "Golay Encoder"]
    assert {s.id: s.anchor for s in doc.sections}["2.2"] == "sec:crc"


def test_a_table_is_rows_of_cells_and_math_is_kept_as_its_source() -> None:
    [doc] = m17.build(archive_for(), m17.PIN).docs
    crc = next(s for s in doc.sections if s.id == "2.2")
    assert any(u.startswith("[tabular]\nMessage | Check\n(empty) | 0xFFFF") for u in crc.units)
    assert "$x^{3} + x + 1$" in crc.units[0] or "x^3" in crc.units[0] or "x^{3}" in crc.units[0]
    assert "0xFFFF" in crc.units[0] and "Table~" not in crc.units[0]


def test_chapter_numbers_are_aliases_so_dotted_refs_resolve_and_the_pin_label_names_the_document() -> None:
    build = m17.build(archive_for(), m17.PIN)
    assert build.aliases == {
        "1": "m17-spec",
        "2": "m17-spec",
        "3": "m17-spec",
        "A": "m17-spec",
        "B": "m17-spec",
        "m17-" + m17.PIN.label: "m17-spec",
    }


def test_a_missing_root_is_refused_with_a_remedy() -> None:
    with pytest.raises(LibError, match=r"M17_spec\.tex is not in the archive") as caught:
        m17.build({"other.tex": b"x"}, m17.PIN)
    assert "report the collection" in str(caught.value.hint)


def test_import_reads_searches_and_cites_through_an_injected_transport(tmp_path: Path) -> None:
    members = archive_for()
    kept = {n: d for n, d in members.items() if n == "M17_spec.tex"}
    url = "https://forge.invalid/m17.tar.gz"
    [tree] = m17.SPEC.trees
    source = replace(tree.pins[0].sources[0], url=url)
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(kept), sources=(source,))
    spec = replace(m17.SPEC, trees=(replace(tree, pins=(pin,)),))
    library = Library(spec, tmp_path)
    [report] = library.import_edition(
        opener=opener_for({url: make_tar(members, prefix="repo-1/")}), throttle=no_wait()
    )
    assert report.pinned and report.docs == 1
    assert library.read("m17:2.2").startswith("## 2.2 CRC")
    assert "Packets carry gaskets." in library.read("m17:2.2.1")
    assert library.read("m17:2").startswith("# 0 "), "a bare chapter number names the document, not the chapter"
    assert library.read("m17:m17-spec§2").startswith("# 2 Data Link Layer")
    assert library.read("m17:m17-spec§B").startswith("# B Golay Encoder")
    assert library.read("m17:m17-spec§Alphabet").startswith("## A.1 Alphabet")
    assert library.read("m17:m17-spec§sec:crc") == library.read("m17:2.2")
    assert "2.2" in library.search("polynomial").splitlines()[0]
    cite = library.cite("m17:2.2").splitlines()[0]
    assert "GFDL 1.3 or later" in library.cite("m17:2.2") and cite.startswith("m17:m17-spec@")
    assert "GFDL-1.3-or-later" in library.status()


GADGET_TEX = r"""\documentclass{article}
\begin{document}
\chapter{Gadget Layer}

\begin{table}[H]
	\centering
	\begin{tblr}{
		colspec={|c|c|},
		rows={m},
		hlines,
	}
		HEAD & TAIL \\
		$\geq$ 4 bits & 8 bits \\
		\hline[2px]
	\end{tblr}
	\caption{Gadget Structure}
\end{table}

\begin{longtblr}[caption={Long}]{colspec={ll}}
	\toprule
	Key & Value \\ \midrule
	a\_b & 0x10 \\ \bottomrule
\end{longtblr}

\begin{NiceTabular}{|W{c}{4em}|c|c|c|}[hvlines]
	\diagbox{Byte}{Bit} & 2 & 1 & 0 \\
	\Hline[tikz=very thick]
	0 & \Block{1-3}{three-bit chunk} \\
	1 & \multicolumn{2}{c}{\textit{Spare}} & \parbox{3em}{\centering Flag} \\
	\ldots & \\
\end{NiceTabular}

The polynomial is $x^{4} + x^{2} + 1$ and the price is \$5.

\begin{align*}
	G_{1}(D) =& 1 + D^{3} \\
	G_{2}(D) =& 1 + D
\end{align*}

\begin{longtable}[]{@{}
		>{\raggedleft}p{(\columnwidth - 2\tabcolsep) * \real{0.5}}
		>{\raggedleft}p{(\columnwidth - 2\tabcolsep) * \real{0.5}}@{}}
	\toprule
	first & second \\
	1 & 2 \\
\end{longtable}
\end{document}
"""


def test_tabularray_and_nicematrix_tables_are_rows_of_cells_without_their_options() -> None:
    from primarysource.pkgdocs.readers.latex import read_latex

    doc = read_latex({"g.tex": GADGET_TEX.encode()}, "g.tex", "g", "Gadget")
    units = [u for s in doc.sections for u in s.units]
    tables = [u for u in units if u.startswith("[")]
    assert tables[0] == "[tblr]\nHEAD | TAIL\n$\\geq$ 4 bits | 8 bits"
    assert tables[1] == "[longtblr]\nKey | Value\na_b | 0x10"
    assert tables[2] == (
        "[NiceTabular]\nByte/Bit | 2 | 1 | 0\n0 | three-bit chunk |  |\n1 | Spare |  | Flag\n... |"
    ), "a spanning cell keeps its text and leaves the columns it covers empty"
    assert tables[-1] == "[longtable]\nfirst | second\n1 | 2", "a column layout over several lines is dropped"
    assert not any("colspec" in u or "hlines" in u or "real" in u for u in units)


def test_math_keeps_its_braces_inline_and_displayed() -> None:
    from primarysource.pkgdocs.readers.latex import read_latex

    doc = read_latex({"g.tex": GADGET_TEX.encode()}, "g.tex", "g", "Gadget")
    units = [u for s in doc.sections for u in s.units]
    assert "The polynomial is $x^{4} + x^{2} + 1$ and the price is $5." in units
    assert "[align*]\nG_{1}(D) =& 1 + D^{3} \\\\\nG_{2}(D) =& 1 + D" in units


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)

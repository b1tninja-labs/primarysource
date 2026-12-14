"""Invented pages in the shapes the virtio collection reads: a TeX4ht page (OASIS) and a Sphinx page (QEMU).

Nothing here is text of a real specification: the "Gadget Bus" and the "quokka" are made up, and the pages must work
with no corpus anywhere. Only the markup (chapter rules, `titlemark` spans, listings of non-breaking spaces,
`headerlink` anchors) follows what the generators write.
"""

from __future__ import annotations

BEACON = (
    '<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/vabc" integrity="sha512-x" '
    'crossorigin="anonymous"></script>\n'
)


def listing(*lines: str, kind: str = "lstlisting") -> str:
    """A `lstlisting` div: one span per line, spaces as non-breaking spaces, `<br />` and a source newline between."""
    body = ""
    for number, line in enumerate(lines, start=1):
        label = f'<span class="label"><a \n id="x1-{number}r{number}"></a></span>'
        run = f'<span \nclass="pcrr8t-x-x-80">{line.replace(" ", chr(0xA0))}</span>'
        body += f"{label}{run}<br /> \n"
    return f'<div class="{kind}" id="listing-1">{body}</div>\n'


def xref(target: str, label: str, number: str) -> str:
    """A TeX4ht cross-reference: the link text is the number, with the LaTeX label in a comment after it."""
    return f'<a \nhref="#{target}">{number}<!--tex4ht:ref: {label} --></a>'


def ruled_table(*rows: tuple[str, ...]) -> str:
    """A `tabular`: rows of `<hr>` cells rule it, doubled under the header, and a spacer row ends it."""
    rule = '<tr \nclass="hline">' + "<td><hr></td>" * len(rows[0]) + "</tr>"
    body = rule
    for number, row in enumerate(rows, start=1):
        cells = "".join(f'<td style="text-align: left;" > {cell}    </td>' for cell in row)
        body += f'<tr class="row-{number}">{cells}\n</tr>{rule}' + (rule if number == 1 else "")
    body += f'<tr class="row-{len(rows) + 1}"><td> </td>\n</tr>'
    return f'<div class="tabular"><table>{body}</table></div>\n'


def footnoted(number: int) -> tuple[str, str]:
    """(the marker, the entry of the list at the page's end) of footnote `number`, as TeX4ht links the two."""
    ident = f"fn{number}x1"
    mark = f'<sup class="textsuperscript">{number}</sup></a></span>'
    marker = f'<span class="footnote-mark"><a \nhref="#{ident}" id="{ident}-bk">{mark}<a \n id="x1-9f{number}"></a>'
    note = (
        f'<!--l. 13--><p class="noindent" ><span class="footnote-mark"><a \nhref="#{ident}-bk" id="{ident}">{mark}'
        f'<span \nclass="aer-8">Invented footnote {number} about a quokka.</span>\n'
    )
    return marker, note


def footnotes(*notes: str) -> str:
    return '<div class="footnotes">' + "".join(notes) + "             </div>\n"


def oasis_page(
    *,
    version: str = "1.4",
    title: str = "",
    quirk: str = "",
    beacon: bool = False,
    extra: str = "",
    tail: str = "",
) -> bytes:
    """A TeX4ht page: chapters 1 and 2 with numbered sections, a listing and an appendix. `extra` ends section 2.1."""
    title = title or f"Virtual I/O Device (VIRTIO) Version {version}"
    html = f"""<!DOCTYPE html>
<html><head><title>{title}</title></head><body>
<h2 class="chapterHead"><hr><span class="titlemark">1</span> <a \n id="x1-20001"></a>Overview</h2>
The Gadget Bus joins a quokka to a ring of widgets.
<h3 class="sectionHead"><span class="titlemark">1.1   </span> <a \n id="x1-30001"></a>Widget Rings</h3>
<p class="noindent">A widget ring holds <span class="aeti-10">sprockets</span> in order.</p>
<p class="noindent">The ring size MUST be a power of two.</p>
<h4 class="subsectionHead"><span class="titlemark">1.1.1   </span> <a id="x1-40001"></a>Driver Req.: Rings</h4>
<p class="noindent">The driver MUST NOT feed a quokka to the ring.</p>
{listing("struct widget {", "        le32 sprocket;", "};")}
<h3 class="sectionHead"><span class="titlemark">1.2   </span> <a \n id="x1-50001"></a>Feature Bits</h3>
<p class="noindent">Feature negotiation ends when the driver sets FEATURES_OK.</p>
<h2 class="chapterHead"><hr><span class="titlemark">2</span> <a \n id="x1-60001"></a>Devices</h2>
<h3 class="sectionHead"><span class="titlemark">2.1   </span> <a \n id="x1-70001"></a>Block Device</h3>
<p class="noindent">The gadget block device serves sectors to a quokka{quirk}.</p>
{extra}
<h2 class="appendixHead"><span class="titlemark">Appendix&nbsp;A</span>. <a \n id="x1-80001A"></a>gadget.h</h2>
<p class="noindent">The header lives elsewhere.</p>
{tail}
</body></html> \n"""
    if beacon:
        html = html.replace("</body>", BEACON + "</body>")
    return html.encode("utf-8")


def design_page(*, title: str) -> bytes:
    """The virtio-fs shape: headings with no ids, a site menu and a licence footer."""
    html = f"""<!DOCTYPE html><html><head><title>{title}</title></head><body>
<div class="navbar"><a href="/">Home</a></div>
<h1>Introduction</h1><p>A shared quokka tree.</p>
<h1>Use cases</h1><h2>Shared directories</h2><p>Two gadgets share a directory.</p>
<div class="footer"><p>Invented licence line.</p></div>
</body></html>
"""
    return html.encode("utf-8")


def sphinx_page(*, title: str = "Gizmo-user Protocol", quirk: str = "") -> bytes:
    """A Sphinx page: no numbers, headings addressed by their `headerlink`."""

    def heading(level: int, text: str, anchor: str) -> str:
        return (
            f'<section id="{anchor}"><h{level}><a class="toc-backref" href="#id3" role="doc-backlink">{text}</a>'
            f'<a class="headerlink" href="#{anchor}" title="Link to this heading">&#xf0c1;</a></h{level}>\n'
        )

    html = f"""<!DOCTYPE html><html><head><title>{title} &mdash; Invented documentation</title></head><body>
<main>
{heading(1, title, "gizmo-user-protocol")}<p>The gizmo protocol joins a front-end to a back-end.{quirk}</p>
{heading(2, "Message Specification", "message-specification")}<p>A message has a header and a payload.</p>
{heading(3, "Header", "header")}<p>The header holds a request, flags and a size.</p>
</section></section>
{heading(2, "Communication", "communication")}<p>The quokka channel is half duplex.</p>
</section></section>
</main></body></html>
"""
    return html.encode("utf-8")

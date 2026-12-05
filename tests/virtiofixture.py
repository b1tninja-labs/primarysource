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


def listing(*lines: str) -> str:
    """A `lstlisting` div: one span per line, spaces as non-breaking spaces, `<br />` and a source newline between."""
    body = ""
    for number, line in enumerate(lines, start=1):
        label = f'<span class="label"><a \n id="x1-{number}r{number}"></a></span>'
        run = f'<span \nclass="pcrr8t-x-x-80">{line.replace(" ", chr(0xA0))}</span>'
        body += f"{label}{run}<br /> \n"
    return f'<div class="lstlisting" id="listing-1">{body}</div>\n'


def oasis_page(
    *,
    title: str = "Invented Gadget Bus (GADGET) Version 7.2",
    quirk: str = "",
    beacon: bool = False,
) -> bytes:
    """A TeX4ht page: chapters 1 and 2 with numbered sections, a listing and an appendix."""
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
<h2 class="appendixHead"><span class="titlemark">Appendix&nbsp;A</span>. <a \n id="x1-80001A"></a>gadget.h</h2>
<p class="noindent">The header lives elsewhere.</p>
</body></html> \n"""
    if beacon:
        html = html.replace("</body>", BEACON + "</body>")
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

"""The UEFI Forum's HTML editions: an invented site in the publisher's Sphinx shape, and no corpus anywhere."""

from __future__ import annotations

import email.message
import hashlib
import io
import json
import urllib.request
import urllib.response
from pathlib import Path

import pytest

from primarysource import cli, registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.uefi import library, sync
from primarysource.uefi.book import Page, build, pages
from primarysource.uefi.catalogue import LISTING, ROBOTS, parse_listing, terms_note, version_order

UEFI = "https://uefi.org/specs/UEFI/9.9/"
PI = "https://uefi.org/specs/PI/3.4/"
PI_NEXT = "https://uefi.org/specs/PI/3.5/"

LISTING_HTML = f"""
<h4>CONTRIBUTORS</h4><ul><li>Some Working Group Version 1</li></ul>
<h2>ACCESS TO THE SPECIFICATIONS</h2>
<p>These specifications are invented and are to read only.</p>
<p>No licence is granted by this invented page.</p>
<h4>ACPI Specification</h4>
<ul><li><a href="/files/acpi_7.pdf">ACPI Specification Version 7.0 (released June 2031)</a>
(<a href="/files/acpi_7.pdf">PDF</a>) (<a href="https://uefi.org/specs/ACPI/7.0/">HTML</a>)</li>
<li><a href="/files/acpi_6.pdf">ACPI Specification Version 6.9 (released January 2030)</a></li></ul>
<h4><strong>UEFI Specification</strong></h4>
<ul><li><a href="/files/spec_9_9.pdf">UEFI Specification Version 9.9 (released May 2030)</a>
(<a href="/files/spec_9_9.pdf">PDF</a>) (<a href="{UEFI}">HTML</a>)</li></ul>
<p>Previous Versions of the UEFI Specification:</p>
<ul><li>UEFI Specification Version 9.8 Errata A (August 2029) (<a href="/files/a.pdf">PDF</a>)
(<a href="https://uefi.org/specs/UEFI/9.8_A/">HTML</a>)</li>
<li><a href="/files/old.pdf">UEFI Specification Version 9.0 (released January 2020)</a></li>
<li>UEFI Specification Version 9.0 Related Links</li></ul>
<h4>UEFI Shell Specification</h4>
<ul><li><a href="/files/shell.pdf">UEFI Shell Specification Version 2.2</a></li></ul>
<h4><strong>UEFI Platform Initialization Specification</strong></h4>
<ul><li><a href="/node/1">UEFI Platform Initialization Specification Version 3.5</a> (released July 2031)
(<a href="{PI_NEXT}">HTML</a>)</li></ul>
<p>Previous Versions of the UEFI PI Specification:</p>
<ul><li><a href="/node/2">UEFI Platform Initialization Specification Version 3.4</a>
(<a href="{PI}">HTML</a>)</li></ul>
"""

ROBOTS_TXT = "User-agent: *\nDisallow: /specs/UEFI/9.9/Private/\n"


def _shell(body: str, toc: str = "") -> str:
    return (
        '<html><head><title>x</title></head><body class="wy-body-for-nav">'
        f'<nav class="wy-nav-side"><div class="wy-menu">{toc}</div></nav>'
        f'<div role="main" class="document"><div itemprop="articleBody">{body}</div></div></body></html>'
    )


def _toc(*links: tuple[str, str]) -> str:
    return (
        "<ul>"
        + "".join(f'<li class="toctree-l1"><a class="reference internal" href="{h}">{t}</a></li>' for h, t in links)
        + "</ul>"
    )


UEFI_INDEX = _shell(
    '<section id="uefi-spec"><h1>Invented UEFI 9.9</h1><p>A front page.</p></section>',
    _toc(
        ("01_Gaskets.html", "1. Gaskets"),
        ("Apx_A_Tables.html", "A. Tables"),
        ("../../../evil/Leak.html", "Leak"),
        ("Private/Secret.html", "Secret"),
    ),
)
UEFI_CH1 = _shell(
    '<section id="gaskets"><h1><span class="section-number">1. </span>Gaskets</h1><p>Intro text.</p>'
    '<section id="gasket-header"><span id="id1"></span><h2><span class="section-number">1.1. </span>Gasket Header'
    '<a class="headerlink" href="#gasket-header"></a></h2>'
    "<p>A gasket header is eight bytes.</p>"
    '<div class="highlight-default"><div class="highlight"><pre><span class="n">typedef</span> struct {\n'
    "  UINT32   Length;\n  UINT8    Kind;\n} GASKET_HEADER;\n</pre></div></div>"
    '<table class="docutils" id="gasket-kinds"><caption><span class="caption-number">Table 1.1 </span>'
    '<span class="caption-text">Gasket Kinds</span></caption><tbody>'
    "<tr><td><p>Kind</p></td><td><p>Value</p></td></tr>"
    "<tr><td><p>Sprocket</p></td><td><p>0x2A</p></td></tr></tbody></table>"
    "<p>After the table.</p></section></section>"
)
UEFI_APX = _shell(
    '<section id="tables"><h1><span class="section-number">A. </span>Tables</h1><p>Appendix text.</p></section>'
)


class Site:
    """The invented host: pages by URL, a request count, and a list of what was asked for."""

    def __init__(self, extra: dict[str, bytes] | None = None) -> None:
        self.pages: dict[str, bytes] = {
            ROBOTS: ROBOTS_TXT.encode(),
            LISTING: LISTING_HTML.encode(),
            UEFI: UEFI_INDEX.encode(),
            UEFI + "01_Gaskets.html": UEFI_CH1.encode(),
            UEFI + "Apx_A_Tables.html": UEFI_APX.encode(),
        }
        self.pages.update(extra or {})
        self.asked: list[str] = []

    def transport(self) -> Transport:
        def get(url: str, _limit: int) -> bytes:
            self.asked.append(url)
            if url not in self.pages:
                raise LibError(f"{url}: HTTP 404", "")
            return self.pages[url]

        return get


def _sync(home: Path, site: Site, only: tuple[str, ...] = ("uefi-9.9",)) -> list[sync.SyncResult]:
    return sync.sync_editions(home, only, transport=site.transport())


def test_the_listing_gives_every_document_with_status_successor_and_html() -> None:
    found = {item.id: item for item in parse_listing(LISTING_HTML)}
    assert sorted(found) == [
        "acpi-6.9",
        "acpi-7.0",
        "pi-3.4",
        "pi-3.5",
        "shell-2.2",
        "uefi-9.0",
        "uefi-9.8-a",
        "uefi-9.9",
    ]
    uefi = found["uefi-9.9"]
    assert (uefi.current, uefi.date, uefi.url, uefi.html) == (True, "May 2030", UEFI, True)
    assert (found["uefi-9.8-a"].current, found["uefi-9.8-a"].superseded_by) == (False, "uefi-9.9")
    assert found["uefi-9.0"].superseded_by == "uefi-9.8-a" and not found["uefi-9.0"].html
    assert found["acpi-6.9"].superseded_by == "acpi-7.0" and found["acpi-7.0"].status == "current"
    assert found["pi-3.5"].current and found["pi-3.4"].status == "superseded by pi-3.5"
    assert found["shell-2.2"].current and not found["shell-2.2"].html
    assert found["shell-2.2"].pdf == "https://uefi.org/files/shell.pdf"
    assert version_order("9.10") > version_order("9.9") and version_order("9.9", "A") > version_order("9.9")
    assert sync.default_editions(list(found.values())) == ["acpi-7.0", "uefi-9.9", "pi-3.5"]
    with pytest.raises(LibError, match="lists no editions"):
        parse_listing("<p>nothing</p>")


def test_the_access_terms_are_recorded_with_the_catalogue(tmp_path: Path) -> None:
    assert terms_note(LISTING_HTML).startswith("These specifications are invented")
    sync.fetch_catalog(tmp_path, transport=Site().transport())
    _, record = sync.read_catalog(tmp_path)
    assert "to read only" in str(record["terms"]) and "never redistributed" in str(record["licence"])
    assert record["sha256"] == hashlib.sha256(LISTING_HTML.encode()).hexdigest()


def test_the_pages_of_an_edition_are_only_its_own_html() -> None:
    found, names = pages(UEFI_INDEX, UEFI, "uefi-9.9", "UEFI", "Invented UEFI 9.9")
    assert [item.path for item in found] == [
        "index.html",
        "01_Gaskets.html",
        "Apx_A_Tables.html",
        "Private/Secret.html",
    ]
    assert set(names) == {"uefi-9.9"}


def test_a_page_robots_txt_disallows_is_never_requested(tmp_path: Path) -> None:
    site = Site()
    results = _sync(tmp_path, site)
    assert not any("Private" in url for url in site.asked)
    assert site.asked[0] == LISTING or ROBOTS in site.asked[:2]
    manifest = json.loads((tmp_path / "pages" / "uefi-9.9" / "manifest.json").read_text(encoding="utf-8"))
    assert [row["path"] for row in manifest["failed"]] == ["Private/Secret.html"]
    assert "disallows" in manifest["failed"][0]["error"]
    assert "missing page Private/Secret.html" in results[0].note


@pytest.mark.parametrize(
    ("robots", "allowed"),
    [
        ("User-agent: *\nDisallow: /one/\n\nUser-agent: *\nDisallow: /specs/UEFI/\n", False),
        (
            "User-agent: primarysource-importer\nDisallow: /one/\n\n"
            "User-agent: primarysource-importer\nDisallow: /specs/UEFI/\n",
            False,
        ),
        ("User-agent: *\nAllow: /specs/\nDisallow: /specs/UEFI/\n", False),
        ("User-agent: *\nDisallow: /specs/\nAllow: /specs/UEFI/\n", True),
        ("User-agent: *\nDisallow: /specs/*/9.9/\n", False),
    ],
)
def test_robots_groups_are_combined_and_the_longest_rule_wins(robots: str, allowed: bool) -> None:
    site = Site({ROBOTS: robots.encode()})
    gate = sync.Gate(sync._fetcher(site.transport()))
    if allowed:
        assert gate.get(UEFI, 1 << 20) == UEFI_INDEX.encode()
        assert site.asked == [ROBOTS, UEFI]
    else:
        with pytest.raises(LibError, match="robots.txt disallows"):
            gate.get(UEFI, 1 << 20)
        assert site.asked == [ROBOTS]


def test_a_redirect_to_a_path_robots_txt_disallows_is_not_requested(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def answer(_handler: object, request: urllib.request.Request) -> urllib.response.addinfourl:
        seen.append(request.full_url)
        headers = email.message.Message()
        if request.full_url == UEFI:
            headers["Location"] = "/shut/a.html"
        robots = b"User-agent: *\nDisallow: /shut/\n"
        reply = urllib.response.addinfourl(io.BytesIO(robots), headers, request.full_url, 200)
        if request.full_url == UEFI:
            reply.code = 302
        reply.msg = "invented"  # type: ignore[attr-defined]
        return reply

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", answer)
    monkeypatch.setattr("time.sleep", lambda _: None)
    with pytest.raises(LibError, match="robots.txt disallows .*/shut/a.html"):
        sync.Gate(sync._fetcher(None)).get(UEFI, 1 << 20)
    assert seen == [ROBOTS, UEFI]


def test_pages_are_kept_as_published_with_their_digests(tmp_path: Path) -> None:
    _sync(tmp_path, Site())
    folder = tmp_path / "pages" / "uefi-9.9"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"] == UEFI and manifest["version"] == "9.9" and manifest["date"] == "May 2030"
    rows = {row["path"]: row for row in manifest["pages"]}
    assert rows["01_Gaskets.html"]["sha256"] == hashlib.sha256(UEFI_CH1.encode()).hexdigest()
    assert (folder / "01_Gaskets.html").read_bytes() == UEFI_CH1.encode()
    assert rows["01_Gaskets.html"]["url"] == UEFI + "01_Gaskets.html"


def test_a_section_is_read_by_its_printed_number_with_the_structure_and_table_whole(tmp_path: Path) -> None:
    _sync(tmp_path, Site())
    library.build_index(tmp_path)
    text = library.read("uefi:uefi-9.9§1.1", home=tmp_path)
    assert "A gasket header is eight bytes." in text
    assert "```\ntypedef struct {\n  UINT32   Length;\n  UINT8    Kind;\n} GASKET_HEADER;\n```" in text
    assert text.index("Table 1.1 Gasket Kinds") < text.index("| Sprocket | 0x2A |")
    url = "https://uefi.org/specs/UEFI/9.9/01_Gaskets.html#gasket-header"
    assert f"cite: UEFI Specification 9.9, §1.1 Gasket Header <{url}>" in text
    assert "A. Tables" not in text
    assert "Appendix text." in library.read("uefi-9.9§A", home=tmp_path)
    assert "  1.1  Gasket Header  uefi:uefi-9.9§1.1" in library.outline("uefi-9.9", home=tmp_path)


def test_a_paragraph_that_starts_with_a_hash_stays_and_powers_keep_their_position() -> None:
    html = _shell(
        '<section id="opcodes"><h1><span class="section-number">2. </span>Opcodes</h1>'
        "<p># Pop two invented values.</p><p>A sprocket holds 2<sup>10</sup> teeth on I<sup>2</sup>C.</p>"
        '<table id="sizes"><caption><span class="caption-number">Table 2.1 </span>'
        '<span class="caption-text">Sizes up to 2<sup>10</sup></span></caption>'
        "<tbody><tr><td><p>Kilo</p></td><td><p>10<sup>3</sup></p></td></tr></tbody></table></section>"
    )
    built = build([(Page("02.html", UEFI + "02.html", "uefi-9.9"), html)])
    units = built.sections[0]["units"]
    assert isinstance(units, list)
    assert units[:2] == ["# Pop two invented values.", "A sprocket holds 2^10 teeth on I2C."]
    assert units[2] == "Table 2.1 Sizes up to 2^10"  # the caption still goes in front of its table
    assert "| Kilo | 10^3 |" in units[3]
    assert built.anchors["sizes"] == {"section": "2", "unit": 3}


def test_a_table_is_found_by_its_html_anchor_and_cited_alone(tmp_path: Path) -> None:
    _sync(tmp_path, Site())
    read = library.read("uefi-9.9#gasket-kinds", home=tmp_path)
    assert read.startswith("Table 1.1 Gasket Kinds")
    cited = library.cite("uefi-9.9#gasket-kinds", home=tmp_path)
    assert cited.startswith("uefi:uefi-9.9§1.1¶3")
    assert "¶3" in cited
    assert library.read("uefi-9.9#gasket-header", home=tmp_path).startswith("A gasket header")
    with pytest.raises(LibError, match="no anchor #nope"):
        library.read("uefi-9.9#nope", home=tmp_path)


def test_search_finds_a_section_and_an_unknown_section_names_the_known_ones(tmp_path: Path) -> None:
    _sync(tmp_path, Site())
    library.build_index(tmp_path)
    found = library.search("sprocket", home=tmp_path)
    assert found.startswith("uefi:uefi-9.9§1.1  Gasket Header")
    assert library.search("zzzz", home=tmp_path).startswith("no matches")
    with pytest.raises(LibError, match="no section 7.7"):
        library.read("uefi-9.9§7.7", home=tmp_path)
    with pytest.raises(LibError, match="is not imported"):
        library.read("uefi-1.0§1", home=tmp_path)


def test_the_contents_tree_in_a_page_body_is_not_the_text_of_a_section(tmp_path: Path) -> None:
    tree = (
        '<div class="toctree-wrapper compound"><ul>'
        '<li class="toctree-l1"><a class="reference internal" href="01_Gaskets.html">1. Gaskets</a>'
        '<ul><li class="toctree-l2"><a href="01_Gaskets.html#gasket-header">1.1. Flange list entry</a></li></ul></li>'
        '<li class="toctree-l1"><a class="reference internal" href="Apx_A_Tables.html">A. Tables</a></li>'
        "</ul></div>"
    )
    index = _shell(f'<section id="uefi-spec"><h1>Invented UEFI 9.9</h1><p>A front page.</p>{tree}</section>')
    _sync(tmp_path, Site({UEFI: index.encode()}))
    library.build_index(tmp_path)
    assert library.search("flange", home=tmp_path).startswith("no matches")
    assert "Appendix text." in library.read("uefi-9.9§A", home=tmp_path)  # the tree still names the pages


def test_a_heading_with_no_text_names_its_subsections(tmp_path: Path) -> None:
    _sync(tmp_path, Site())
    folder = tmp_path / "extracted"
    loaded = json.loads((folder / "uefi-9.9.json").read_text(encoding="utf-8"))
    loaded["sections"][1]["units"] = []
    (folder / "uefi-9.9.json").write_text(json.dumps(loaded), encoding="utf-8")
    with pytest.raises(LibError) as parent:
        library.read("uefi-9.9§1", home=tmp_path)
    assert parent.value.hint == "read a subsection: uefi:uefi-9.9§1.1"
    with pytest.raises(LibError) as cited:
        library.cite("uefi-9.9§1", home=tmp_path)
    assert cited.value.message == parent.value.message and cited.value.hint == parent.value.hint
    assert "e3b0c44298fc1c14" not in cited.value.as_text()


def test_a_second_sync_asks_for_nothing_and_index_needs_no_network(tmp_path: Path) -> None:
    site = Site()
    _sync(tmp_path, site)
    asked = len(site.asked)
    _sync(tmp_path, site)
    assert [url for url in site.asked[asked:] if url.startswith(UEFI)] == []
    rows = sync.extract(tmp_path)
    assert [(row.doc, row.sections) for row in rows] == [("uefi-9.9", 4)]
    assert library.build_index(tmp_path) == 4


def test_a_page_that_changed_on_disk_is_fetched_again(tmp_path: Path) -> None:
    site = Site()
    _sync(tmp_path, site)
    (tmp_path / "pages" / "uefi-9.9" / "01_Gaskets.html").write_bytes(b"torn")
    before = len(site.asked)
    _sync(tmp_path, site)
    assert UEFI + "01_Gaskets.html" in site.asked[before:]
    assert (tmp_path / "pages" / "uefi-9.9" / "01_Gaskets.html").read_bytes() == UEFI_CH1.encode()


def test_a_missing_page_is_reported_and_the_read_says_it_is_partial(tmp_path: Path) -> None:
    site = Site()
    del site.pages[UEFI + "Apx_A_Tables.html"]
    results = _sync(tmp_path, site)
    assert "missing page Apx_A_Tables.html" in results[0].note
    assert "partial: pages not fetched: Apx_A_Tables.html, Private/Secret.html" in library.read(
        "uefi-9.9§1.1", home=tmp_path
    )


def test_a_pi_volume_is_its_own_document_and_a_later_edition_is_named(tmp_path: Path) -> None:
    index = _shell(
        '<section id="v"><h1>Version 3.4</h1><p><strong>September, 2031</strong></p></section>',
        _toc(
            ("Frontmatter/V1_Frontmatter.html", "Volume I: Invented Core"),
            ("V1_Intro.html", "1. Introduction"),
            ("Frontmatter/V2_Frontmatter.html", "Volume II: Invented Drivers"),
            ("V2_Intro.html", "1. Introduction"),
        ),
    )
    chapter = _shell(
        '<section id="intro"><h1><span class="section-number">1. </span>Introduction</h1>'
        "<p>Volume text.</p></section>"
    )
    front = _shell('<section id="front"><h1>Volume front</h1><p>Front text.</p></section>')
    extra = {
        PI: index.encode(),
        PI + "V1_Intro.html": chapter.encode(),
        PI + "V2_Intro.html": chapter.replace(b"Volume text.".decode(), "Second volume text.").encode(),
        PI + "Frontmatter/V1_Frontmatter.html": front.encode(),
        PI + "Frontmatter/V2_Frontmatter.html": front.encode(),
    }
    site = Site(extra)
    rows = _sync(tmp_path, site, ("pi-3.4",))
    assert [(row.doc, row.sections) for row in rows] == [("pi-3.4", 1), ("pi-3.4-vol1", 2), ("pi-3.4-vol2", 2)]
    library.build_index(tmp_path)
    second = library.read("uefi:pi-3.4-vol2§1", home=tmp_path)
    assert "Second volume text." in second
    assert "Invented Drivers" in second
    assert "warning: this edition is not current; current text: uefi:pi-3.5 (not imported)" in second
    listing = library.docs(tmp_path)
    assert "uefi:pi-3.5  3.5  July 2031  current  not imported" in listing
    assert "uefi:pi-3.4  3.4  September 2031  superseded by pi-3.5  imported" in listing
    assert "uefi:shell-2.2  2.2  -  current  pdf only, not imported" in listing
    assert "  uefi:pi-3.4-vol1" in listing
    assert "warning" not in library.read("uefi:uefi-9.9§1", home=_with_uefi(tmp_path, site))


def _with_uefi(home: Path, site: Site) -> Path:
    _sync(home, site)
    return home


def test_the_ref_grammar_takes_sections_anchors_and_paragraphs() -> None:
    ref = library.parse_ref("uefi:uefi-2.11§3.5.1.1¶2")
    assert (ref.doc, ref.section, ref.para) == ("uefi-2.11", "3.5.1.1", 2)
    ref = library.parse_ref("pi-1.9-vol3#table-3-2")
    assert (ref.doc, ref.anchor) == ("pi-1.9-vol3", "table-3-2")
    assert library.parse_ref("uefi-2.11¶5").para == 5
    with pytest.raises(LibError, match="not a uefi ref"):
        library.parse_ref("§3.5")
    with pytest.raises(LibError):
        library.parse_ref("uefi-2.11:3-9")


def test_the_collection_is_registered_with_its_prefix_and_five_tools() -> None:
    found = registry.load("uefi")
    assert (found.name, found.prefix) == ("uefi", "uefi_")
    pytest.importorskip("mcp")
    import anyio
    from mcp import Client

    from primarysource.uefi.server import server

    async def names() -> list[str]:
        async with Client(server) as client:
            return sorted(tool.name for tool in (await client.list_tools()).tools)

    assert anyio.run(names) == ["uefi_cite", "uefi_docs", "uefi_outline", "uefi_read", "uefi_search"]


def test_the_cli_reports_a_missing_corpus_with_its_remedy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_UEFI_HOME", str(tmp_path / "none"))
    assert cli.main(["uefi", "read", "uefi-2.11§3"]) == 1
    err = capsys.readouterr().err
    assert "error: uefi-2.11 is not imported" in err and "action: primarysource uefi sync" in err


def test_the_gate_waits_the_crawl_delay_of_robots_txt_and_refuses_one_over_the_cap() -> None:
    now, slept = [0.0], []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    def gate(site: Site) -> sync.Gate:
        return sync.Gate(
            Fetcher(
                sync.HOSTS, site.transport(), min_interval=0, clock=lambda: now[0], sleep=sleep, collection="uefi"
            )
        )

    slow = Site({ROBOTS: b"User-agent: *\nCrawl-delay: 20\n"})
    paced = gate(slow)
    paced.get(UEFI, 1 << 20)
    paced.get(UEFI + "01_Gaskets.html", 1 << 20)
    assert slept == [20, 20]
    endless = Site({ROBOTS: b"User-agent: *\nCrawl-delay: 3600\n"})
    with pytest.raises(LibError, match="asks for 3600 seconds"):
        gate(endless).get(UEFI, 1 << 20)
    assert endless.asked == [ROBOTS] and slept == [20, 20]


def test_the_gate_waits_the_crawl_delay_before_following_a_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    now, slept = [0.0], []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    def answer(_handler: object, request: urllib.request.Request) -> urllib.response.addinfourl:
        headers = email.message.Message()
        if request.full_url == UEFI:
            headers["Location"] = "moved.html"
        body = b"User-agent: *\nCrawl-delay: 20\n"
        reply = urllib.response.addinfourl(io.BytesIO(body), headers, request.full_url, 200)
        if request.full_url == UEFI:
            reply.code = 302
        reply.msg = "invented"  # type: ignore[attr-defined]
        return reply

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", answer)
    fetcher = Fetcher(sync.HOSTS, min_interval=0, clock=lambda: now[0], sleep=sleep, collection="uefi")
    sync.Gate(fetcher).get(UEFI, 1 << 20)
    assert slept == [20, 20]

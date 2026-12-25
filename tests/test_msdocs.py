"""The msdocs collection, with invented pages and an invented Word file: no Microsoft text is in the tree."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from primarysource import registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.msdocs import autofetch, catalogue, extract, importer, library, pdbrs_pages, store
from primarysource.msdocs.cli import main

PAGE = """---
title: Invented Format - Win32 apps | Microsoft Learn
canonicalUrl: https://learn.microsoft.com/en-us/invented/format
ms.date: 2026-01-02T00:00:00.0000000Z
updated_at: 2026-01-03T05:00:00.0000000Z
---
# Invented Format - Win32 apps | Microsoft Learn

Opening words about the quokka layout.

## Header Fields

The header holds a zebra count.

### Alignment Rules

| Offset | Field |
| --- | --- |
| 0 | IMAGE\\_ZEBRA\\_COUNT |

```
# not a heading
struct Quokka { int a; };
```

## Appendix A: Hashing Procedure

Hash the wombat bytes.

## Appendix B: Other

Nothing of note.
"""

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _p(text: str, style: str = "", numbered: bool = False) -> str:
    props = (f'<w:pStyle w:val="{style}"/>' if style else "") + ("<w:numPr/>" if numbered else "")
    return f"<w:p><w:pPr>{props}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>"


def _table(*rows: tuple[str, str]) -> str:
    cells = "".join(
        "<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in row) + "</w:tr>"
        for row in rows
    )
    return f"<w:tbl>{cells}</w:tbl>"


def _docx(extra_body: str = "") -> bytes:
    body = (
        _p("Invented Signature Format", "Title")
        + _p("Version 2.5 \u2013 March 21, 2008", "Version")
        + _p("Abstract", "Procedure")
        + _p("Plover signing in brief.", "BodyText")
        + _p("Contents", "Contents")
        + _p("Intro4", "TOC1")
        + _p("Overview", "Heading1")
        + _p("A line of prose.", "BodyText")
        + _p("Thing ::= SEQUENCE {", "PlainText")
        + _p("    field INTEGER }", "PlainText")
        + _p("version", "DT")
        + _p("Must be one.", "DL")
        + _p("Sub part", "Heading2")
        + "<w:p><w:r><w:t>1.</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>Load the header.</w:t></w:r></w:p>"
        + _p("A bullet", "BulletList")
        + _table(("Value", "Name"), ("0x0100", "REV_ONE"))
        + extra_body
    )
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", xml)
    return out.getvalue()


class Site:
    """A transport that serves what was put in `pages` and records what was asked."""

    def __init__(self, pages: dict[str, bytes]) -> None:
        self.pages = pages
        self.asked: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.asked.append(url)
        if url not in self.pages:
            raise LibError(f"{url}: HTTP 404", "")
        return self.pages[url]


def _entry(doc: str = "invented", kind: str = catalogue.LEARN) -> catalogue.Entry:
    url = "https://learn.microsoft.com/en-us/invented/format"
    if kind == catalogue.DOCX:
        url = "https://download.microsoft.com/download/x/Invented.docx"
    return catalogue.Entry(
        doc, "Invented Format", url, kind, "pe", "current" if kind == catalogue.LEARN else "historical", "old"
    )


def _fetch(home: Path, entries: list[catalogue.Entry], site: Site, **kw: object) -> list[importer.Outcome]:
    fetcher = Fetcher(catalogue.HOSTS, site, min_interval=0, collection="msdocs")
    return importer.fetch(
        home,
        entries,
        fetcher,
        now=lambda: datetime(2026, 12, 4, tzinfo=UTC),
        **kw,  # type: ignore[arg-type]
    )


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    h = tmp_path / "msdocs"
    monkeypatch.setenv("PRIMARYSOURCE_MSDOCS_HOME", str(h))
    monkeypatch.setenv(catalogue.TERMS.variable, "1")  # the tests fetch invented pages; no real owner's assertion
    monkeypatch.setattr(autofetch, "ENABLED", False)  # a test reaches no network unless it turns this on
    return h


def _loaded(home: Path) -> Site:
    learn, docx = _entry(), _entry("invented-docx", catalogue.DOCX)
    site = Site({learn.url: PAGE.encode(), docx.url: _docx()})
    outcomes = _fetch(home, [learn, docx], site)
    assert [o.status for o in outcomes] == ["imported", "imported"]
    return site


def test_a_learn_page_becomes_sections_named_by_learns_anchor_slugs() -> None:
    found = extract.convert_learn(PAGE.encode())
    ids = [t.id for t in found.topics]
    assert ids == [
        "invented-format---win32-apps",
        "header-fields",
        "alignment-rules",
        "appendix-a-hashing-procedure",
        "appendix-b-other",
    ]
    assert found.title == "Invented Format - Win32 apps"
    assert found.meta["ms.date"].startswith("2026-01-02") and "canonicalUrl" in found.meta
    # a section's own blocks stop at the next heading of any level; a `#` inside a fence is not a heading
    alignment = next(t for t in found.topics if t.id == "alignment-rules")
    assert alignment.blocks[0] == "### Alignment Rules"
    assert any("# not a heading" in b for b in alignment.blocks) and len(alignment.blocks) == 3
    assert "IMAGE_ZEBRA_COUNT" in alignment.blocks[1]  # markdown escapes of underscores are undone


def test_a_word_document_keeps_headings_code_terms_lists_and_tables() -> None:
    found = extract.convert_docx(_docx())
    ids = [t.id for t in found.topics]
    assert ids == ["front", "abstract", "overview", "sub-part"]
    assert found.meta == {"version": "2.5", "date": "2008-03-21"}
    overview = found.topics[2].blocks
    assert "```\nThing ::= SEQUENCE {\n    field INTEGER }\n```" in overview  # code is one fenced block
    assert "version: Must be one." in overview
    sub = found.topics[3].blocks
    assert "1. Load the header." in sub and "- A bullet" in sub
    assert any(b.startswith("| Value | Name |") and "| 0x0100 | REV_ONE |" in b for b in sub)
    assert not any("Intro4" in b for t in found.topics for b in t.blocks)  # the table of contents is dropped


def test_a_file_that_is_not_a_word_document_is_refused_with_a_remedy() -> None:
    with pytest.raises(LibError, match="not a Word document"):
        extract.convert_docx(b"PK nothing")


def test_fetch_stores_pins_records_dates_and_indexes(home: Path) -> None:
    site = _loaded(home)
    assert site.asked == [_entry().url, _entry("invented-docx", catalogue.DOCX).url]
    record = store.read_record(home)["documents"]
    one = record["invented"]
    assert (one["date"], one["date_source"], one["retrieved"], one["status"]) == (
        "2026-01-02",
        "ms.date",
        "2026-12-04",
        "current",
    )
    assert len(one["sha256"]) == 64 and one["canonical"].endswith("/invented/format")
    two = record["invented-docx"]
    assert (two["date"], two["version"], two["status"]) == ("2008-03-21", "2.5", "historical")
    assert (home / "raw" / "invented.md").is_file() and (home / "raw" / "invented-docx.docx").is_file()
    assert (home / "index.sqlite").is_file()


def test_a_second_fetch_asks_for_nothing_and_a_changed_page_is_refused_until_repinned(home: Path) -> None:
    site = _loaded(home)
    site.asked.clear()
    assert _fetch(home, [_entry()], site)[0].status == "unchanged" and not site.asked
    site.pages[_entry().url] = PAGE.replace("zebra", "okapi").encode()
    again = _fetch(home, [_entry()], site, force=True)[0]
    assert again.status == "changed" and "--repin" in again.note
    assert "zebra" in "\n".join(b for t in store.load_topics(home, "invented") for b in t.blocks)
    assert _fetch(home, [_entry()], site, force=True, repin=True)[0].status == "imported"
    assert "okapi" in "\n".join(b for t in store.load_topics(home, "invented") for b in t.blocks)


def test_one_failure_is_reported_and_the_rest_go_on(home: Path) -> None:
    good, missing = _entry(), _entry("gone")
    missing = catalogue.Entry(
        "gone", "Gone", "https://learn.microsoft.com/en-us/gone", catalogue.LEARN, "pe", "current"
    )
    outcomes = _fetch(home, [missing, good], Site({good.url: PAGE.encode()}))
    assert [o.status for o in outcomes] == ["failed", "imported"]


def test_only_the_catalogued_hosts_may_be_asked(home: Path) -> None:
    fetcher = Fetcher(catalogue.HOSTS, Site({}), min_interval=0, collection="msdocs")
    with pytest.raises(LibError, match="refusing to fetch"):
        fetcher.get("https://example.org/pe-format", 10)


def test_a_section_reads_with_what_is_nested_under_it_and_a_unique_beginning_names_it(home: Path) -> None:
    _loaded(home)
    whole = library.read("msdocs:invented§header-fields")
    assert "zebra count" in whole and "Quokka" in whole and "Hash the wombat" not in whole
    assert "Hash the wombat bytes." in library.read("msdocs:invented§appendix-a")
    with pytest.raises(LibError, match="matches several sections"):
        library.read("msdocs:invented§appendix")
    with pytest.raises(LibError, match="has no section"):
        library.read("msdocs:invented§nonesuch")


def test_paging_by_block_and_cite_carry_the_date_the_address_and_a_span_hash(home: Path) -> None:
    _loaded(home)
    first = library.read("msdocs:invented§header-fields", max_tokens=20)
    assert "next: msdocs:invented§header-fields¶" in first
    cite = library.cite("msdocs:invented§appendix-a-hashing-procedure¶2")
    assert "Hash the wombat bytes." not in cite  # cite gives the string and the hash, not the text
    assert (
        "ms.date 2026-01-02; retrieved 2026-12-04" in cite
        and "https://learn.microsoft.com/en-us/invented/format" in cite
    )
    assert "span: sha256:" in cite and "§Appendix A: Hashing Procedure ¶2" in cite


def test_search_outline_and_the_historical_warning(home: Path) -> None:
    _loaded(home)
    hits = library.search("wombat")
    assert hits.startswith("msdocs:invented§appendix-a-hashing-procedure")
    assert "msdocs:invented-docx§" in library.search("plover") and "[historical]" in library.search("plover")
    assert "no matches" in library.search("zzzz", doc="invented")
    out = library.outline("invented-docx")
    assert (
        "  Sub part  msdocs:invented-docx§sub-part" in out
        and "warning: msdocs:invented-docx is historical: old" in out
    )


def test_info_lists_date_and_status_and_what_was_not_found(home: Path) -> None:
    _loaded(home)
    one = library.info("invented-docx")
    assert "status: historical" in one and "date: v2.5, 2008-03-21" in one and "terms: " in one
    everything = library.info()
    assert "msdocs:pe-format" in everything and "not imported" in everything
    assert "CHPE" in everything and "not found" in everything


def test_the_shipped_catalogue_is_what_the_task_names() -> None:
    ids = {e.id for e in catalogue.ENTRIES}
    assert {"pe-format", "authenticode-pe", "arm64ec", "arm64ec-abi", "arm64x-pe", "arm64x-build"} <= ids
    assert all(
        e.url.startswith(
            (
                "https://learn.microsoft.com/",
                "https://download.microsoft.com/",
                "https://raw.githubusercontent.com/microsoft/",
            )
        )
        for e in catalogue.ENTRIES
    )
    assert len(ids) == len(catalogue.ENTRIES)
    assert catalogue.find("authenticode-pe") is not None and catalogue.find("authenticode-pe").kind == catalogue.DOCX  # type: ignore[union-attr]


def test_nothing_imported_is_an_error_that_names_the_command(home: Path) -> None:
    with pytest.raises(LibError) as err:
        library.read("msdocs:pe-format")
    assert "primarysource msdocs fetch" in err.value.as_text()


def test_reparse_converts_the_stored_files_with_no_request(home: Path) -> None:
    _loaded(home)
    # the catalogue entries are the real ones; point the record at one by id to reparse a stored page
    record = store.read_record(home)
    record["documents"]["arm64ec"] = record["documents"].pop("invented")
    store.write_record(home, record)
    (home / "raw" / "invented.md").rename(home / "raw" / "arm64ec.md")
    record["documents"].pop("invented-docx")
    store.write_record(home, record)
    done = importer.reparse(home)
    assert [(o.doc, o.status) for o in done] == [("arm64ec", "imported")]


def test_refs_parse_and_format() -> None:
    grammar = registry.load("msdocs").grammar
    ref = grammar.parse("msdocs:pe-format§appendix-a¶3")
    assert (ref.doc, ref.section, ref.para) == ("pe-format", "appendix-a", 3)
    assert grammar.parse("msdocs:pe-format¶5").para == 5
    with pytest.raises(LibError):
        grammar.parse("msdocs:")


def test_the_collection_is_registered() -> None:
    collection = registry.load("msdocs")
    assert collection.prefix == "msdocs_" and collection.unit.value == "block"
    assert "msdocs" in registry.available()


def test_the_mcp_tools_are_the_five_named_ones() -> None:
    pytest.importorskip("mcp")
    from primarysource.msdocs import server

    assert [t.__name__ for t in (server.read, server.search, server.outline, server.cite, server.info)] == [
        "read",
        "search",
        "outline",
        "cite",
        "info",
    ]


def test_the_command_line(home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    learn = _entry()
    site = Site({learn.url: PAGE.encode()})
    monkeypatch.setattr(catalogue, "ENTRIES", (learn,))
    monkeypatch.setattr(
        importer, "new_fetcher", lambda *a, **k: Fetcher(catalogue.HOSTS, site, min_interval=0, collection="msdocs")
    )
    assert main(["fetch", "--dry-run"]) == 0 and "would fetch 1 documents" in capsys.readouterr().out
    assert main(["fetch"]) == 0 and "imported  invented" in capsys.readouterr().out
    assert main(["search", "wombat"]) == 0 and "appendix-a" in capsys.readouterr().out
    assert main(["read", "msdocs:invented§appendix-a"]) == 0 and "Hash the wombat" in capsys.readouterr().out
    assert main(["fetch", "nonesuch"]) == 1 and "not a catalogued document" in capsys.readouterr().err
    assert main(["info"]) == 0 and "invented" in capsys.readouterr().out
    assert main(["index"]) == 0 and "indexed" in capsys.readouterr().out


def test_the_hyperv_and_pktmon_pages_are_catalogued_from_learn() -> None:
    wanted = {
        "hyperv-generation": "should-i-create-a-generation-1-or-2-virtual-machine-in-hyper-v",
        "pktmon-start": "windows-commands/pktmon-start",
        "pktmon-filter-add": "windows-commands/pktmon-filter-add",
        "pktmon-etl2pcap": "windows-commands/pktmon-etl2pcap",
    }
    for doc, tail in wanted.items():
        entry = catalogue.find(doc)
        assert entry is not None and entry.kind == catalogue.LEARN
        assert entry.url.startswith(catalogue.LEARN_BASE) and entry.url.endswith(tail)


MI_BASE = catalogue.LEARN_BASE + "windows/win32/api/mi/"
MI_CORE = {
    "nf-mi_application_initializev1": "nf-mi-mi_application_initializev1",
    "nf-mi_application_newsession": "nf-mi-mi_application_newsession",
    "nf-mi_session_getinstance": "nf-mi-mi_session_getinstance",
    "nf-mi_session_queryinstances": "nf-mi-mi_session_queryinstances",
    "nf-mi_session_invoke": "nf-mi-mi_session_invoke",
    "nf-mi_operation_getinstance": "nf-mi-mi_operation_getinstance",
    "nf-mi_instance_getelement": "nf-mi-mi_instance_getelement",
    "nf-mi_class_getelement": "nf-mi-mi_class_getelement",
    "ne-mi_result": "ne-mi-mi_result",
    "ne-mi_type": "ne-mi-mi_type",
    "ns-mi_value": "ns-mi-mi_value",
    "ns-mi_datetime": "ns-mi-mi_datetime",
    "ns-mi_sessionft": "ns-mi-mi_sessionft",
}
HYPERV_V2 = {
    "msvm-computersystem",
    "msvm-virtualsystemsettingdata",
    "msvm-virtualsystemmanagementservice",
    "msvm-securityservice",
    "msvm-securityservice-setkeyprotector",
    "msvm-securityservice-getkeyprotector",
    "msvm-securityservice-modifysecuritysettings",
    "msvm-securitysettingdata",
    "msvm-emulatedethernetportsettingdata",
    "msvm-syntheticethernetportsettingdata",
    "msvm-ethernetportallocationsettingdata",
    "msvm-virtualethernetswitch",
    "msvm-externalethernetport",
    "msvm-bootsourcesettingdata",
    "msvm-memorysettingdata",
    "msvm-processorsettingdata",
    "msvm-imagemanagementservice",
    "msvm-concretejob",
    "msvm-guestcommunicationservice",
    "hyperv-v2-querying-networking",
    "hyperv-v2-portal",
    "addkvpitems-msvm-virtualsystemmanagementservice",
}


def test_the_management_infrastructure_reference_is_catalogued_from_learn() -> None:
    for doc, tail in MI_CORE.items():
        entry = catalogue.find(doc)
        assert entry is not None and entry.kind == catalogue.LEARN and entry.family == "mi-api"
        assert entry.url == MI_BASE + tail
    header = catalogue.find("mi-header")
    assert header is not None and header.url == MI_BASE
    overview = catalogue.find("mi-overview")
    assert overview is not None and overview.url.endswith("/windows/win32/api/_wmi_v2/")
    by_kind = {k: sum(1 for e in catalogue.ENTRIES if e.id.startswith(k + "-mi_")) for k in ("nf", "ns", "ne", "nc")}
    # the floors are what was chosen on 2026-12-06: 166 functions, 51 structures, 11 enumerations, 1 callback
    assert by_kind["nf"] >= 166 and by_kind["ns"] >= 51 and by_kind["ne"] >= 11 and by_kind["nc"] >= 1
    guide = [e for e in catalogue.ENTRIES if e.family == "mi-guide"]
    assert len(guide) >= 14 and all("/previous-versions/windows/desktop/wmi_v2/" in e.url for e in guide)


def test_the_hyperv_v2_provider_pages_are_catalogued_from_learn() -> None:
    found = {e.id: e for e in catalogue.ENTRIES if e.family == "hyperv-wmi"}
    assert set(found) == HYPERV_V2
    for doc, entry in found.items():
        assert entry.url.startswith(catalogue.LEARN_BASE + "windows/win32/hyperv_v2/"), doc
    assert found["msvm-computersystem"].url.endswith("/hyperv_v2/msvm-computersystem")
    assert found["hyperv-v2-querying-networking"].url.endswith("/hyperv_v2/querying-networking-objects")


def test_the_hyperv_guest_channel_and_exfat_pages_are_catalogued_from_learn() -> None:
    wanted = {
        "hyperv-integration-service": (
            "hyperv-guest",
            "windows-server/virtualization/hyper-v/make-integration-service",
        ),
        "hyperv-enhanced-session": ("hyperv-guest", "windows-server/virtualization/hyper-v/enhanced-session-mode"),
        "exfat-specification": ("exfat", "windows/win32/fileio/exfat-specification"),
        "hyperv-set-vmbios": ("hyperv", "powershell/module/hyper-v/set-vmbios"),
        "msvm-guestcommunicationservice": ("hyperv-wmi", "windows/win32/hyperv_v2/msvm-guestcommunicationservice"),
    }
    for doc, (family, tail) in wanted.items():
        entry = catalogue.find(doc)
        assert entry is not None and entry.kind == catalogue.LEARN and entry.family == family, doc
        assert entry.url == catalogue.LEARN_BASE + tail, doc
    assert any("user-guide/make-integration-service" in m.finding for m in catalogue.NOT_FOUND)


def test_the_tpm_base_services_pages_are_catalogued_from_learn() -> None:
    found = {e.id: e for e in catalogue.ENTRIES if e.family == "tbs"}
    assert {"nf-tbs-tbsi_context_create", "nf-tbs-tbsip_submit_command", "ns-tbs-tbs_context_params2"} <= set(found)
    assert {"tbs-portal", "tbs-return-codes", "tbs-header"} <= set(found)
    assert found["nf-tbs-tbsip_submit_command"].url == (
        catalogue.LEARN_BASE + "windows/win32/api/tbs/nf-tbs-tbsip_submit_command"
    )
    assert all(e.url.startswith(catalogue.LEARN_BASE + "windows/win32/") for e in found.values())


def test_the_enrollment_pages_are_catalogued_from_learn() -> None:
    found = {e.id: e for e in catalogue.ENTRIES if e.family == "enroll"}
    assert {
        "adcs-ces",
        "adcs-cep-overview",
        "certreq",
        "nn-certenroll-ix509enrollment",
        "nn-certcli-icertrequest2",
    } <= set(found)
    assert found["certreq"].url.endswith("/windows-commands/certreq_1")
    assert found["nn-certcli-icertrequest2"].url == (
        catalogue.LEARN_BASE + "windows/win32/api/certcli/nn-certcli-icertrequest2"
    )
    assert len(found) == 29


def test_the_hypervisor_tlfs_whp_and_sockets_pages_are_catalogued_from_learn() -> None:
    tlfs = {e.id: e for e in catalogue.ENTRIES if e.family == "tlfs"}
    assert {
        "tlfs",
        "tlfs-datatypes-overview",
        "tlfs-hypercalls-overview",
        "tlfs-hypercalls-hvcallpostmessage",
    } <= set(tlfs)
    assert tlfs["tlfs"].url == catalogue.LEARN_BASE + "virtualization/hyper-v-on-windows/tlfs/tlfs"
    assert tlfs["tlfs-hypercalls-hvcallpostmessage"].url.endswith("/tlfs/hypercalls/hvcallpostmessage")
    assert len(tlfs) >= 88  # may only grow
    whp = {e.id: e for e in catalogue.ENTRIES if e.family == "whp"}
    assert {"whp-whvcreatepartition", "whp-whvrunvirtualprocessor", "whp-whvpartitionpropertydatatypes"} <= set(whp)
    assert {"whp-whvpostvirtualprocessorsynicmessage", "whp-whvemulatorcreateemulator", "whp-memoryaccess"} <= set(
        whp
    )
    assert whp["whp-whvcreatepartition"].url == (
        catalogue.LEARN_BASE + "virtualization/api/hypervisor-platform/funcs/whvcreatepartition"
    )
    assert whp["whp-whvemulatorcreateemulator"].url.startswith(
        catalogue.LEARN_BASE + "virtualization/api/hypervisor-instruction-emulator/"
    )
    assert len(whp) >= 104
    sockets = catalogue.find("hyperv-integration-service")  # the Hyper-V sockets page, in the hyperv-guest family
    assert sockets is not None and sockets.family == "hyperv-guest"
    assert sockets.url == catalogue.LEARN_BASE + "windows-server/virtualization/hyper-v/make-integration-service"


def test_every_catalogued_address_is_unique_and_every_id_is_a_valid_ref_document() -> None:
    from primarysource.msdocs import refs

    urls = [e.url for e in catalogue.ENTRIES]
    assert len(urls) == len(set(urls))
    for entry in catalogue.ENTRIES:
        assert re.fullmatch(refs.DOC_PATTERN, entry.id), entry.id
        assert refs.GRAMMAR.parse(f"msdocs:{entry.id}§x").doc == entry.id


def test_fetch_takes_a_whole_family_and_refuses_an_unknown_one(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(catalogue.TERMS.variable, "1")  # a dry run asks nothing of Microsoft; the gate still checks
    assert main(["fetch", "--family", "hyperv-wmi", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would fetch 22 documents" in out and "msvm-securityservice-setkeyprotector" in out
    assert main(["fetch", "--family", "nonesuch", "--dry-run"]) == 1
    assert "not a catalogued family" in capsys.readouterr().err


def test_headings_keep_underscores_and_what_code_spans_hold() -> None:
    page = PAGE + "\n## `__zebra`\n\n## OKAPI\\_BLOCK\\_SIZE (x.h) - *Win32* apps\n\n## Shift (`<<``>>`) rules\n"
    found = extract.convert_learn(page.encode())
    assert [t.title for t in found.topics[-3:]] == [
        "__zebra",
        "OKAPI_BLOCK_SIZE (x.h) - Win32 apps",
        "Shift (<<>>) rules",
    ]
    assert [t.id for t in found.topics[-3:-1]] == ["__zebra", "okapi_block_size-xh---win32-apps"]


def test_a_fence_nested_in_a_list_is_one_block() -> None:
    page = PAGE + "\n## Nested\n\n1. Step:\n\n    ```\n    one\\_a\n\n    two\n    ```\n\nAfter.\n"
    blocks = extract.convert_learn(page.encode()).topics[-1].blocks
    assert blocks[2] == "    ```\n    one\\_a\n\n    two\n    ```"


def test_word_code_keeps_breaks_tabs_and_blank_lines_and_a_lone_term_is_kept() -> None:
    code = (
        '<w:p><w:pPr><w:pStyle w:val="PlainText"/></w:pPr>'
        "<w:r><w:t>A {</w:t><w:br/><w:tab/><w:t>b }</w:t></w:r></w:p>"
        '<w:p><w:pPr><w:pStyle w:val="PlainText"/></w:pPr></w:p>' + _p("C ::= D", "PlainText")
    )
    extra = code + _p("Lone term", "DT") + _p("its address", "List") + _p("Last term", "DT")
    blocks = extract.convert_docx(_docx(extra)).topics[-1].blocks
    assert "```\nA {\n    b }\n\nC ::= D\n```" in blocks
    assert blocks[-3:] == ("Lone term", "its address", "Last term")


def test_an_answer_that_is_not_a_learn_page_is_not_pinned(home: Path) -> None:
    html = b"<!DOCTYPE html><html><body><h1>Sign in</h1></body></html>"
    outcome = _fetch(home, [_entry()], Site({_entry().url: html}))[0]
    assert outcome.status == "failed" and "not a Learn page" in outcome.note
    assert not (home / "raw" / "invented.md").exists() and not store.read_record(home)["documents"]


def test_repin_alone_fetches_again(home: Path) -> None:
    site = _loaded(home)
    site.pages[_entry().url] = PAGE.replace("zebra", "okapi").encode()
    assert _fetch(home, [_entry()], site, repin=True)[0].status == "imported"


def test_a_disk_error_fails_that_document_and_keeps_the_others(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first, second = _entry("first"), _entry("second")
    real = store.write_topics

    def write(where: Path, doc: str, topics: tuple[extract.Topic, ...]) -> None:
        if doc == "second":
            raise PermissionError("locked")
        real(where, doc, topics)

    monkeypatch.setattr(store, "write_topics", write)
    outcomes = _fetch(home, [first, second], Site({first.url: PAGE.encode()}))
    assert [o.status for o in outcomes] == ["imported", "failed"]
    assert list(store.read_record(home)["documents"]) == ["first"]


def test_reparse_refuses_a_stored_file_that_no_longer_matches_its_pin(home: Path) -> None:
    learn = catalogue.find("arm64ec")
    assert learn is not None
    _fetch(home, [learn], Site({learn.url: PAGE.encode()}))
    (home / "raw" / "arm64ec.md").write_bytes(PAGE.replace("zebra", "other").encode())
    done = importer.reparse(home)
    assert [o.status for o in done] == ["failed"] and "differs from the pin" in done[0].note
    assert "zebra" in library.read("msdocs:arm64ec")


def test_prose_and_headings_are_decoded_and_code_is_left_as_written() -> None:
    page = PAGE + (
        "\n## OKAPI ((1 &lt;&lt; 5))\n\nWhen a &gt;= b &amp; c, see \\*this\\* and `x &lt; y`.\n\n"
        "- NAME\\\\_PART\n\n| a &#124; b | c\\|d |\n\n```\nif (a &amp;&amp; b\\_c)\n```\n\n    q &lt; \\\\r\n"
    )
    topic = extract.convert_learn(page.encode()).topics[-1]
    assert topic.title == "OKAPI ((1 << 5))"
    assert topic.blocks[1:] == (
        "When a >= b & c, see *this* and `x &lt; y`.",
        "- NAME_PART",
        "| a \\| b | c\\|d |",
        "```\nif (a &amp;&amp; b\\_c)\n```",
        "    q &lt; \\\\r",
    )


def test_an_indented_paragraph_of_a_list_item_is_prose_and_code_under_it_is_not() -> None:
    page = PAGE + "\n## Steps\n\n1. Open it.\n\n    Pick A &gt; B.\n\n        x &gt; y\n\nDone.\n"
    blocks = extract.convert_learn(page.encode()).topics[-1].blocks
    assert blocks[2:4] == ("    Pick A > B.", "        x &gt; y")


def test_a_github_page_is_titled_by_its_heading_dated_by_the_commit_and_marked(home: Path) -> None:
    entry = catalogue.find("pdb-msf")
    assert entry is not None and entry.kind == catalogue.GITHUB and pdbrs_pages.COMMIT in entry.url
    page = b"# Zebra Container\n\nInvented.\n\n## `ZEBRA_HEADER`\n\nSeven stripes.\n"
    assert _fetch(home, [entry], Site({entry.url: page}))[0].status == "imported"
    assert [t.id for t in store.load_topics(home, "pdb-msf")] == ["zebra-container", "zebra_header"]
    cited = library.cite("msdocs:pdb-msf§zebra_header", home=home)
    assert f"commit {pdbrs_pages.COMMIT[:8]}, {pdbrs_pages.COMMIT_DATE}" in cited and "[non-authoritative]" in cited
    assert f"https://github.com/microsoft/pdb-rs/blob/{pdbrs_pages.COMMIT}/docs/pdb/msf.md" in cited
    assert "MIT License" in library.info("pdb-msf", home=home)


def test_a_github_answer_without_a_heading_is_refused(home: Path) -> None:
    entry = catalogue.find("codeview")
    assert entry is not None
    outcome = _fetch(home, [entry], Site({entry.url: b"<html><body>rate limited</body></html>"}))[0]
    assert outcome.status == "failed" and "not a markdown document" in outcome.note
    assert not store.read_record(home)["documents"]


def test_the_pdb_and_codeview_pages_are_catalogued_at_one_commit() -> None:
    held = [e for e in catalogue.ENTRIES if e.kind == catalogue.GITHUB]
    assert len(held) == len(pdbrs_pages.PAGES) >= 79
    assert all(f"/{pdbrs_pages.COMMIT}/docs/" in e.url for e in held)
    assert {"pdb", "pdb-msf", "pdb-dbi_stream", "codeview", "codeview-s_procs", "codeview-lf_pointer"} <= {
        e.id for e in held
    }
    assert {e.family for e in held} == {"pdb", "codeview"}


def _blocks(body: str) -> tuple[str, ...]:
    return extract.convert_learn((PAGE + "\n## Case\n\n" + body).encode()).topics[-1].blocks[1:]


def test_an_indented_fence_counts_only_inside_a_list() -> None:
    for body in ("text\n\n    ```\n\n## After\n\nb\n", "- item\n\n    ```x``` is inline\n\n## After\n\nb\n"):
        assert extract.convert_learn((PAGE + "\n## Case\n\n" + body).encode()).topics[-1].title == "After"
    assert _blocks("```\nx\n    ```\n# not a heading\n```\n") == ("```\nx\n    ```\n# not a heading\n```",)


def test_list_context_decides_what_is_code() -> None:
    assert _blocks("Steps:\n1. one\n\n    Set &lt;name&gt; here\n")[-1] == "    Set <name> here"
    assert _blocks("    * p &amp; q\\.r\n") == ("    * p &amp; q\\.r",)
    assert _blocks("- item\n\n      s = &quot;\\.x\n")[-1] == "      s = &quot;\\.x"


def test_names_and_code_spans_survive_decoding() -> None:
    assert _blocks("Run `C:\\\\TEMP1\\\\_NT` now.\n") == ("Run `C:\\\\TEMP1\\\\_NT` now.",)
    assert _blocks("a | b\n--|--\nx &#124; y | z\n") == ("a | b\n--|--\nx \\| y | z",)
    assert extract.heading_title("Casting void* to char* with /GS*") == "Casting void* to char* with /GS*"
    assert extract.heading_title("The \\` key and \\` more, *really*") == "The ` key and ` more, really"


def test_a_long_front_matter_is_not_indexed_as_text() -> None:
    keys = "".join(f"- name{n}\n" for n in range(90))
    page = f"---\ntitle: Invented\nms.date: 2026-01-02\nkeys:\n{keys}---\n\n# Invented\n\nBody.\n"
    found = extract.convert_learn(page.encode())
    assert [t.title for t in found.topics] == ["Invented"]


def test_a_failed_write_keeps_the_pinned_bytes_and_the_run(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    site = _loaded(home)
    pinned = (home / "raw" / "invented.md").read_bytes()
    site.pages[_entry().url] = PAGE.replace("zebra", "okapi").encode()

    def refuse(*args: object) -> None:
        raise PermissionError("locked")

    with monkeypatch.context() as first:
        first.setattr(store, "write_topics", refuse)
        assert _fetch(home, [_entry()], site, repin=True)[0].status == "failed"
    assert (home / "raw" / "invented.md").read_bytes() == pinned
    with monkeypatch.context() as again:
        again.setattr(store, "write_record", refuse)
        assert _fetch(home, [_entry()], site, repin=True)[0].status == "failed"


def test_a_tab_stays_inside_the_section_that_holds_it() -> None:
    page = PAGE + "\n## Make one\n\n# [Zebra](#tab/zebra)\n\nStripes.\n\n# [Okapi](#tab/okapi)\n\nLegs.\n\n## Next\n"
    topics = extract.convert_learn(page.encode()).topics
    assert [(t.title, t.depth) for t in topics[-4:]] == [("Make one", 2), ("Zebra", 3), ("Okapi", 3), ("Next", 2)]


def test_a_document_that_disagrees_with_files_says_so_wherever_it_is_quoted(home: Path) -> None:
    entry = catalogue.find("codeview-s_local")
    assert entry is not None and set(catalogue.DISAGREES) <= {e.id for e in catalogue.ENTRIES}
    _fetch(home, [entry], Site({entry.url: b"# Zebra\n\nStripes.\n"}))
    said = "disagrees with files: " + str(catalogue.DISAGREES["codeview-s_local"])[:20]
    for call in (library.read, library.cite, library.outline, library.info):
        assert said in call("codeview-s_local", home=home)


@pytest.fixture
def online(home: Path, monkeypatch: pytest.MonkeyPatch) -> Site:
    """A fake site that serves one TLFS page; the fetcher is paced at zero."""
    entry = catalogue.find("tlfs-feature-discovery")
    assert entry is not None
    site = Site({entry.url: PAGE.encode()})
    monkeypatch.setenv("PRIMARYSOURCE_MSDOCS_NETWORK", "auto")
    monkeypatch.setattr(autofetch, "ENABLED", True)
    monkeypatch.setattr(
        autofetch, "FETCHER", lambda: Fetcher(catalogue.HOSTS, site, min_interval=0, collection="msdocs")
    )
    return site


def test_a_page_of_an_automatic_family_is_fetched_the_first_time_it_is_read(online: Site, home: Path) -> None:
    text = library.read("msdocs:tlfs-feature-discovery§header-fields", home=home)
    assert "zebra count" in text
    assert len(online.asked) == 1
    library.read("msdocs:tlfs-feature-discovery§header-fields", home=home)
    assert len(online.asked) == 1  # stored now: no second request
    assert "tlfs-feature-discovery" in library.info("tlfs-feature-discovery", home=home)


def test_a_page_outside_the_automatic_families_is_never_fetched_on_first_use(online: Site, home: Path) -> None:
    with pytest.raises(LibError, match="no Microsoft documents are imported"):
        library.read("msdocs:pe-format§x", home=home)
    assert online.asked == []


def test_the_first_use_fetch_is_off_when_the_network_is_offline(
    online: Site, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_MSDOCS_NETWORK", "offline")
    with pytest.raises(LibError, match="no Microsoft documents are imported"):
        library.read("msdocs:tlfs-feature-discovery§header-fields", home=home)
    assert online.asked == []


def test_a_failed_first_use_fetch_names_the_page_and_the_command(online: Site, home: Path) -> None:
    online.pages.clear()
    with pytest.raises(LibError, match="could not fetch msdocs:tlfs-feature-discovery") as raised:
        library.outline("tlfs-feature-discovery", home=home)
    assert "primarysource msdocs fetch tlfs-feature-discovery" in raised.value.as_text()


def test_the_authenticode_document_is_held_without_the_terms_variable_and_open_pages_are_not(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(catalogue.TERMS.variable)
    docx, learn, free = _entry("invented-docx", catalogue.DOCX), _entry(), catalogue.find("pdb-msf")
    assert free is not None and docx.restricted and not learn.restricted and not free.restricted
    site = Site({learn.url: PAGE.encode(), free.url: b"# Zebra\n\nStripes.\n", docx.url: b"unused"})
    done = {o.doc: o for o in _fetch(home, [docx, learn, free], site)}
    assert [done[d].status for d in ("invented-docx", "invented", "pdb-msf")] == ["held", "imported", "imported"]
    assert catalogue.TERMS.variable in done["invented-docx"].note and docx.url not in site.asked
    monkeypatch.setenv(catalogue.TERMS.variable, "maybe")
    with pytest.raises(LibError, match="not a yes or a no"):
        _fetch(home, [docx], site)


def test_naming_the_held_document_is_refused_and_a_plain_fetch_fetches_the_rest(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(catalogue.TERMS.variable)
    assert main(["fetch", "authenticode-pe"]) == 1
    assert catalogue.TERMS.variable in capsys.readouterr().err
    assert main(["fetch", "--dry-run"]) == 0
    said = capsys.readouterr().out
    assert (
        "pdb-msf" in said
        and "pe-format" in said.split("held:")[0]
        and "authenticode-pe" not in said.split("held:")[0]
    )
    assert "held: authenticode-pe" in said and catalogue.TERMS.variable in said


def test_the_pdb_and_codeview_families_fetch_on_first_use(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert {"pdb", "codeview"} <= autofetch.FAMILIES
    entry = catalogue.find("codeview-s_pub")
    assert entry is not None
    monkeypatch.delenv(catalogue.TERMS.variable)
    site = Site({entry.url: b"# S_PUB32\n\nInvented.\n"})
    monkeypatch.setattr(autofetch, "ENABLED", True)
    monkeypatch.setattr(
        autofetch, "FETCHER", lambda: Fetcher(catalogue.HOSTS, site, min_interval=0, collection="msdocs")
    )
    assert "Invented." in library.read("msdocs:codeview-s_pub", home=home) and site.asked == [entry.url]


def test_a_family_fetch_holds_the_authenticode_document_and_fetches_the_rest(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(catalogue.TERMS.variable)
    assert main(["fetch", "--family", "pe", "--dry-run"]) == 0
    said = capsys.readouterr().out
    assert "pe-format" in said.split("held:")[0] and "authenticode-pe" not in said.split("held:")[0]
    docx = catalogue.find("authenticode-pe")
    assert docx is not None
    for flags in ({"force": True}, {"repin": True}, {"force": True, "repin": True}):
        assert _fetch(home, [docx], Site({}), **flags)[0].status == "held"
    monkeypatch.setattr(autofetch, "ENABLED", True)
    autofetch.ensure("authenticode-pe", home)
    assert not store.read_record(home)["documents"]


def test_a_bad_terms_value_fails_before_anything_is_fetched(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    free, docx = catalogue.find("pdb-msf"), catalogue.find("authenticode-pe")
    assert free is not None and docx is not None
    site = Site({free.url: b"# Zebra\n\nStripes.\n"})
    with pytest.raises(LibError, match="not a yes or a no"):
        _fetch(home, [free, docx], site, environ={catalogue.TERMS.variable: "maybe"})
    assert site.asked == [] and not store.read_record(home)["documents"]


def _known(doc: str) -> catalogue.Entry:
    entry = catalogue.find(doc)
    assert entry is not None
    return entry


def test_a_page_recorded_meanwhile_survives_a_bulk_fetch_and_a_reparse(home: Path) -> None:
    first, second, other = (_known(d) for d in ("pdb-msf", "pdb-msfz", "codeview-s_pub"))
    page = b"# Zebra\n\nStripes.\n"

    class Racing(Site):
        def __call__(self, url: str, max_bytes: int) -> bytes:
            if url == second.url:  # a first-use fetch of another page lands while the bulk run is between pages
                _fetch(home, [other], Site({other.url: page}))
            return super().__call__(url, max_bytes)

    _fetch(home, [first, second], Racing({first.url: page, second.url: page}))
    assert set(store.read_record(home)["documents"]) == {"pdb-msf", "pdb-msfz", "codeview-s_pub"}
    assert {o.doc for o in importer.reparse(home)} == {"pdb-msf", "pdb-msfz", "codeview-s_pub"}
    assert set(store.read_record(home)["documents"]) == {"pdb-msf", "pdb-msfz", "codeview-s_pub"}


def test_every_document_that_disagrees_with_files_is_catalogued_and_says_what() -> None:
    assert len(catalogue.DISAGREES) >= 20
    known = {e.id for e in catalogue.ENTRIES}
    assert set(catalogue.DISAGREES) <= known and all(len(str(v)) > 20 for v in catalogue.DISAGREES.values())


def test_the_symbol_store_pages_are_catalogued_from_learn() -> None:
    found = {e.id: e for e in catalogue.ENTRIES if e.family == "symstore"}
    assert {
        "microsoft-public-symbols",
        "symbol-stores-and-symbol-servers",
        "symbol-store-folder-tree",
        "symbol-storage-format",
        "symstore",
        "symproxy",
        "symbol-path",
        "http-symbol-stores",
        "firewalls-and-proxy-servers",
        "agestore",
        "microsoft-symbol-server-license-terms",
    } <= set(found)
    assert found["symbol-store-folder-tree"].url == (
        catalogue.LEARN_BASE + "windows-hardware/drivers/debugger/symbol-store-folder-tree"
    )
    assert found["microsoft-symbol-server-license-terms"].url == (
        catalogue.LEARN_BASE + "legal/windows-sdk/microsoft-symbol-server-license-terms"
    )
    assert all(e.kind == catalogue.LEARN for e in found.values())
    assert len(found) >= 36  # may only grow
    assert {"symstore"} <= autofetch.FAMILIES
    assert any("pingme.txt" in m.topic for m in catalogue.NOT_FOUND)


def test_a_warning_covers_only_the_sections_a_read_returns_and_a_miss_names_the_closest(home: Path) -> None:
    entry = _known("pe-format")
    page = PAGE + "\n## Load configuration layout\n\nStripes.\n\n## Section data\n\nSpots.\n"
    _fetch(home, [entry], Site({entry.url: page.encode()}))
    mine = str(catalogue.DISAGREES["pe-format"]["load-configuration-layout"])  # type: ignore[index]
    for call in (library.read, library.cite):
        assert mine[:20] in call("pe-format§load-configuration-layout", home=home)
        assert "disagrees" not in call("pe-format§section-data", home=home)
    assert mine[:20] in library.read("pe-format", home=home) and mine[:20] in library.info("pe-format", home=home)
    with pytest.raises(LibError) as miss:
        library.read("pe-format§load-configuratn-layout", home=home)
    assert "closest: load-configuration-layout" in miss.value.as_text()

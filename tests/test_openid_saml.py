"""openid, saml: the shipped source lists, their registration, and what the two collections asked of the shared
fetcher (an erratum's designation as its id, a page in its declared character set, margin line numbers kept in the
stored text, a line count whose first number is missing). Invented text and an invented transport only.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from primarysource import refdocs, registry
from primarysource.errors import LibError
from primarysource.openid import paths as openid_paths
from primarysource.openid.spec import SPEC as OPENID
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools
from primarysource.saml import paths as saml_paths
from primarysource.saml.spec import SPEC as SAML

PAGE = "https://example.test/invented-1_0-errata2.html"
SPECIFICATION = (
    "<html><head><title>Invented</title></head><body><h1>Invented Widgets 1.0 incorporating errata set 2</h1>"
    "<h2>1. Introduction</h2><p>A widget is invented.</p>"
    "<h3>1.1. Terminology</h3><p>A gizmo is a widget with a tag.</p>"
    "<h4>3.1.3.7. Widget Validation</h4><p>The quokka MUST validate the widget.</p>"
    "<h2>Appendix A. Examples</h2><p>Invented.</p><h3>A.2. Example of a gizmo</h3><p>A numbat.</p></body></html>"
)
ERRATA = (
    b'<html><head><meta http-equiv=Content-Type content="text/html; charset=windows-1252"></head><body>'
    b"<h1>1\xa0\xa0 Introduction</h1><p>Each erratum has an Enn designation.</p>"
    b"<h1>2\xa0\xa0 Approved Errata</h1>"
    b"<h2>E3: Widget tags</h2><p>Change Section 4.2 at lines 10-12 \x96 a tag is required.</p>"
    b"<h2>E12:\xa0 Gizmo classes</h2><p>Change Section 5.1 at line 40.</p></body></html>"
)


def _source(doc_id: str, url: str, extra: str = "", fmt: str = "html") -> str:
    return (
        f'[[source]]\ndoc_id = "{doc_id}"\nnumber = "Invented 1.0"\ntitle = "Invented"\n'
        f'version = "Final, incorporating errata set 2 (2026-01-15)"\ndate = "2026-01"\nstatus = "final"\n'
        f'format = "{fmt}"\npublisher = "Nobody"\nlicence = "invented"\nurls = ["{url}"]\n{extra}'
    )


@pytest.mark.parametrize("sources_file", [openid_paths.sources_file, saml_paths.sources_file], ids=["openid", "saml"])
def test_the_shipped_list_has_robots_txt_read_first_and_a_disallowed_address_is_not_requested(
    sources_file: Callable[[], Path],
) -> None:
    listed = refdocs.load_sources(sources_file())
    requested: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        requested.append(url)
        return b"User-agent: *\nDisallow: /\n"

    fetcher = refdocs.new_fetcher(
        listed.hosts, "openid", transport, listed.interval, listed.robots, listed.robots_open
    )
    first = {urlsplit(s.urls[0]).hostname: s.urls[0] for s in reversed(listed.sources)}
    assert set(first) == set(listed.hosts)
    for url in first.values():
        with pytest.raises(LibError, match="robots.txt disallows"):
            fetcher.get(url, 1000)
    assert requested == [f"https://{host}/robots.txt" for host in first]


def test_openid_lists_final_specifications_and_drafts_pinned_at_fixed_revisions_and_is_not_gated() -> None:
    listed = refdocs.load_sources(openid_paths.sources_file())
    final = {
        "core",
        "discovery",
        "registration",
        "rpinitiated-logout",
        "session",
        "frontchannel-logout",
        "backchannel-logout",
        "ssf",
        "caep",
        "fapi2-security",
        "response-types",
        "form-post",
        "prompt-create",
        "unmet-authn",
        "rp-metadata-choices",
        "eap-acr-values",
        "federation",
        "federation-1.1",
        "federation-connect",
        "ciba",
        "authzen",
        "fapi1-baseline",
        "fapi1-advanced",
        "fapi2-attacker",
        "fapi2-signing",
        "jarm",
        "oid4vci",
        "oid4vp",
        "haip",
        "ida",
        "ida-schema",
        "ida-claims",
        "risc",
    }
    drafts = {
        "native-sso",
        "siopv2",
        "fapi-ciba",
        "grant-management",
        "caep-interop",
        "igov-oauth2",
        "igov-openid",
    }
    assert {s.doc_id for s in listed.sources} == final | drafts
    assert listed.hosts == ("openid.net",)
    for source in listed.sources:
        assert source.format == "html" and not source.restricted, source.doc_id
        assert source.status == ("draft" if source.doc_id in drafts else "final"), source.doc_id
        assert len(source.sha256) == 64, source.doc_id
        # the address of one revision, never the rolling name the Foundation replaces in place
        assert source.urls[0].startswith("https://openid.net/specs/"), source.doc_id
        suffixes = (
            ("-ID1.html", "-ID2.html")
            if source.doc_id in drafts
            else ("-final.html", "-errata1.html", "-errata2.html")
        )
        assert source.urls[0].endswith(suffixes), source.doc_id
        assert "errata set" in source.version, source.doc_id
        assert source.heading_id == r"[A-Z]\.\d+(\.\d+)*", source.doc_id  # `A.4. Example ...` is section A.4


def test_saml_lists_the_eight_parts_the_errata_and_the_later_documents_and_is_not_gated() -> None:
    listed = refdocs.load_sources(saml_paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    standard = {
        f"saml-{part}"
        for part in (
            "core",
            "bindings",
            "profiles",
            "metadata",
            "authn-context",
            "conformance",
            "sec-consider",
            "glossary",
        )
    }
    later = {
        "saml-metadata-iop",
        "saml-metadata-ui",
        "saml-metadata-algsupport",
        "saml-subject-id-attr",
        "saml-idp-discovery",
        "saml-request-initiation",
        "saml-holder-of-key-browser-sso",
        "saml-ecp-2.0",
        "saml-metadata-attr",
        "saml-assurance-profile",
        "saml-attribute-ext",
        "saml-attribute-kerberos",
        "saml-attribute-x500",
        "saml-binding-simplesign",
        "saml-delegation",
        "saml-kerberos-subject-confirmation",
        "saml-metadata-ext-query",
        "saml-x509-authn-attrib",
        "saml-1x-metadata",
        "saml-holder-of-key",
        "saml-deploy-x509",
        "saml-1x-assertion-subject",
        "saml-tech-overview",
        "saml-async-slo",
        "saml-channel-binding-ext",
        "saml-kerberos-browser-sso",
        "saml-metadata-rpi",
        "saml-session-token",
        "saml-attr-predicate",
        "saml-change-notify",
    }
    assert set(by_id) == standard | later | {"saml-errata05", "saml2int"}
    # the Technical Overview never got past a committee draft; everything else listed is approved
    assert {s.doc_id for s in listed.sources if s.status != "final"} == {"saml-tech-overview"}
    assert by_id["saml-tech-overview"].status == "draft"
    # these print no margin line numbers: stripping "numbers" from them would take their chapter numbers
    unnumbered = {
        "saml-metadata-iop",
        "saml-metadata-ui",
        "saml-metadata-algsupport",
        "saml-ecp-2.0",
        "saml-attribute-kerberos",
        "saml-kerberos-subject-confirmation",
        "saml-kerberos-browser-sso",
        "saml-attr-predicate",
    }
    for source in listed.sources:
        if source.format == "pdf":
            numbered = source.doc_id not in unnumbered
            assert (source.line_numbers_run_on, source.keep_line_numbers) == (numbered, numbered), source.doc_id
    assert listed.hosts == ("docs.oasis-open.org", "kantarainitiative.github.io")
    for doc_id in standard:
        source = by_id[doc_id]
        # cited by section and line: the margin numbers are found, and kept in the stored text
        assert source.format == "pdf" and source.line_numbers_run_on and source.keep_line_numbers, doc_id
        assert source.urls[0] == f"https://docs.oasis-open.org/security/saml/v2.0/{doc_id}-2.0-os.pdf"
    for source in listed.sources:
        assert not source.restricted, source.doc_id
        assert len(source.sha256) == 64 or source.doc_id == "saml-errata05", source.doc_id
        if source.doc_id == "saml2int":  # Kantara's deployment profile, the one document that is not OASIS's
            assert source.licence.startswith("CC-BY-SA-4.0") and "Kantara" in source.publisher
        else:
            assert "OASIS notice" in source.licence and "docs.oasis-open.org" in source.urls[0], source.doc_id
    errata = by_id["saml-errata05"]
    assert errata.format == "html" and errata.heading_id == r"E\d+" and "Approved Errata" in errata.version


@pytest.mark.parametrize("name", ["openid", "saml"])
def test_each_collection_is_registered_with_its_prefix(name: str) -> None:
    collection = registry.load(name)
    assert (collection.prefix, collection.server, collection.cli) == (
        f"{name}_",
        f"primarysource.{name}.server:mcp",
        f"primarysource.{name}.cli:main",
    )


def test_a_fetched_specification_is_read_by_its_printed_section_number_and_info_names_its_errata_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_OPENID_ACCEPT_TERMS", raising=False)
    listed = refdocs.parse_sources(_source("widgets", PAGE, 'heading_id = "[A-Z]\\\\.\\\\d+"\n'))
    fetcher = refdocs.new_fetcher(listed.hosts, "openid", lambda url, limit: SPECIFICATION.encode(), 0)
    report = refdocs.fetch_sources(OPENID, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert [o.status for o in report.outcomes] == ["imported"], report.outcomes[0].note
    loaded = pdfcorpus_corpus.load_corpus(OPENID, tmp_path / "corpus")
    assert {"1", "1.1", "3.1.3.7", "A", "A.2"} <= {s.id for s in loaded.documents[0].sections}
    assert "quokka MUST validate" in tools.read(loaded, "openid:widgets§3.1.3.7")
    info = tools.info(loaded, "widgets")
    assert "version: Final, incorporating errata set 2 (2026-01-15)" in info and "status: final" in info
    assert "widgets§1.1" in tools.search(loaded, "gizmo tag")


def test_an_erratum_is_a_section_named_by_its_designation_in_a_page_that_declares_windows_1252(
    tmp_path: Path,
) -> None:
    url = "https://example.test/errata.html"
    listed = refdocs.parse_sources(_source("errata", url, 'heading_id = "E\\\\d+"\n'))
    fetcher = refdocs.new_fetcher(listed.hosts, "saml", lambda url, limit: ERRATA, 0)
    report = refdocs.fetch_sources(SAML, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert [o.status for o in report.outcomes] == ["imported"], report.outcomes[0].note
    loaded = pdfcorpus_corpus.load_corpus(SAML, tmp_path / "corpus")
    # the no-break spaces after a chapter number are spaces, so the number is still the id
    assert [s.id for s in loaded.documents[0].sections] == ["1", "2", "E3", "E12"]
    text = tools.read(loaded, "saml:errata§E3")
    assert "lines 10-12 \u2013 a tag is required" in text and "\ufffd" not in text
    assert "Gizmo classes" not in text


def test_a_page_is_utf_8_unless_its_bytes_are_not_and_it_declares_another_character_set() -> None:
    assert refdocs.decode_html("<p>caf\u00e9 \u2013</p>".encode()) == "<p>caf\u00e9 \u2013</p>"
    declared = b'<meta charset="iso-8859-1"><p>caf\xe9</p>'
    assert refdocs.decode_html(declared) == '<meta charset="iso-8859-1"><p>caf\u00e9</p>'
    assert refdocs.decode_html(b"<p>caf\xe9</p>") == "<p>caf\ufffd</p>"
    assert refdocs.decode_html(b'<meta charset="no-such-set"><p>caf\xe9</p>').endswith("caf\ufffd</p>")
    for name in (b"idna", b"undefined"):  # codecs Python knows that raise UnicodeError here
        assert refdocs.decode_html(b'<meta charset="' + name + b'"><p>caf\xe9</p>').endswith("caf\ufffd</p>")


def test_the_margin_line_numbers_are_kept_in_the_stored_text_and_the_sections_are_found_without_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contents = (
        "Table of Contents\n1 Widgets ........ 2\n   1.1 Small widgets ........ 2\n   1.2 Large widgets ........ 2\n"
        "2 Gadgets ........ 3\n   2.1 Old gadgets ........ 3\n"
    )
    first = "2 1 Widgets\n3 A widget is invented.\n4 1.1 Small widgets\n5 A small widget has a tag.\n"
    first += "6 1.2 Large widgets\n7 A large widget has two.\n"
    second = (
        "1 invented-os        1 January 2026\n8 2 Gadgets\n9 A gadget is not a widget.\n10 2.1 Old gadgets\n11 Old.\n"
    )
    monkeypatch.setattr(
        "primarysource.pdfcorpus.pages.read_pages",
        lambda path, raw=False: ([contents, first, second], "invented", ""),
    )
    kept, sections, pages, _ = refdocs.pdf_to_text(
        tmp_path / "x.pdf", line_numbers_run_on=True, keep_line_numbers=True
    )
    plain, same, _, _ = refdocs.pdf_to_text(tmp_path / "x.pdf", line_numbers_run_on=True)
    assert pages == 3 and sections == same and len(kept) == len(plain)
    by_id = {s.id: s for s in sections}
    assert [s.id for s in sections] == ["1", "1.1", "1.2", "2", "2.1"]
    assert kept[by_id["1.1"].start_line - 1] == "4 1.1 Small widgets"
    assert plain[by_id["1.1"].start_line - 1] == "1.1 Small widgets"
    assert kept[by_id["2"].start_line] == "9 A gadget is not a widget."


def test_a_line_count_whose_first_number_the_extractor_dropped_is_still_the_margins_and_a_footer_count_is_not() -> (
    None
):
    title = "Invented widgets\n2 Version 1.0\n3 Invented Standard\n"
    body = "1 invented-os      1 January 2026\n2 Copyright Nobody.     Page 1 of 2\n4 1 Widgets\n5 A widget.\n"
    end = "6 It has a class.\n3 invented-os      1 January 2026\n4 Copyright Nobody.     Page 2 of 2\n"
    assert refdocs.strip_running_line_numbers([title, body, end]) == [
        "Invented widgets\nVersion 1.0\nInvented Standard\n",
        "1 invented-os      1 January 2026\n2 Copyright Nobody.     Page 1 of 2\n1 Widgets\nA widget.\n",
        "It has a class.\n3 invented-os      1 January 2026\n4 Copyright Nobody.     Page 2 of 2\n",
    ]


def test_the_source_list_refuses_an_option_that_cannot_apply() -> None:
    with pytest.raises(LibError, match="keep_line_numbers needs"):
        refdocs.parse_sources(_source("x", "https://example.test/x.pdf", "keep_line_numbers = true\n", "pdf"))
    with pytest.raises(LibError, match="heading_id applies to html"):
        refdocs.parse_sources(_source("x", "https://example.test/x.pdf", 'heading_id = "E"\n', "pdf"))
    with pytest.raises(LibError, match="heading_id applies to html"):
        refdocs.parse_sources(_source("x", "https://example.test/x.html", 'heading_id = "E("\n'))

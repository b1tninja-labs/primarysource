"""The yubico collection: an invented site in the shape of the real one, and no corpus anywhere."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource import cli, registry
from primarysource.errors import LibError
from primarysource.fsutil import sha256
from primarysource.yubico import catalogue, library, sync
from primarysource.yubico.catalogue import Page

SPEC_URL = "https://developers.yubico.com/Invented/Protocol.html"
SDK_URL = "https://docs.yubico.com/invented/commands.html"
SRC_URL = "https://raw.githubusercontent.com/Invented/repo/master/def.h"
PRIVATE_URL = "https://developers.yubico.com/Private/Hidden.html"

SPEC_HTML = """<html><head><title>x</title></head><body><main>
<h1>Invented Protocol</h1><p>Intro paragraph about the widget protocol.</p>
<h2>LIST</h2><p>The list command returns every widget.</p><p>Second block of list.</p>
<h3>Response</h3><p>The response carries a lantern count.</p>
<h2>RESET</h2><p>Reset forgets every widget.</p>
</main></body></html>"""
SDK_HTML = "<html><body><main><h1>Commands</h1><h2>LIST</h2><p>The SDK list wrapper.</p></main></body></html>"
SOURCE = "#define WIDGET_LANTERN 0x01\n#define WIDGET_ANVIL 0x02\n"
ROBOTS = "User-agent: *\nDisallow: /Private/\n"

PAGES = (
    Page("invented", "Invented Protocol", SPEC_URL, "specification", "oath"),
    Page("sdk", "Invented commands", SDK_URL, "sdk-manual", "oath"),
    Page("def", "def.h", SRC_URL, "source", "otp", "text"),
    Page("hidden", "Hidden", PRIVATE_URL, "reference", "piv"),
)


class Site:
    def __init__(self, spec: str = SPEC_HTML) -> None:
        self.asked: list[str] = []
        self.files = {
            SPEC_URL: spec,
            SDK_URL: SDK_HTML,
            SRC_URL: SOURCE,
            PRIVATE_URL: "<html><body><main><h1>Hidden</h1><p>never fetched</p></main></body></html>",
            "https://developers.yubico.com/robots.txt": ROBOTS,
        }

    def __call__(self, url: str, limit: int) -> bytes:
        self.asked.append(url)
        if url not in self.files:
            raise LibError(f"{url}: HTTP 404", "")
        return self.files[url].encode()


@pytest.fixture(autouse=True)
def small_catalogue(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalogue, "PAGES", PAGES)


def test_the_packaged_catalogue_is_well_formed_and_registered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # the autouse fixture's small catalogue is replaced by the real one
    assert catalogue.PAGES is not PAGES
    catalogue.check()
    assert {p.kind for p in catalogue.PAGES} <= set(catalogue.KINDS)
    assert "yubico" in registry.BUILTIN


def test_the_sdk_guide_pages_the_owner_named_are_catalogued_as_sdk_manual(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    named = (
        "sdk-programming-guide/bio-mpe.html",
        "application-otp/yubico-otp.html",
        "application-otp/commands-get-device-info.html",
        "application-piv/apdu/verify.html",
        "application-piv/apdu/reset-piv.html",
        "application-piv/apdu/set-mgmt-key.html",
    )
    kinds = {page.url: page.kind for page in catalogue.PAGES}
    assert [kinds.get(catalogue.SDK + path) for path in named] == ["sdk-manual"] * len(named)


def test_the_pages_approved_on_2026_12_29_are_catalogued(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    urls = {page.url for page in catalogue.PAGES}
    hsm = catalogue.SDK + "application-yubihsm-auth/commands/"
    assert {hsm + "yubihsm-auth-commands.html", hsm + "add-credential.html"} <= urls
    assert catalogue.API + "Yubico.YubiKey.Otp.Commands.DeleteSlotCommand.html" in urls
    assert catalogue.DEV + "ykneo-openpgp/PinRetries.html" in urls
    assert sum(1 for page in catalogue.PAGES if page.id.startswith("hsmauth-")) == 9


def test_the_secure_channel_and_api_reference_pages_are_catalogued(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    kinds = {page.url: page.kind for page in catalogue.PAGES}
    modules = ["securitydomain", "core/smartcard/scp", "management", "yubiotp"]
    assert [kinds.get(f"{catalogue.PYAPI}{name}/index.html") for name in modules] == ["sdk-manual"] * len(modules)
    assert kinds.get(catalogue.MANUAL + "yk5-apps-scp.html") == "reference"
    assert not [url for url in kinds if "/_modules/" in url]


def test_sync_keeps_the_bytes_and_records_their_digest(tmp_path: Path) -> None:
    results = sync.sync_pages(tmp_path, ["invented", "def"], transport=Site())
    assert [r.id for r in results] == ["invented", "def"]
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["pages"]["invented"]["sha256"] == sha256(SPEC_HTML.encode())
    assert manifest["pages"]["invented"]["url"] == SPEC_URL
    assert (tmp_path / "pages" / "def.bin").read_bytes() == SOURCE.encode()
    assert "Yubico grants no licence" in manifest["terms"]


def test_a_url_robots_txt_disallows_is_never_requested_and_the_rest_go_on(tmp_path: Path) -> None:
    site = Site()
    results = {r.id: r for r in sync.sync_pages(tmp_path, transport=site)}
    assert PRIVATE_URL not in site.asked
    assert results["hidden"].note.startswith("failed") and "disallows" in results["hidden"].note
    assert results["invented"].sha256 and results["sdk"].sha256
    assert "hidden" not in json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))["pages"]


def test_a_host_with_no_robots_txt_states_no_rule(tmp_path: Path) -> None:
    site = Site()
    results = {r.id: r for r in sync.sync_pages(tmp_path, ["sdk"], transport=site)}
    assert results["sdk"].sha256 and "https://docs.yubico.com/robots.txt" in site.asked


def test_a_changed_page_is_reported_at_the_next_sync(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["invented"], transport=Site())
    again = sync.sync_pages(tmp_path, ["invented"], transport=Site(SPEC_HTML.replace("lantern", "beacon")))
    assert again[0].note == "changed since the last sync"


def test_a_section_reads_with_its_subsections_and_a_paragraph_by_number(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["invented"], transport=Site())
    whole = library.read("yubico:invented§LIST", home=tmp_path)
    assert "returns every widget" in whole and "lantern count" in whole and "forgets" not in whole
    second = library.read("invented§LIST¶2", home=tmp_path)
    assert second.startswith("Second block of list.")
    assert "Yubico AB, Invented Protocol [specification]" in second and SPEC_URL in second


def test_a_long_read_pages_and_next_is_a_ref_that_continues(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["invented"], transport=Site())
    first = library.read("invented", max_tokens=12, home=tmp_path)
    nxt = [line for line in first.splitlines() if line.startswith("next: ")]
    assert nxt
    assert library.read(nxt[0][6:], max_tokens=12, home=tmp_path) != first


def test_source_is_one_fenced_block_whole(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["def"], transport=Site())
    text = library.read("def", home=tmp_path)
    assert "#define WIDGET_ANVIL 0x02" in text and "```c" in text
    assert "[source]" in text


def test_a_page_changed_on_disk_is_refused(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["invented"], transport=Site())
    (tmp_path / "pages" / "invented.bin").write_bytes(
        b"<html><body><main><h1>x</h1><p>forged</p></main></body></html>"
    )
    with pytest.raises(LibError, match="does not match"):
        library.read("invented", home=tmp_path)


def test_an_unfetched_page_names_the_sync_command(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        library.read("invented", home=tmp_path)
    assert raised.value.action == library.SYNC
    with pytest.raises(LibError, match="no Yubico page"):
        library.read("nonesuch", home=tmp_path)


def test_search_ranks_a_heading_match_first_and_relaxes_when_it_must(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["invented", "sdk"], transport=Site())
    hits = library.search("list widget", home=tmp_path).splitlines()
    assert hits[0].startswith("invented§LIST¶1")
    relaxed = library.search("list nonesuchword", home=tmp_path)
    assert "relaxed: only some query words matched" in relaxed
    assert library.search("zzzz", home=tmp_path).startswith("no matches")
    only = library.search("list", doc="sdk", home=tmp_path)
    assert "invented" not in only and "sdk§LIST" in only


def test_cite_names_the_page_digest_and_the_span(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["sdk"], transport=Site())
    text = library.cite("sdk§LIST¶1", home=tmp_path)
    assert "sha256 " + sha256(SDK_HTML.encode())[:12] in text and "[sdk-manual]" in text and "span: " in text


def test_a_ref_with_an_anchor_or_line_range_is_refused() -> None:
    for bad in ("invented#top", "invented:1-5"):
        with pytest.raises(LibError):
            library.parse_ref(bad)


def test_docs_lists_every_page_with_its_kind_and_the_terms(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["invented"], transport=Site())
    listing = library.docs(tmp_path)
    assert "Yubico grants no licence" in listing
    assert "invented  [oath, specification]" in listing and "not fetched" in listing


def test_the_cli_reads_what_sync_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sync.sync_pages(tmp_path, ["invented"], transport=Site())
    monkeypatch.setenv("PRIMARYSOURCE_YUBICO_HOME", str(tmp_path))
    assert cli.main(["yubico", "read", "invented§RESET"]) == 0
    assert "Reset forgets every widget." in capsys.readouterr().out


def test_a_relative_link_keeps_its_scheme(tmp_path: Path) -> None:
    linked = SDK_HTML.replace("The SDK list wrapper.", 'See <a href="other.html">other</a>.')
    site = Site()
    site.files[SDK_URL] = linked
    sync.sync_pages(tmp_path, ["sdk"], transport=site)
    text = library.read("sdk§LIST", home=tmp_path)
    assert "(https://docs.yubico.com/invented/other.html)" in text

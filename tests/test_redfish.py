"""The redfish collection: its source lists, schema reader, registry reader and tools, on invented data."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
import redfish_fixture as fx

from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fsutil import sha256
from primarysource.redfish import COLLECTION, paths
from primarysource.redfish.schema import bundles, library, model, store
from primarysource.redfish.schema import fetch as schema_fetch
from primarysource.redfish.schema.refs import GRAMMAR
from primarysource.refdocs import load_sources, new_fetcher

SCHEMA_ZIP = fx.schema_zip()
REGISTRY_ZIP = fx.registry_zip()


def invented_bundles() -> bundles.BundleList:
    def one(bundle_id: str, kind: str, data: bytes) -> bundles.Bundle:
        return bundles.Bundle(
            bundle_id=bundle_id,
            number="DSP9999",
            title="Invented",
            version="9999.1",
            date="9999-01",
            kind=kind,
            url=f"https://www.dmtf.org/files/{bundle_id}.zip",
            licence="invented",
            sha256=sha256(data),
            size=len(data),
        )

    return bundles.BundleList(
        ("www.dmtf.org",), (one("dsp8010", "schema", SCHEMA_ZIP), one("dsp8011", "registry", REGISTRY_ZIP))
    )


class Site:
    def __init__(self, files: dict[str, bytes] | None = None) -> None:
        self.files = files or {"dsp8010": SCHEMA_ZIP, "dsp8011": REGISTRY_ZIP}
        self.asked: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.asked.append(url)
        return self.files[url.rsplit("/", 1)[1].removesuffix(".zip")]


def fetcher(site: Site) -> Fetcher:
    return Fetcher(("www.dmtf.org",), site, min_interval=0, collection="redfish")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    listed = invented_bundles()
    outcomes = schema_fetch.fetch(tmp_path / "schema", listed.bundles, fetcher(Site()))
    assert [(o.bundle_id, o.status) for o in outcomes] == [("dsp8010", "imported"), ("dsp8011", "imported")]
    return tmp_path / "schema"


# --- the lists ---------------------------------------------------------------------------------------------------


def test_the_source_list_is_two_open_pinned_pdfs_from_dmtf() -> None:
    listed = load_sources(paths.sources_file())
    assert [s.doc_id for s in listed.sources] == ["dsp0266", "dsp0268"]
    for source in listed.sources:
        assert source.format == "pdf" and not source.restricted and not source.manual and not source.splitter
        assert len(source.sha256) == 64
        assert all(url.startswith("https://www.dmtf.org/") for url in source.urls)


def test_the_bundle_list_is_two_pinned_zips_each_with_a_licence_reading() -> None:
    listed = bundles.load(paths.bundles_file())
    assert [(b.bundle_id, b.kind) for b in listed.bundles] == [("dsp8010", "schema"), ("dsp8011", "registry")]
    assert listed.hosts == ("www.dmtf.org",)
    for bundle in listed.bundles:
        assert len(bundle.sha256) == 64 and bundle.size > 0 and bundle.url.startswith("https://www.dmtf.org/")
        assert "copyright" in bundle.licence.lower() or "Creative Commons" in bundle.licence


def test_the_shipped_list_has_robots_txt_read_first_and_a_disallowed_address_is_not_requested() -> None:
    listed = load_sources(paths.sources_file())
    assert listed.robots and listed.robots_open == ()
    requested: list[str] = []

    def transport(url: str, max_bytes: int) -> bytes:
        requested.append(url)
        if url.endswith("/robots.txt"):
            return b"User-agent: primarysource-importer\nDisallow: /invented-closed/\n"
        return b"invented"

    fetcher = new_fetcher(listed.hosts, "redfish", transport, listed.interval, listed.robots, listed.robots_open)
    fetcher._sleep = lambda seconds: None  # no real waiting between requests
    with pytest.raises(LibError, match="disallows /invented-closed/x.pdf"):
        fetcher.get("https://www.dmtf.org/invented-closed/x.pdf", 1000)
    assert requested == ["https://www.dmtf.org/robots.txt"]
    assert fetcher.get("https://www.dmtf.org/invented-open/x.pdf", 1000) == b"invented"


def test_the_shipped_bundle_list_has_robots_txt_read_first_and_a_disallowed_address_is_not_requested() -> None:
    listed = bundles.load(paths.bundles_file())
    assert listed.robots
    requested: list[str] = []

    def transport(url: str, max_bytes: int) -> bytes:
        requested.append(url)
        if url.endswith("/robots.txt"):
            return b"User-agent: primarysource-importer\nDisallow: /invented-closed/\n"
        return b"invented"

    fetcher = schema_fetch.new_fetcher(listed)
    fetcher._transport = transport
    fetcher._sleep = lambda seconds: None  # no real waiting between requests
    with pytest.raises(LibError, match="disallows /invented-closed/x.pdf"):
        fetcher.get("https://www.dmtf.org/invented-closed/x.pdf", 1000)
    assert requested == ["https://www.dmtf.org/robots.txt"]
    assert fetcher.get("https://www.dmtf.org/invented-open/x.pdf", 1000) == b"invented"


def test_a_bundle_without_a_licence_or_with_a_bad_digest_is_refused() -> None:
    entry = '[[bundle]]\nbundle_id="x"\nnumber="N"\ntitle="T"\nversion="1"\nkind="schema"\nurl="https://h/x.zip"\n'
    with pytest.raises(LibError, match="a licence reading is recorded"):
        bundles.parse(entry)
    with pytest.raises(LibError, match="sha256 is 64 hex digits"):
        bundles.parse(entry + 'licence="l"\nsha256="abc"\n')


def test_the_collection_declares_its_prefix_and_server() -> None:
    assert COLLECTION.name == "redfish" and COLLECTION.prefix == "redfish_"
    assert COLLECTION.server == "primarysource.redfish.server:mcp"


# --- a resource --------------------------------------------------------------------------------------------------


def test_a_resource_reads_with_its_required_properties_and_a_line_per_property(home: Path) -> None:
    text = library.read("Widget", home=home)
    assert text.startswith("Widget: a Redfish schema, latest version Widget.v1_2_0")
    assert "Last changed in release 9999.1 of bundle dsp8010." in text
    assert "Versions: v1_0_0 to v1_2_0 (4 files)" in text
    assert "Required (Redfish.Required): @odata.id, Id, Name" in text
    assert "Gloss: integer [read-write, nullable, added v1_1_0, units percent, minimum 0] - How shiny" in text
    assert "Id: string [read-only, required (Redfish.Required)] - The identifier." in text
    assert "Actions.Twirl: action #Widget.Twirl(Turns *, Way (Left, Right)) - This action twirls the widget." in text
    assert "cite: DMTF Redfish DSP9999 9999.1, Widget.v1_2_0 (copyright DMTF) [redfish-schema:Widget," in text


def test_the_latest_version_is_the_highest_not_the_last_in_the_file(home: Path) -> None:
    held = store.Store(home).schemas()["Widget"][1]
    assert [v for v, _ in held.versions] == ["v1_0_0", "v1_0_1", "v1_1_0", "v1_2_0"]
    assert held.latest is not None and held.latest[0] == "v1_2_0"


def test_an_enumeration_in_another_schema_file_is_followed_and_shown_with_its_values(home: Path) -> None:
    text = library.read("Widget§Mood", home=home)
    assert text.startswith("Widget.Mood: enum Mood [read-only, nullable]\nEnumeration defined in Common.Mood.")
    assert "Calm: The widget is calm." in text
    assert "Sleepy (added v1_3_0): Asleep.\n  This value shall indicate the widget is asleep." in text
    assert "This property shall contain the mood." in text


def test_a_local_enumeration_and_a_nested_type_are_walked_by_path(home: Path) -> None:
    assert "Teal: Blue-green." in library.read("widget§Shade", home=home)
    spin = library.read("Widget§Spin.Direction", home=home)
    assert (
        spin.startswith("Widget.Spin.Direction: enum TurnDirection [nullable]")
        and "Right: Turn to the right." in spin
    )
    whole = library.read("Widget§Spin", home=home)
    assert "Spin.Rate: number [read-write, required (Redfish.Required), nullable] - Turns per second." in whole
    other_file = library.read("Widget§Status.Health", home=home)  # a type of Common.json, followed on request
    assert other_file.startswith("Widget.Status.Health: string [read-only, nullable]")


def test_a_link_names_the_resource_it_points_at_and_a_collection_stays_a_resource(home: Path) -> None:
    assert "Owner: link [read-only] - The link to the owner." in library.read("Widget", home=home)
    assert "Members: array of link to Widget" in library.read("WidgetCollection", home=home)


def test_an_action_reads_with_its_parameters_and_their_allowed_values(home: Path) -> None:
    text = library.read("Widget§Actions.Twirl", home=home)
    assert "<Widget URI>/Actions/Widget.Twirl" in text
    assert "Parameter Turns: integer [required]" in text.replace("required (Redfish.Required)", "required")
    assert "Parameter Way: enum TurnDirection" in text and "Left: Turn to the left." in text
    with pytest.raises(LibError, match="has no action Spin") as err:
        library.read("Widget§Actions.Spin", home=home)
    assert "Twirl" in err.value.hint


def test_the_model_reads_required_flags_from_the_owning_definition(home: Path) -> None:
    held = store.Store(home)
    rate = model.find(held, held.main_definition("Widget"), "Spin.Rate")
    assert rate is not None and rate.required and rate.readonly is False
    assert model.find(held, held.main_definition("Widget"), "Spin.Nothing") is None


# --- registries, search, cite, docs -----------------------------------------------------------------------------


def test_a_registry_message_reads_from_the_latest_registry_version(home: Path) -> None:
    text = library.read("Toy.registry§WidgetBroken", home=home)
    assert text.startswith("Toy.WidgetBroken: severity Critical, 1 argument(s) (string)")
    assert "Message: The widget %1 broke." in text and "Resolution: Replace the widget. Then retry." in text
    assert "Toy message registry 1.10.0" in text
    assert "registry 1.10.0" in library.read("Toy.registry", home=home)


def test_search_finds_properties_enumeration_values_actions_and_messages(home: Path) -> None:
    assert "redfish-schema:Widget§Gloss" in library.search("shiny", home=home)
    assert "redfish-schema:Widget§Actions.Twirl" in library.search("twirls", home=home)
    assert "redfish-schema:Widget§Mood" in library.search("Grumpy", home=home)
    assert "redfish-schema:Toy.registry§WidgetBroken" in library.search("invented place", home=home)
    assert library.search("shiny", doc="Toy.registry", home=home).startswith("no matches")


def test_docs_lists_each_schema_with_its_latest_version_and_each_registry(home: Path) -> None:
    text = library.docs(home=home)
    assert "redfish-schema:Widget  v1_2_0  [" in text and "redfish-schema:Toy.registry  1.10.0  [registry" in text
    assert "Common" in library.docs("comm", home=home)


def test_cite_names_the_file_the_zip_and_the_exact_block(home: Path) -> None:
    text = library.cite("Widget§Mood¶2", home=home)
    assert text.startswith("Widget§Mood¶2") and "sha256:" in text
    entry = store.read_record(home)["bundles"]["dsp8010"]
    assert f"sha256:{entry['sha256'][:16]}" in text and "DSP9999 9999.1" in text


def test_errors_name_what_to_do(home: Path, tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no schema Gadget"):
        library.read("Gadget", home=home)
    with pytest.raises(LibError, match="has no property, action or type Nope") as err:
        library.read("Widget§Nope", home=home)
    assert "Gloss" in err.value.hint
    with pytest.raises(LibError) as missing:
        library.read("Widget", home=tmp_path / "empty")
    assert "primarysource redfish schema fetch" in missing.value.as_text()


def test_the_ref_grammar_takes_a_path_an_action_a_registry_and_an_optional_prefix() -> None:
    ref = GRAMMAR.parse("redfish-schema:ComputerSystem§Boot.BootSourceOverrideEnabled¶2")
    assert (ref.doc, ref.section, ref.para) == ("ComputerSystem", "Boot.BootSourceOverrideEnabled", 2)
    assert GRAMMAR.parse("Base.registry§PropertyValueNotInList").doc == "Base.registry"
    assert GRAMMAR.parse("ComputerSystem§Actions.Reset").section == "Actions.Reset"
    with pytest.raises(LibError, match="not a schema ref"):
        GRAMMAR.parse("dsp0266:10-20")


# --- the fetch ---------------------------------------------------------------------------------------------------


def test_a_second_fetch_asks_for_nothing(home: Path) -> None:
    site = Site()
    outcomes = schema_fetch.fetch(home, invented_bundles().bundles, fetcher(site))
    assert {o.status for o in outcomes} == {"unchanged"} and site.asked == []


def test_bytes_that_differ_from_bundles_toml_are_refused_and_nothing_is_written(tmp_path: Path) -> None:
    listed = invented_bundles()
    site = Site({"dsp8010": SCHEMA_ZIP + b"x", "dsp8011": REGISTRY_ZIP})
    outcomes = schema_fetch.fetch(tmp_path / "s", listed.bundles, fetcher(site))
    assert [(o.bundle_id, o.status) for o in outcomes] == [("dsp8010", "failed"), ("dsp8011", "imported")]
    assert "bundles.toml records" in outcomes[0].note and not store.zip_path(tmp_path / "s", "dsp8010").exists()


def test_a_bundle_pinned_only_in_the_record_refuses_changed_bytes_until_repinned(tmp_path: Path) -> None:
    (first,) = [b for b in invented_bundles().bundles if b.kind == "schema"]
    loose = bundles.Bundle(**{**{f: getattr(first, f) for f in first.__slots__}, "sha256": ""})
    schema_fetch.fetch(tmp_path, [loose], fetcher(Site()))
    other = Site({"dsp8010": fx.schema_zip() + b"\0"})
    (done,) = schema_fetch.fetch(tmp_path, [loose], fetcher(other), force=True)
    assert done.status == "changed" and "--repin" in done.note
    (again,) = schema_fetch.fetch(tmp_path, [loose], fetcher(other), force=True, repin=True)
    assert again.status == "imported"


def test_a_file_that_is_not_a_zip_or_holds_no_schemas_is_refused(tmp_path: Path) -> None:
    (first,) = [b for b in invented_bundles().bundles if b.kind == "schema"]
    for body in (b"<html>a bot check</html>", fx.registry_zip()):
        loose = bundles.Bundle(**{**{f: getattr(first, f) for f in first.__slots__}, "sha256": ""})
        (done,) = schema_fetch.fetch(tmp_path, [loose], fetcher(Site({"dsp8010": body})))
        assert done.status == "failed" and not store.zip_path(tmp_path, "dsp8010").exists()


def test_a_stored_zip_that_no_longer_matches_its_record_is_refused(home: Path) -> None:
    store.zip_path(home, "dsp8010").write_bytes(SCHEMA_ZIP + b"tampered")
    with pytest.raises(LibError, match="does not match its recorded sha256") as err:
        library.read("Widget", home=home)
    assert "schema fetch dsp8010 --force" in err.value.as_text()


# --- the tools ---------------------------------------------------------------------------------------------------


def test_the_server_has_the_five_document_tools_and_four_schema_tools(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    from primarysource.redfish.server import SERVER, schema_read

    names = sorted(t.name for t in asyncio.run(SERVER.mcp.list_tools()))
    assert names == [
        "cite",
        "info",
        "outline",
        "read",
        "schema_cite",
        "schema_docs",
        "schema_read",
        "schema_search",
        "search",
    ]
    monkeypatch.setenv("PRIMARYSOURCE_REDFISH_HOME", str(home.parent))
    assert schema_read("Widget§Spin.Rate").startswith("Widget.Spin.Rate: number")

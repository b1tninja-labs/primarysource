"""Redfish QA regressions, each on invented data: a defect found by running real questions through the tools, pinned
with a bundle that holds none of DMTF's text (names such as ComputerSystem and Reset are only the shapes the ranking
and the grammar must handle)."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
import redfish_fixture as fx

from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fsutil import sha256
from primarysource.redfish import paths
from primarysource.redfish.schema import bundles, library, model, render, store
from primarysource.redfish.schema import fetch as schema_fetch
from primarysource.redfish.schema.refs import GRAMMAR, split_doc
from primarysource.refdocs import load_sources

BASE = fx.BASE
IDREF = {"$ref": f"{BASE}odata-v4.json#/definitions/idRef"}
PATTERN = fx.PATTERN
URIS = ["/invented/v1/Gadgets/{GadgetId}", "/invented/v1/Racks/{RackId}/Gadgets/{GadgetId}"]


def gadget_version(minor: int) -> dict[str, Any]:
    """Gadget v1_<minor>_0. v1_1_0 adds Knob (deprecated, with its reason), Secret (write-only), a Level value."""
    levels = ["Low", "High"] if minor == 0 else ["Low", "Medium", "High"]
    props: dict[str, Any] = {
        "@odata.id": {"type": "string"},
        "Id": {"readonly": True, "type": "string", "description": "The identifier."},
        "Name": {"readonly": True, "type": "string", "description": "The name."},
        "Level": {
            "$ref": "#/definitions/Level",
            "readonly": False,
            "description": "How much.",
            "longDescription": "This property shall contain the level, a sentence long enough to be clipped by a "
            "careless reader; the whole of it must come back.",
        },
        "Links": {"$ref": "#/definitions/Links", "description": "The links."},
        "Vault": {
            "$ref": "http://redfish.dmtf.org/schemas/swordfish/v1/Vault.json#/definitions/Vault",
            "readonly": True,
            "description": "The vault.",
            "longDescription": "This property shall contain a link to a resource of type `Vault`.",
        },
        "Actions": {"$ref": "#/definitions/Actions"},
        "Oem": {"$ref": f"{BASE}Resource.json#/definitions/Oem", "description": "The OEM extension property."},
    }
    defs: dict[str, Any] = {
        "Level": {
            "enum": levels,
            "enumDescriptions": {"Low": "Not much.", "Medium": "Some.", "High": "A lot."},
            "enumVersionAdded": {"Medium": "v1_1_0"} if minor else {},
            "type": "string",
        },
        "Links": {
            "properties": {
                "Parts": {
                    "type": "array",
                    "items": {"$ref": f"{BASE}Part.json#/definitions/Part"},
                    "readonly": True,
                    "description": "The parts.",
                },
                "Parts@odata.count": {"$ref": f"{BASE}odata-v4.json#/definitions/count"},
            },
            "type": "object",
        },
        "Spin": {
            "description": "This action spins the gadget.",
            "parameters": {
                "Speed": {"type": "integer", "requiredParameter": True, "description": "How fast."},
                "Quiet": {"type": "boolean", "description": "Whether to be quiet."},
            },
            "type": "object",
        },
        "Stop": {"description": "This action stops it.", "type": "object"},
        "Actions": {
            "properties": {
                "#Gadget.Spin": {"$ref": "#/definitions/Spin"},
                "#Gadget.Stop": {"$ref": "#/definitions/Stop"},
            }
        },
        "Gadget": {
            "description": "The `Gadget` schema is invented.",
            "properties": props,
            "required": ["@odata.id", "Id", "Name"],
            "requiredOnCreate": ["Level"],
            "type": "object",
        },
    }
    if minor >= 1:
        props["Knob"] = {
            "type": "string",
            "readonly": False,
            "versionAdded": "v1_1_0",
            "versionDeprecated": "v1_2_0",
            "deprecated": "This property has been deprecated in favor of `Dial`.",
            "description": "The knob.",
        }
        props["Secret"] = {"type": "string", "writeOnly": True, "versionAdded": "v1_1_0", "description": "A secret."}
        props["Mode"] = {
            "$ref": "#/definitions/Mode",
            "readonly": False,
            "description": "The mode.",
        }
        defs["Mode"] = {
            "enum": ["Fast", "Slow", "Legacy"],
            "enumDeprecated": {"Legacy": "This value has been deprecated in favor of `Slow`."},
            "enumVersionDeprecated": {"Legacy": "v1_2_0"},
            "enumDescriptions": {"Fast": "Quick.", "Slow": "Slowly.", "Legacy": "Old."},
            "type": "string",
        }
    return {"$id": f"{BASE}Gadget.v1_{minor}_0.json", "release": f"9999.{minor}", "definitions": defs}


GADGET_ROOT = {
    "$id": f"{BASE}Gadget.json",
    "definitions": {
        "Gadget": {
            "anyOf": [IDREF, {"$ref": f"{BASE}Gadget.v1_0_0.json#/definitions/Gadget"}],
            "deletable": True,
            "insertable": False,
            "updatable": True,
            "uris": URIS,
            "urisDeprecated": [URIS[1]],
            "description": "root",
        }
    },
}
# A collection is `anyOf` an idRef and the object, and carries its own capabilities.
GADGET_COLLECTION = {
    "$id": f"{BASE}GadgetCollection.json",
    "definitions": {
        "GadgetCollection": {
            "anyOf": [
                IDREF,
                {
                    "description": "The collection of `Gadget` instances.",
                    "patternProperties": PATTERN,
                    "properties": {
                        "@odata.id": {"type": "string"},
                        "Members": {
                            "type": "array",
                            "items": {"$ref": f"{BASE}Gadget.json#/definitions/Gadget"},
                            "readonly": True,
                            "description": "The members of this collection.",
                        },
                        "Members@odata.count": {"$ref": f"{BASE}odata-v4.json#/definitions/count"},
                        "Members@odata.nextLink": {"$ref": f"{BASE}odata-v4.json#/definitions/nextLink"},
                        "Name": {"type": "string", "readonly": True},
                    },
                    "required": ["Members", "Members@odata.count", "@odata.id", "Name"],
                    "type": "object",
                },
            ],
            "deletable": False,
            "insertable": True,
            "updatable": False,
            "uris": ["/invented/v1/Gadgets"],
        }
    },
}
ODATA = {
    "$id": f"{BASE}odata-v4.json",
    "definitions": {
        "count": {"type": "integer", "description": "The number of items in a collection."},
        "nextLink": {"type": "string", "description": "The next set."},
        "idRef": {"properties": {"@odata.id": {"type": "string"}}, "type": "object"},
    },
}


def simple(name: str, props: dict[str, Any], actions: dict[str, str] | None = None) -> dict[str, Any]:
    """A one-version schema `name` with the given properties and actions (name -> description)."""
    defs: dict[str, Any] = {}
    holder: dict[str, Any] = {}
    for action, text in (actions or {}).items():
        defs[action] = {"description": text, "type": "object"}
        holder[f"#{name}.{action}"] = {"$ref": f"#/definitions/{action}"}
    body: dict[str, Any] = {"@odata.id": {"type": "string"}, **props}
    if holder:
        defs["Actions"] = {"properties": holder}
        body["Actions"] = {"$ref": "#/definitions/Actions"}
    defs[name] = {"description": f"The `{name}` schema is invented.", "properties": body, "type": "object"}
    return defs


def registry(version: str, **messages: dict[str, Any]) -> dict[str, Any]:
    return {
        "Id": f"Toy.{version}",
        "Name": "Toy Message Registry",
        "Description": "Invented messages.",
        "RegistryPrefix": "Toy",
        "RegistryVersion": version,
        "Release": "9999.1",
        "Messages": messages,
    }


def schema_zip() -> bytes:
    out = io.BytesIO()
    prefix = "DSP9999_9999.1/json-schema/"
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(prefix + "odata-v4.json", json.dumps(ODATA))
        z.writestr(prefix + "Gadget.json", json.dumps(GADGET_ROOT))
        for minor in (0, 1, 2):
            z.writestr(prefix + f"Gadget.v1_{minor}_0.json", json.dumps(gadget_version(minor)))
        z.writestr(prefix + "GadgetCollection.json", json.dumps(GADGET_COLLECTION))
        error_defs = {
            "Problem": {
                "description": "The payload of a problem.",
                "properties": {
                    "problem": {"$ref": "#/definitions/ProblemContents", "description": "What went wrong."}
                },
                "required": ["problem"],
                "type": "object",
            },
            "ProblemContents": {
                "description": "The contents.",
                "properties": {
                    "code": {"type": "string", "readonly": True, "description": "A code."},
                    "@Message.ExtendedInfo": {"type": "array", "items": IDREF, "description": "More."},
                    "@Redfish.Settings": {"type": "object", "description": "Settings."},
                    "Things@odata.count": {"type": "integer"},
                },
                "required": ["code"],
                "type": "object",
            },
        }
        errors = {"$id": f"{BASE}side-error.v1_0_0.json", "$ref": "#/definitions/Problem", "definitions": error_defs}
        z.writestr(prefix + "side-error.v1_0_0.json", json.dumps(errors))
        z.writestr(prefix + "Part.json", json.dumps({"$id": f"{BASE}Part.json", "definitions": simple("Part", {})}))
        # a core-named and an obscure schema that both have a `Mode` property and a `Reset` action
        for name, mode in (
            ("ComputerSystem", "the mode of the system"),
            ("Obscure", "the mode of the obscure thing"),
        ):
            doc = {
                "$id": f"{BASE}{name}.v1_0_0.json",
                "definitions": simple(
                    name,
                    {"Mode": {"type": "string", "readonly": True, "description": f"This is {mode}."}},
                    {"Reset": "This action restarts the thing."},
                ),
            }
            z.writestr(prefix + f"{name}.v1_0_0.json", json.dumps(doc))
        z.writestr(
            prefix + "Obscure.json",
            json.dumps({"$id": f"{BASE}Obscure.json", "definitions": {}}),
        )
    return out.getvalue()


def registry_zip() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        old = {
            "Description": "Something broke.",
            "Message": "Part %1 broke.",
            "MessageSeverity": "Critical",
            "NumberOfArgs": 1,
            "ParamTypes": ["string"],
            "Resolution": "Replace it.",
        }
        z.writestr("Toy.1.0.0.json", json.dumps(registry("1.0.0", PartBroken=old)))
        new = {
            **old,
            "VersionAdded": "1.0.0",
            "ArgDescriptions": ["The name of the part."],
            "ArgLongDescriptions": ["This argument shall contain the part name."],
            "Example": "Part Cog broke.",
        }
        gone = {**old, "Deprecated": "Use PartBroken instead.", "VersionDeprecated": "1.2.0"}
        z.writestr("Toy.1.2.3.json", json.dumps(registry("1.2.3", PartBroken=new, PartGone=gone)))
        z.writestr("Toy.1.2.0.json", json.dumps(registry("1.2.0", PartBroken=new)))
    return out.getvalue()


SCHEMA = schema_zip()
REGISTRY = registry_zip()


def listed() -> bundles.BundleList:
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
        ("www.dmtf.org",), (one("dsp8010", "schema", SCHEMA), one("dsp8011", "registry", REGISTRY))
    )


@pytest.fixture
def home(tmp_path: Path) -> Path:
    files = {"dsp8010": SCHEMA, "dsp8011": REGISTRY}

    def site(url: str, max_bytes: int) -> bytes:
        return files[url.rsplit("/", 1)[1].removesuffix(".zip")]

    got = Fetcher(("www.dmtf.org",), site, min_interval=0, collection="redfish")
    schema_fetch.fetch(tmp_path / "schema", listed().bundles, got)
    store.Store(tmp_path / "schema").rebuild_index()
    return tmp_path / "schema"


# --- tables and sources -----------------------------------------------------------------------------------------


def test_both_pdfs_keep_their_raw_tables_so_a_table_reads_cell_by_cell() -> None:
    """pdftotext -layout detaches a cell from its row (DSP0266 Table 3 interleaves its columns); `tables` keeps the
    raw text from which `<doc>§table-<n>` reads."""
    for source in load_sources(paths.sources_file()).sources:
        assert source.tables, source.doc_id


# --- refs and versions ------------------------------------------------------------------------------------------


def test_a_version_is_part_of_the_ref_in_the_odata_type_form_or_with_an_at_sign() -> None:
    assert GRAMMAR.parse("ComputerSystem.v1_5_0§Boot").doc == "ComputerSystem.v1_5_0"
    assert GRAMMAR.parse("redfish-schema:Gadget@v1_0_0§Level").doc == "Gadget@v1_0_0"
    assert GRAMMAR.parse("Base.registry@1.15.0§Success").doc == "Base.registry@1.15.0"
    assert split_doc("Gadget.v1_0_0") == ("Gadget", "v1_0_0", False)
    assert split_doc("Gadget@v1_0_0") == ("Gadget", "v1_0_0", False)
    assert split_doc("Base.registry@1.15.0") == ("Base", "1.15.0", True)
    assert split_doc("Base.registry") == ("Base", "", True)
    assert split_doc("Gadget") == ("Gadget", "", False)


def test_an_older_schema_version_reads_with_the_properties_and_values_it_had(home: Path) -> None:
    latest = library.read("Gadget§Level", home=home)
    old = library.read("Gadget.v1_0_0§Level", home=home)
    assert "Medium (added v1_1_0): Some." in latest
    assert "Medium" not in old and "Low: Not much." in old
    assert "Gadget.v1_0_0.Level" in old and "Gadget.v1_0_0, Level" in old  # the title and the citation name it
    assert "redfish-schema:Gadget.v1_0_0§Level" in old
    overview = library.read("Gadget.v1_0_0", home=home)
    assert "version Gadget.v1_0_0" in overview and "Knob" not in overview and "Secret" not in overview
    assert "Knob" in library.read("Gadget", home=home)
    assert "Gadget.v1_0_0.Actions.Spin" in library.read("Gadget@v1_0_0§Actions.Spin", home=home)


def test_a_version_that_does_not_exist_names_the_ones_that_do(home: Path) -> None:
    with pytest.raises(LibError, match="Gadget has no version v1_9_0") as err:
        library.read("Gadget.v1_9_0", home=home)
    assert "v1_0_0" in err.value.hint and "v1_2_0" in err.value.hint
    with pytest.raises(LibError, match="Toy has no version 9.9.9") as reg:
        library.read("Toy.registry@9.9.9", home=home)
    assert "1.0.0" in reg.value.hint and "1.2.3" in reg.value.hint


def test_the_overview_lists_the_last_version_of_each_minor() -> None:
    files = store.SchemaFiles(
        "X", "", tuple((v, f"p{v}") for v in ("v1_0_0", "v1_0_1", "v1_1_0", "v1_1_1", "v1_1_2"))
    )
    assert render.minor_series(files) == ["v1_0_1", "v1_1_2"]


def test_a_registry_version_reads_with_its_own_message_id_and_text(home: Path) -> None:
    latest = library.read("Toy.registry§PartBroken", home=home)
    old = library.read("Toy.registry@1.0.0§PartBroken", home=home)
    assert "Toy message registry 1.2.3" in latest and "MessageId: Toy.1.2.PartBroken" in latest
    assert "Toy message registry 1.0.0" in old and "MessageId: Toy.1.0.PartBroken" in old
    assert "Example: Part Cog broke." in latest and "Example" not in old


# --- registry messages ------------------------------------------------------------------------------------------


def test_a_message_shows_its_argument_descriptions_deprecation_and_version_added(home: Path) -> None:
    text = library.read("Toy.registry§PartBroken", home=home)
    assert "added in registry version 1.0.0" in text
    assert "Argument %1: The name of the part. This argument shall contain the part name." in text
    gone = library.read("Toy.registry§PartGone", home=home)
    assert "deprecated 1.2.0" in gone and "Deprecated: Use PartBroken instead." in gone


def test_the_registry_overview_lists_its_messages_and_its_versions(home: Path) -> None:
    text = library.read("Toy.registry", home=home)
    assert "A MessageId is Toy.1.2.<MessageKey>" in text
    assert "Versions held: 1.0.0 to 1.2.3 (3)" in text
    assert "Messages: PartBroken (Critical, 1 args); PartGone (Critical, 1 args)" in text


# --- collections, URIs, methods ---------------------------------------------------------------------------------


def test_a_collection_that_is_anyof_an_idref_and_an_object_reads_its_members(home: Path) -> None:
    text = library.read("GadgetCollection", home=home)
    assert "The collection of `Gadget` instances." in text
    assert "Members: array of link to Gadget [read-only, required (Redfish.Required)]" in text
    assert "Members@odata.count: integer [required (Redfish.Required)]" in text
    assert "Members@odata.nextLink" in text
    assert "A collection: its resources are the links in Members" in text
    assert "POST to this collection creates a member (insertable)" in text and "URIs: /invented/v1/Gadgets" in text


def test_a_resource_states_its_uris_and_the_methods_its_schema_allows(home: Path) -> None:
    text = library.read("Gadget", home=home)
    assert f"URIs: {URIS[0]}; {URIS[1]}" in text and f"Deprecated URIs: {URIS[1]}" in text
    assert "GET; PATCH (updatable; PUT is optional, dsp0266§6.2); DELETE (deletable)." in text
    assert "POST to this collection" not in text and "Its collection is GadgetCollection." in text


def test_odata_annotations_on_a_links_array_are_not_properties(home: Path) -> None:
    text = library.read("Gadget", home=home)
    assert "Links.Parts: array of link to Part [read-only] - The parts." in text  # links are listed with the resource
    assert "Parts@odata.count" not in text
    assert "Members@odata.count" not in library.read("Gadget", home=home)


def test_a_link_to_a_schema_outside_the_bundle_is_still_a_link(home: Path) -> None:
    """Swordfish schemas live under /schemas/swordfish/v1/ and are not in DSP8010."""
    assert "Vault: link to Vault [read-only] - The vault." in library.read("Gadget", home=home)


# --- property facts ---------------------------------------------------------------------------------------------


def test_a_deprecated_property_says_why_and_since_when(home: Path) -> None:
    line = [ln for ln in library.read("Gadget", home=home).splitlines() if ln.startswith("Knob:")][0]
    assert "deprecated v1_2_0" in line and "DEPRECATED: This property has been deprecated in favor of `Dial`." in line
    one = library.read("Gadget§Knob", home=home)
    assert "Deprecated since v1_2_0: This property has been deprecated in favor of `Dial`." in one


def test_a_write_only_property_is_flagged_and_an_enum_value_keeps_its_deprecation(home: Path) -> None:
    assert "Secret: string [write-only, added v1_1_0]" in library.read("Gadget", home=home)
    mode = library.read("Gadget§Mode", home=home)
    assert "Legacy (deprecated v1_2_0): Old." in mode
    assert "Deprecated: This value has been deprecated in favor of `Slow`." in mode


def test_required_on_create_and_the_long_description_are_kept_whole(home: Path) -> None:
    line = [ln for ln in library.read("Gadget", home=home).splitlines() if ln.startswith("Level:")][0]
    assert "required on create (Redfish.RequiredOnCreate)" in line and "required (Redfish.Required)" not in line
    assert "the whole of it must come back." in library.read("Gadget§Level", home=home)


def test_an_action_without_parameters_and_one_with_a_required_parameter(home: Path) -> None:
    text = library.read("Gadget", home=home)
    assert "Actions.Spin: action #Gadget.Spin(Quiet, Speed *)" not in text  # the order is the file's, not sorted
    assert "Actions.Spin: action #Gadget.Spin(Speed *, Quiet) - This action spins the gadget." in text
    assert "Actions.Stop: action #Gadget.Stop() - This action stops it." in text
    spin = library.read("Gadget§Actions.Spin", home=home)
    assert "Parameter Speed: integer [required (Redfish.Required)]" in spin
    assert "target" in spin and "dsp0266§7.11" in spin


def test_the_oem_extension_point_points_at_the_spec_rules(home: Path) -> None:
    assert "dsp0266§9.8.3" in library.read("Gadget§Oem", home=home)


# --- search ------------------------------------------------------------------------------------------------------


def test_a_property_name_finds_the_core_resource_before_an_obscure_one(home: Path) -> None:
    first = library.search("Mode", home=home).splitlines()[0]
    assert first.startswith("redfish-schema:ComputerSystem§Mode")
    assert "Obscure§Mode" in library.search("Mode", home=home)


def test_a_section_named_for_a_query_word_leads_and_plain_words_name_the_resource(home: Path) -> None:
    assert (
        library.search("Reset", home=home).splitlines()[0].startswith("redfish-schema:ComputerSystem§Actions.Reset")
    )
    hit = library.search("restart the server", home=home).splitlines()[0]
    assert hit.startswith("redfish-schema:ComputerSystem")


def test_the_type_an_action_is_defined_by_is_not_a_second_search_hit(home: Path) -> None:
    lines = library.search("spins the gadget", home=home).splitlines()
    assert any(ln.startswith("redfish-schema:Gadget§Actions.Spin") for ln in lines)
    assert not [ln for ln in lines if ln.startswith("redfish-schema:Gadget§Spin ")]


def test_search_by_uri_finds_the_resource(home: Path) -> None:
    assert library.search("Racks GadgetId", home=home).splitlines()[0].startswith("redfish-schema:Gadget")


# --- docs --------------------------------------------------------------------------------------------------------


def test_docs_says_what_each_entry_is_and_what_it_describes(home: Path) -> None:
    text = library.docs(home=home)
    assert (
        "redfish-schema:Gadget  v1_2_0  [resource, 3 versions] (dsp8010) - The `Gadget` schema is invented." in text
    )
    assert "redfish-schema:GadgetCollection  unversioned  [collection]" in text
    assert (
        "redfish-schema:Toy.registry  1.2.3  [registry, 2 messages, 3 versions] (dsp8011) - Invented messages."
        in text
    )
    assert "redfish-schema:odata-v4" in text  # shared types are listed too, as such
    assert "[shared types" in text


def test_docs_filter_matches_a_summary_and_puts_name_matches_first(home: Path) -> None:
    text = library.docs("gadget", home=home)
    rows = [ln for ln in text.splitlines() if ln.startswith("redfish-schema:")]
    assert rows[0].startswith("redfish-schema:Gadget ") and rows[1].startswith("redfish-schema:GadgetCollection")
    assert library.docs("invented messages", home=home).count("redfish-schema:") == 1


# --- the cross-reference to the data model specification --------------------------------------------------------


def test_the_overview_says_where_the_data_model_specification_describes_it(home: Path) -> None:
    corpus = home.parent / "corpus"
    corpus.mkdir()
    sections = [
        {"id": "6.2", "heading": "Gadget 1.0.0"},
        {"id": "6.2.1", "heading": "Description"},
        {"id": "6.2.3", "heading": "Properties              Type     Attributes Notes"},
        {"id": "6.2.3.1", "heading": "Deeper"},
        {"id": "6.3", "heading": "Other 1.0.0"},
    ]
    (corpus / "index.json").write_text(json.dumps({"documents": [{"doc_id": "dsp0268", "sections": sections}]}))
    text = library.read("Gadget", home=home)
    assert "describes it at dsp0268§6.2 (6.2.1 Description, 6.2.3 Properties)" in text
    assert "dsp0268" not in library.read("GadgetCollection", home=home)


def test_without_the_specification_imported_the_overview_has_no_cross_reference(home: Path) -> None:
    assert "dsp0268" not in library.read("Gadget", home=home)


# --- the model, directly -----------------------------------------------------------------------------------------


def test_a_reference_the_bundle_does_not_hold_is_a_link_only_when_the_text_or_the_path_says_so() -> None:
    class Held:
        def definitions(self, name: str) -> dict[str, Any] | None:
            return None

    link = {
        "$ref": f"{BASE}X.json#/definitions/X",
        "longDescription": "This property shall contain a link to a thing.",
    }
    plain = {"$ref": f"{BASE}X.json#/definitions/X", "longDescription": "This property is a thing."}
    sword = {"$ref": f"{BASE}../swordfish/v1/Y.json#/definitions/Y"}
    swordfish = {"$ref": "http://redfish.dmtf.org/schemas/swordfish/v1/Y.json#/definitions/Y"}
    assert model.resolve(Held(), link, "S").link == "X"
    assert model.resolve(Held(), plain, "S").link == ""
    assert model.resolve(Held(), swordfish, "S").link == "Y"
    assert model.resolve(Held(), sword, "S").link == ""


def test_the_ref_parser_reads_a_swordfish_file_name() -> None:
    assert model.split_ref("http://redfish.dmtf.org/schemas/swordfish/v1/Vault.json#/definitions/Vault", "S") == (
        "Vault",
        "Vault",
    )
    assert model.split_ref("http://redfish.dmtf.org/schemas/v1/Chassis.v1_2_0.json#/definitions/Chassis", "S") == (
        "Chassis",
        "Chassis",
    )


def test_a_schema_whose_resource_is_named_by_its_top_level_ref_and_has_a_hyphenated_name_reads(home: Path) -> None:
    """DSP8010's `redfish-error` has no definition of its own name: the file's `$ref` names the payload."""
    text = library.read("side-error", home=home)
    assert "The payload of a problem." in text and "problem: object ProblemContents" in text
    assert GRAMMAR.parse("side-error.v1_0_0§problem").doc == "side-error.v1_0_0"
    assert "problem.code: string [read-only, required (Redfish.Required)] - A code." in library.read(
        "side-error§problem", home=home
    )


def test_declared_message_and_redfish_annotations_are_properties_but_odata_counts_are_not(home: Path) -> None:
    """`@Message.ExtendedInfo` is what an error response is about; `Things@odata.count` is on every array."""
    text = library.read("side-error§problem", home=home)
    assert "problem.@Message.ExtendedInfo: array" in text and "problem.@Redfish.Settings" in text
    assert "Things@odata.count" not in text
    one = library.read("side-error§problem.@Message.ExtendedInfo", home=home)
    assert one.startswith("side-error.problem.@Message.ExtendedInfo: array")

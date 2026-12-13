"""Curated registries. The mechanism is tested over invented files in a temporary directory; the shipped files get a
structure check only (no row text is quoted here)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.iana import curation, index, reader, store
from primarysource.iana.curation import REF_GRAMMAR


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("PRIMARYSOURCE_READONLY", raising=False)
    shipped = tmp_path / "curated"
    shipped.mkdir()
    monkeypatch.setattr(curation, "DIR", shipped)
    curation.load.cache_clear()
    yield shipped
    curation.load.cache_clear()


def _widgets() -> dict[str, object]:
    return {
        "format": 1,
        "name": "widget-parameters",
        "title": "Widget Parameters",
        "verified": "2031-02-03",
        "sources": ["RFC9901", "RFC9902"],
        "registries": [
            {
                "id": "widget-kinds",
                "title": "Widget Kinds",
                "notes": ["Invented."],
                "records": [
                    {"fields": {"value": "1", "name": "Gear"}, "refs": ["RFC9901§2.1"]},
                    {"fields": {"value": "2", "name": "Cog"}, "refs": ["RFC9902:10-12", "RFC9901§Appendix A"]},
                ],
            }
        ],
    }


def _put(shipped: Path, data: object, name: str = "widget-parameters") -> None:
    (shipped / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    curation.load.cache_clear()


def test_a_curated_file_reads_like_a_registry_and_says_it_is_curated(_isolated: Path) -> None:
    _put(_isolated, _widgets())
    assert "widget-parameters" in store.available()
    assert store.imported() == ()
    text = reader.read("widget-parameters§widget-kinds")
    assert "source: curated from RFC9901, RFC9902" in text
    assert "¶1 value: 1 | name: Gear | refs: RFC9901, Section 2.1" in text
    assert "RFC9902, lines 10-12, RFC9901, Appendix A" in text
    assert "warning: curated: true" in text
    assert 'cite: Curated registry "Widget Kinds" (widget-parameters§widget-kinds, from RFC9901, RFC9902)' in text
    assert "iana.org" not in text
    one = reader.read("widget-parameters§widget-kinds#2")
    assert "Cog" in one and "value 2, verified 2031-02-03" in one
    assert "curated: true" in reader.cite("widget-parameters§widget-kinds#2")


def test_lookup_search_and_listing_serve_curated_files(_isolated: Path) -> None:
    _put(_isolated, _widgets())
    assert "Gear" in reader.lookup("widget-parameters", "1")
    assert "curated: true" in reader.lookup("widget-parameters", "1")
    index.build()
    assert "Cog" in reader.search("cog")
    listing = reader.listing()
    assert "widget-parameters  Widget Parameters  [curated from RFC9901, RFC9902, verified 2031-02-03]" in listing


def test_an_imported_file_hides_a_curated_one_of_the_same_name(_isolated: Path) -> None:
    _put(_isolated, _widgets())
    assert store.is_curated("widget-parameters")
    home = store.home()
    home.mkdir(parents=True)
    (home / "widget-parameters.xml").write_text("<x/>", encoding="utf-8")
    assert not store.is_curated("widget-parameters")


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda d: d.update(format=2), "'format' must be 1"),
        (lambda d: d.update(name="other"), "'name' is"),
        (lambda d: d.update(verified="yesterday"), "YYYY-MM-DD"),
        (lambda d: d.update(sources=[]), "'sources'"),
        (lambda d: d.update(registries=[]), "'registries' is empty"),
        (lambda d: d["registries"][0]["records"][0].pop("refs"), "has no 'refs'"),
        (lambda d: d["registries"][0]["records"][0].update(refs=["RFC9903§1"]), "not in sources"),
        (lambda d: d["registries"][0]["records"][0].update(refs=["RFC9901"]), "is not RFC<n>"),
        (lambda d: d["registries"][0]["records"][0].update(refs=["RFC9901:9-3"]), "is not a ref"),
        (lambda d: d["registries"][0]["records"][0].update(refs=["RFC9901§2¶1"]), "is not RFC<n>"),
        (lambda d: d["registries"][0]["records"][0].update(fields={}), "non-empty 'fields'"),
        (lambda d: d["registries"][0]["records"][0]["fields"].update(name=""), "non-empty text"),
        (lambda d: d["registries"][0].update(id="1bad"), "malformed"),
        (lambda d: d["registries"][0].update(records=[]), "no records"),
    ],
)
def test_a_malformed_file_is_refused_with_a_remedy(_isolated: Path, edit: object, message: str) -> None:
    data = _widgets()
    edit(data)  # type: ignore[operator]
    _put(_isolated, data)
    with pytest.raises(LibError, match="curated registry") as caught:
        reader.read("widget-parameters")
    assert message in str(caught.value)
    assert "primarysource/iana/curated" in caught.value.hint


def test_a_file_that_is_not_json_is_refused(_isolated: Path) -> None:
    (_isolated / "widget-parameters.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(LibError, match="not JSON"):
        curation.load("widget-parameters")


def test_an_unknown_curated_name_lists_the_known_ones(_isolated: Path) -> None:
    _put(_isolated, _widgets())
    with pytest.raises(LibError, match="no curated registry") as caught:
        curation.load("nope")
    assert "widget-parameters" in caught.value.hint


# The shipped data: structure only.


def test_every_shipped_curated_file_is_well_formed_and_every_record_has_an_rfc_ref(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from importlib import resources

    monkeypatch.setattr(curation, "DIR", resources.files("primarysource.iana.curated"))
    curation.load.cache_clear()
    names = curation.names()
    assert "tftp-parameters" in names
    for name in names:
        file, digest = curation.load(name)
        assert len(digest) == 64 and file.curated
        sources = {s.strip() for s in file.curated.split(",")}
        for registry in file.registries:
            assert registry.records, (name, registry.id)
            keys = [r.key for r in registry.records]
            assert len(keys) == len(set(keys)), (name, registry.id)
            for record in registry.records:
                assert record.xrefs, (name, registry.id, record.ordinal)
                for xref in record.xrefs:
                    assert xref.rfc in sources
                    assert xref.fragment


def test_the_shipped_json_refs_match_the_rfc_ref_grammar(monkeypatch: pytest.MonkeyPatch) -> None:
    from importlib import resources

    monkeypatch.setattr(curation, "DIR", resources.files("primarysource.iana.curated"))
    for name in curation.names():
        raw = json.loads(curation.DIR.joinpath(f"{name}.json").read_text("utf-8"))
        count = 0
        for registry in raw["registries"]:
            for record in registry["records"]:
                for ref in record["refs"]:
                    parsed = REF_GRAMMAR.parse(ref)
                    assert parsed.doc in raw["sources"]
                    assert parsed.section is not None or parsed.lines is not None
                    count += 1
        assert count >= len(raw["registries"])


def test_the_tftp_aliases_resolve_to_the_curated_registries(monkeypatch: pytest.MonkeyPatch) -> None:
    from importlib import resources

    monkeypatch.setattr(curation, "DIR", resources.files("primarysource.iana.curated"))
    curation.load.cache_clear()
    assert "name: OACK" in reader.read("tftp-opcode#6")
    assert "curated: true" in reader.read("tftp-error#8")
    assert "blksize" in reader.read("tftp-option#BLKSIZE")
    assert "value: octet" in reader.read("tftp-mode#OCTET")

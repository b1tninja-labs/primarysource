"""Template links, hidden registries, entry sizes and breaks inside a column, over invented registry XML."""

from __future__ import annotations

from pathlib import Path

import pytest
from iana_fixture import HEAD, install

from primarysource.iana import index as iana_index
from primarysource.iana import reader, xmlsafe
from primarysource.iana.model import Registry, RegistryFile, from_tree

NAME = "demo-links"

LINKS = (
    HEAD
    + """<registry xmlns="http://www.iana.org/assignments" id="{name}">
  <title>Gadget Types</title>
  <updated>2031-02-03</updated>
  <registry id="gadgets-a">
    <title>Gadget Alpha</title>
    <range>
      <value>0-255</value>
      <registration_rule>Specification Required</registration_rule>
      <entry_size>16</entry_size>
    </range>
    <record>
      <value>1</value>
      <name>zork</name>
      <file type="template">gadgets-a/zork</file>
      <description>first line<br/>second line</description>
    </record>
    <record>
      <value>2</value>
      <name>plain</name>
      <file type="other">notes.txt</file>
      <description><paragraph>one</paragraph><paragraph>two</paragraph></description>
    </record>
  </registry>
  <registry id="gadgets-b">
    <title>Gadget Beta</title>
    <hide/>
    <record>
      <value>1</value>
      <name>zork-hidden</name>
    </record>
  </registry>
</registry>
"""
)

ONLY_HIDDEN = (
    HEAD
    + """<registry xmlns="http://www.iana.org/assignments" id="{name}">
  <title>Gadget Types</title>
  <registry id="gadgets-c">
    <title>Gadget Gamma</title>
    <hide/>
    <record><value>7</value><name>kept</name></record>
  </registry>
</registry>
"""
)


def _model(body: str = LINKS) -> RegistryFile:
    return from_tree(xmlsafe.parse(body.replace("{name}", NAME).encode(), 1_000_000), NAME)


def _registry(registry_id: str, file: RegistryFile | None = None) -> Registry:
    found = (file or _model()).registry(registry_id)
    assert found is not None
    return found


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.delenv("PRIMARYSOURCE_READONLY", raising=False)
    install(tmp_path, NAME, LINKS.replace("{name}", NAME).encode())
    return tmp_path


def test_a_template_file_is_its_own_column_and_another_file_keeps_its_name() -> None:
    first, second = _registry("gadgets-a").records
    assert first.field("template") == "gadgets-a/zork"
    assert first.field("file") == ""
    assert second.field("file") == "notes.txt"
    assert second.field("template") == ""


def test_hide_and_entry_size_are_kept() -> None:
    file = _model()
    assert [r.hidden for r in file.registries] == [False, False, True]
    assert _registry("gadgets-a", file).ranges[0].entry_size == "16"


def test_breaks_and_paragraphs_inside_a_column_read_as_spaces() -> None:
    first, second = _registry("gadgets-a").records
    assert first.field("description") == "first line second line"
    assert second.field("description") == "one two"


def test_a_file_whose_records_are_all_hidden_still_offers_them() -> None:
    file = _model(ONLY_HIDDEN)
    assert [r.id for r in file.visible_registries()] == ["demo-links", "gadgets-c"]
    assert [r.id for r in _model().visible_registries()] == ["demo-links", "gadgets-a"]


def test_lookup_and_search_skip_a_hidden_registry_unless_it_is_named(home: Path) -> None:
    iana_index.build()
    whole = reader.lookup(NAME, "1", base=home / "iana")
    assert "zork" in whole
    assert "zork-hidden" not in whole
    assert "zork-hidden" not in reader.search("zork", NAME, base=home / "iana")
    assert "zork-hidden" in reader.lookup(f"{NAME}§gadgets-b", "1", base=home / "iana")
    assert "zork-hidden" in reader.read(f"{NAME}§gadgets-b", base=home / "iana")


def test_the_header_and_listing_mark_a_hidden_registry_and_show_the_entry_size(home: Path) -> None:
    assert "hidden" in reader.read(f"{NAME}§gadgets-b", base=home / "iana")
    assert "(entry size 16)" in reader.read(f"{NAME}§gadgets-a", base=home / "iana")
    assert "1 records, hidden" in reader.read(NAME, base=home / "iana")


def test_one_template_record_names_its_url(home: Path) -> None:
    text = reader.read(f"{NAME}§gadgets-a#1", base=home / "iana")
    assert f"template: https://www.iana.org/assignments/{NAME}/gadgets-a/zork" in text

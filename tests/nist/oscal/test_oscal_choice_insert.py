"""A parameter's choices may insert other parameters; invented catalogue, not NIST text."""

from __future__ import annotations

from primarysource.nist.ingest import oscal

NS = "http://csrc.nist.gov/ns/oscal/1.0"

CATALOG = f"""<catalog xmlns="{NS}" uuid="00000000-0000-4000-8000-000000000000">
  <metadata><title>T</title><last-modified>2025-03-04T10:00:00Z</last-modified></metadata>
  <group id="zz"><title>G</title>
    <control id="zz-7.2"><title>Choices</title>
      <param id="zz-7.2_prm_1"><select how-many="one-or-more">
        <choice>organization-defined <insert type="param" id-ref="zz-7.2_prm_2"/></choice>
        <choice>plain choice</choice>
      </select></param>
      <param id="zz-7.2_prm_2"><label>a named action</label></param>
      <part name="statement"><p>Apply <insert type="param" id-ref="zz-7.2_prm_1"/>.</p></part>
    </control>
  </group></catalog>"""


def test_an_insert_inside_a_choice_is_kept_as_its_parameters_label() -> None:
    root = oscal.parse_catalog(CATALOG.encode())
    text, _ = oscal.render_catalog(root)
    assert (
        "Apply [one-or-more: organization-defined [a named action] | plain choice]."
        in text
    )


def test_an_insert_for_an_unlabelled_parameter_falls_back_to_its_id() -> None:
    bare = CATALOG.replace("<label>a named action</label>", "")
    text, _ = oscal.render_catalog(oscal.parse_catalog(bare.encode()))
    assert "organization-defined [zz-7.2_prm_2]" in text


def test_catalog_controls_lists_nested_controls_after_their_parent(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from primarysource.nist.ingest.fetch import oscal_catalogue

    xml = f"""<catalog xmlns="{NS}" uuid="x"><metadata><title>T</title></metadata>
      <group id="g"><control id="a-1"><title> One  title </title>
        <control id="a-1.1"><title>Child</title></control></control>
        <control id="a-2"><title>Two</title></control></group></catalog>"""
    (tmp_path / "pub-oscal.xml").write_text(xml, encoding="utf-8")
    assert oscal_catalogue(tmp_path, "pub") == [("a-1", "One title"), ("a-1.1", "Child"), ("a-2", "Two")]
    assert oscal_catalogue(tmp_path, "missing") is None

"""A parameter's choice that holds an insert renders the inserted parameter's label."""

from __future__ import annotations

from primarysource.nist.ingest import oscal

NS = "http://csrc.nist.gov/ns/oscal/1.0"
CATALOG = f"""<?xml version="1.0" encoding="UTF-8"?>
<catalog xmlns="{NS}" uuid="00000000-0000-4000-8000-000000000002">
  <metadata><title>Tiny</title><last-modified>2025-01-01T00:00:00Z</last-modified></metadata>
  <control id="cm-7.2">
    <title>Choice</title>
    <param id="cm-7.2_prm1"><label>a period</label></param>
    <param id="cm-7.2_prm2">
      <select how-many="one-or-more">
        <choice>prevent program execution</choice>
        <choice>rules authorizing <insert type="param" id-ref="cm-7.2_prm3"/> of software</choice>
        <choice>every <insert type="param" id-ref="cm-7.2_prm1"/></choice>
      </select>
    </param>
    <param id="cm-7.2_prm3"><label>terms and conditions</label></param>
    <part name="statement"><p>Do <insert type="param" id-ref="cm-7.2_prm2"/>.</p></part>
  </control>
</catalog>
""".encode()


def test_an_insert_inside_a_choice_is_named_by_its_parameter_label() -> None:
    text, _ = oscal.render_catalog(oscal.parse_catalog(CATALOG))
    assert (
        "Do [one-or-more: prevent program execution"
        " | rules authorizing [terms and conditions] of software"
        " | every [a period]]."
    ) in text


def test_an_insert_naming_no_parameter_falls_back_to_its_id() -> None:
    broken = CATALOG.replace(b'cm-7.2_prm3"/> of', b'gone"/> of')
    text, _ = oscal.render_catalog(oscal.parse_catalog(broken))
    assert "[gone] of software" in text

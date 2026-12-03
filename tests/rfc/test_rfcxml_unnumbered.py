"""RFCXML sections the text prints without a number, as invented XML of the same shape (RFC 9694's back matter).

A `<references>` element has no `numbered` attribute, so an unnumbered Acknowledgements before it (pn section-6)
is the only sign that the References after it (pn section-7) print unnumbered.
"""

from __future__ import annotations

from primarysource.rfc.index.rfcxml import parse

XML = """<?xml version='1.0' encoding='utf-8'?>
<rfc version="3" number="9999">
  <front><title>Invented</title></front>
  <middle>
    <section anchor="a" pn="section-1"><name>Introduction</name>
      <t pn="section-1-1">Invented text.</t>
    </section>
    <section anchor="s" pn="section-2"><name>Security Considerations</name>
      <t pn="section-2-1">Invented text.</t>
    </section>
    <section anchor="ack" numbered="false" pn="section-3"><name>Acknowledgements</name>
      <t pn="section-3-1">Invented text.</t>
    </section>
  </middle>
  <back>
    <references pn="section-4"><name>References</name>
      <references pn="section-4.1"><name>Normative References</name>
        <reference anchor="X"><front><title>A Title</title></front></reference>
      </references>
    </references>
  </back>
</rfc>
"""

NUMBERED_REFERENCES = XML.replace(
    'numbered="false" pn="section-3"', 'pn="section-3"'
)


def _nums(xml: str) -> dict[str, str]:
    return {s.title: s.sec_num for s in parse(xml, "RFC9999").sections}


def test_references_after_an_unnumbered_section_and_their_children_are_unnumbered() -> None:
    got = _nums(XML)
    assert got["Acknowledgements"] == ""
    assert got["References"] == ""
    assert got["Normative References"] == ""
    assert got["Security Considerations"] == "2"


def test_references_after_a_numbered_section_keep_their_number() -> None:
    got = _nums(NUMBERED_REFERENCES)
    assert got["References"] == "4"
    assert got["Normative References"] == "4.1"

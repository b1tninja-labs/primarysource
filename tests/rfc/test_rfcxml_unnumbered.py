"""rfcxml: an unnumbered References section has a numbered-looking pn and must not take a number.

RFC 9694's References is `pn="section-7"` with no `numbered` attribute, because the pn counts the unnumbered
Acknowledgements before it (`section-6`); the text prints neither number. Found by comparing the text segmenter with
RFCXML (docs/validation.md); it is the only RFC of 1,384 affected. Invented document.
"""

from __future__ import annotations

from primarysource.rfc.index import rfcxml


def _doc(middle: str, back: str) -> str:
    return (
        '<rfc version="3"><front><title>Invented</title></front>'
        f"<middle>{middle}</middle><back>{back}</back></rfc>"
    )


def _section(pn: str, title: str, numbered: bool = True) -> str:
    return f'<section pn="{pn}" numbered="{str(numbered).lower()}"><name>{title}</name><t>Invented.</t></section>'


def _refs(pn: str) -> str:
    return (
        f'<references pn="{pn}"><name>References</name>'
        f'<references pn="{pn}.1"><name>Normative References</name></references>'
        f'<references pn="{pn}.2"><name>Informative References</name></references></references>'
    )


def _nums(xml: str) -> list[tuple[str, str]]:
    return [(s.title, s.sec_num) for s in rfcxml.parse(xml, "rfc0").sections]


def test_references_after_an_unnumbered_section_are_unnumbered() -> None:
    xml = _doc(
        _section("section-1", "Introduction") + _section("section-2", "Security Considerations")
        + _section("section-3", "Thanks", numbered=False),
        _refs("section-4"),
    )
    assert _nums(xml) == [
        ("Introduction", "1"),
        ("Security Considerations", "2"),
        ("Thanks", ""),
        ("References", ""),
        ("Normative References", ""),
        ("Informative References", ""),
    ]


def test_references_that_follow_the_numbered_sections_keep_their_numbers() -> None:
    xml = _doc(_section("section-1", "Introduction") + _section("section-2", "Security Considerations"), _refs("section-3"))
    assert _nums(xml)[2:] == [
        ("References", "3"),
        ("Normative References", "3.1"),
        ("Informative References", "3.2"),
    ]


def test_a_references_element_marked_unnumbered_stays_unnumbered() -> None:
    xml = _doc(
        _section("section-1", "Introduction"),
        '<references pn="section-2" numbered="false"><name>References</name></references>',
    )
    assert _nums(xml)[-1] == ("References", "")

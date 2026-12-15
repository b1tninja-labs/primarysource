"""Searching 802 standards across editions, amendments and families, over invented PDFs built here with pypdf."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pdffixture import make_pdf

from primarysource.errors import LibError
from primarysource.ieee import ieee802_index
from primarysource.ieee.importer import import_pdf

pytest.importorskip("pypdf")


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_IEEE802_HOME", raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")


def _import(tmp_path: Path, *designations: str, text: str = "The sprocket turns.") -> None:
    pdf = tmp_path / "invented.pdf"
    pdf.write_bytes(make_pdf([["5 Sprocket", text]], [("5 Sprocket", 0, 0)]))
    for designation in designations:
        import_pdf(pdf, designation)


def _catalogue(tmp_path: Path, *rows: tuple[str, str, str]) -> None:
    """A stored GET Program catalogue of invented (designation, title, status) rows."""
    items = [
        {"designation": designation, "title": title, "status": status, "number": str(number)}
        for number, (designation, title, status) in enumerate(rows, start=1)
    ]
    path = tmp_path / "ieee802" / "get-program.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items), encoding="utf-8")


def _lines(text: str) -> dict[str, str]:
    """Each hit's designation and the rest of its line, in the order shown."""
    return dict(re.findall(r"^(802[^§#\s]*)[§#]\S+  (.*)$", text, re.MULTILINE))


def test_an_edition_with_a_later_one_imported_ranks_last_and_is_marked(tmp_path: Path) -> None:
    # The old edition says the word more often, so by score alone it would come first.
    _import(tmp_path, "802.1Q-2018", text="Sprocket sprocket sprocket sprocket.")
    _import(tmp_path, "802.1Q-2022", text="The sprocket turns a gasket, slowly and with much other text around it.")
    ieee802_index.build()
    lines = _lines(ieee802_index.search("sprocket"))
    assert list(lines) == ["802.1Q-2022", "802.1Q-2018"]
    assert lines["802.1Q-2018"].endswith("[older edition; later: 802.1Q-2022]")
    assert "[" not in lines["802.1Q-2022"]
    assert all(float(score) > 0 for score in re.findall(r"\(score ([^)]+)\)", "".join(lines.values())))


def test_pages_cover_every_hit_once_with_the_replaced_editions_last(tmp_path: Path) -> None:
    old = [f"802.{n}-2001" for n in (3, 11, 15)]
    new = [f"802.{n}-2009" for n in (3, 11, 15)]
    _import(tmp_path, *old, text="Sprocket sprocket sprocket sprocket.")
    _import(tmp_path, *new)
    ieee802_index.build()
    seen: list[str] = []
    start = 0
    while True:
        text = ieee802_index.search("sprocket", limit=2, start=start)
        seen += _lines(text)
        more = re.search(r"^next: start=(\d+)$", text, re.MULTILINE)
        if more is None:
            break
        start = int(more[1])
    assert sorted(seen) == sorted(old + new)
    assert sorted(seen[:3]) == sorted(new)


def test_a_later_edition_that_is_only_catalogued_marks_but_does_not_demote(tmp_path: Path) -> None:
    _import(tmp_path, "802.1Q-2018", text="Sprocket sprocket sprocket sprocket.")
    _import(tmp_path, "802.3-2022")
    _catalogue(tmp_path, ("802.1Q-2022", "Invented bridges", "Active"), ("802.3-2022", "Invented wire", "Superseded"))
    ieee802_index.build()
    lines = _lines(ieee802_index.search("sprocket"))
    assert list(lines) == ["802.1Q-2018", "802.3-2022"]
    assert lines["802.1Q-2018"].endswith("[older edition; later: 802.1Q-2022]")
    assert lines["802.3-2022"].endswith("[superseded: IEEE lists it as not active]")


def test_amendments_are_labelled_from_the_designation_or_the_catalogue_title(tmp_path: Path) -> None:
    _import(tmp_path, "802.1Q-2022", "802.1Qbv-2015", "802.3dd-2022", "802.1ad-2005", "802.1w-2001", "802.15.4z-2020")
    _catalogue(tmp_path, ("802.1w-2001", "Invented bridges Amendment 2: Invented gears", "Active"))
    ieee802_index.build()
    lines = _lines(ieee802_index.search("sprocket", limit=20))
    marks = {name: line.partition(")")[2].strip() for name, line in lines.items()}
    assert marks == {
        "802.1Q-2022": "",
        "802.1Qbv-2015": "[amendment to 802.1Q]",
        "802.3dd-2022": "[amendment to 802.3]",
        "802.1ad-2005": "[amendment]",
        "802.1w-2001": "[amendment]",
        "802.15.4z-2020": "[amendment to 802.15.4]",
    }


@pytest.mark.parametrize(
    ("standard", "expected"),
    [
        ("802.3", {"802.3-2022", "802.3dd-2022", "802.3.1-2024"}),
        ("IEEE Std 802.3", {"802.3-2022", "802.3dd-2022", "802.3.1-2024"}),
        ("802.30", {"802.30-2001"}),
        ("802.1", {"802.1Q-2022", "802.1Qbv-2015", "802.1AB-2016"}),
        ("802.1q", {"802.1Q-2022", "802.1Qbv-2015"}),
        ("802.3dd-2022", {"802.3dd-2022"}),
    ],
)
def test_standard_takes_an_edition_or_a_family(tmp_path: Path, standard: str, expected: set[str]) -> None:
    _import(tmp_path, "802.3-2022", "802.3dd-2022", "802.3.1-2024", "802.30-2001")
    _import(tmp_path, "802.1Q-2022", "802.1Qbv-2015", "802.1AB-2016")
    ieee802_index.build()
    assert set(_lines(ieee802_index.search("sprocket", limit=20, standard=standard))) == expected


@pytest.mark.parametrize("standard", ["802.5", "802.1A", "802.3-2008", "bridges"])
def test_a_standard_that_names_nothing_imported_lists_what_is(tmp_path: Path, standard: str) -> None:
    _import(tmp_path, "802.1AB-2016", "802.3-2022")
    ieee802_index.build()
    with pytest.raises(LibError, match="not an imported 802 standard or family") as refused:
        ieee802_index.search("sprocket", standard=standard)
    assert refused.value.hint == "imported: 802.1AB-2016, 802.3-2022"

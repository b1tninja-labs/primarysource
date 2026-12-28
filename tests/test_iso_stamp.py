"""The buyer's licence stamp is removed from titles and text. Every name, number and sentence here is invented."""

from __future__ import annotations

from typing import Any

import pytest

from primarysource.identify import Probe
from primarysource.iso.identify import cover_title, useful_title
from primarysource.iso.stamp import unstamp, unstamp_extraction

CUSTOMER = "Customer: Ada Example - Company: None - Licence: 1 single user."
ORDER = "Order No.: WS-2000-000001 - IMPORTANT: This file is copyright of IEC, Geneva, Switzerland."
RIGHTS = (
    "All rights reserved - This file is subject to a licence agreement - Enquiries to Email: a@example.org"
    " - Tel.: +00 0"
)
STAMP = (CUSTOMER, ORDER, RIGHTS)


@pytest.mark.parametrize(
    "line",
    [
        *STAMP,
        " ".join(STAMP),
        "Customer: Ada Example - Company: None - Licence\x08﻿ : 1 single user.",
        "Licensed to Ada Example (a@example.org) ISO Store Order: OP-1 license #1/ Downloaded: 2000-01-01",
        "Single user licence only, copying and networking prohibited.",
        "Ada Example - Company:",
        "Licensed to Ada Example (a@example.org)",
        "ISO Store Order: OP-1 license #1/ Downloaded: 2000-01-01",
        "0Customer:0Ada EXAMPLE - 0Com0pany: None - Licence: 1 single us©er.",
        "Customer:©XY1Z2 Ada/Example-None:Licen-ce: 1 single user. a",
    ],
)
def test_a_stamp_line_is_removed(line: str) -> None:
    assert unstamp(f"A widget shall turn.\n{line}\nIt shall stop.") == "A widget shall turn.\nIt shall stop."


def test_text_joined_to_a_stamp_is_kept() -> None:
    assert unstamp(f"A widget shall turn. {CUSTOMER} It shall stop.") == "A widget shall turn. It shall stop."


@pytest.mark.parametrize(
    "stamp",
    [
        "Customer:Ada&Example.",
        "Customer: Ada-Example.",
        "C1u2stomer: Ada-Ex Ample.",
        "Customer: Ada ExA1m2ple-3No4ne - Licence: 1 single u5s6er.",
    ],
)
def test_a_stamp_joined_to_a_number_is_cut(stamp: str) -> None:
    assert unstamp(f"A widget shall turn 9{stamp}\nIt shall stop.") == "A widget shall turn 9\nIt shall stop."


@pytest.mark.parametrize(
    "line",
    ["In order not to stop, the widget turns.", "All rights reserved.", "The customer: a party that buys widgets."],
)
def test_ordinary_text_is_untouched(line: str) -> None:
    assert unstamp(line) == line


def test_an_extraction_is_cleaned_in_every_field() -> None:
    raw: dict[str, Any] = {
        "title": f"Widgets {CUSTOMER}",
        "pages": 1,
        "sections": [{"title": f"1 Scope {CUSTOMER}", "text": ORDER}],
    }
    cleaned = unstamp_extraction(raw)
    assert cleaned == {"title": "Widgets", "pages": 1, "sections": [{"title": "1 Scope", "text": ""}]}
    assert raw["title"].endswith(CUSTOMER)


def _cover(*lines: str) -> str:
    return cover_title(Probe(name="x.pdf", pages=("\n".join(lines),)))


@pytest.mark.parametrize("date", ["2000-01", "2000-01-15", "1992-l O-l 5"])
def test_a_title_below_a_date_ends_before_the_stamp(date: str) -> None:
    assert _cover("INTERNATIONAL", "STANDARD", "First edition", date, "Widget handling", *STAMP) == "Widget handling"


def test_a_title_ends_at_a_french_title_without_accents() -> None:
    cover = ["First edition", "2000-01", "Widget handling"]
    for french in ("Technologies de /'information - Trucs", "Informatique en nuage"):
        assert _cover(*cover, french) == "Widget handling"


def test_a_title_above_the_edition_is_found_under_a_stamp() -> None:
    cover = ["Widget handling", "Technologies de l'information", "INTERNATIONAL STANDARD", "First edition", "2000-01"]
    assert _cover(*cover, *STAMP) == "Widget handling"


@pytest.mark.parametrize(
    "title",
    ["﻿ISO/IEC TR 9999:2000﻿", "ISO/IEC TC /SC  N ", f"Widgets {CUSTOMER}"],
)
def test_metadata_that_is_not_a_title_is_refused(title: str) -> None:
    assert not useful_title(title, "ISO/IEC 9999:2000")

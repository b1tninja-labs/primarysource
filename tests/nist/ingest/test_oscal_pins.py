"""ns.oscal_pin_check: the drift comparison, offline. The head commit is passed in (invented here)."""

from __future__ import annotations

import pytest

from primarysource.errors import LibError
from primarysource.nist.ingest.oscal import OscalSource, load_oscal_sources
from primarysource.nist.ingest.oscal_pins import format_pin_drift, pin_drift
from primarysource.nist.paths import PACKAGE_DATA

OLD = "a" * 40
NEW = "b" * 40


def _source(doc_id: str, commit: str) -> OscalSource:
    return OscalSource(doc_id, "u", "n", "t", "2026-01", "final", commit, "c" * 40)


def test_pins_behind_the_head_are_named() -> None:
    drift = pin_drift([_source("x-oscal", OLD), _source("y-oscal", NEW)], NEW)
    assert drift.drifted
    assert drift.behind == ("x-oscal",)
    assert drift.current == ("y-oscal",)
    assert format_pin_drift(drift) == "behind: x-oscal\n1 of 2 pinned catalogues are at bbbbbbbb"


def test_pins_all_at_the_head_do_not_drift() -> None:
    assert not pin_drift([_source("x-oscal", NEW)], NEW.upper()).drifted


def test_a_head_that_is_not_a_commit_id_is_an_error_naming_the_remedy() -> None:
    with pytest.raises(LibError) as raised:
        pin_drift([], "main")
    assert "sha" in raised.value.hint


def test_the_shipped_pins_are_read_and_a_new_head_reports_every_one_behind() -> None:
    sources = load_oscal_sources(PACKAGE_DATA / "sources.toml")
    assert len(sources) == 10
    drift = pin_drift(sources, NEW)
    assert len(drift.behind) == len(sources)
    assert pin_drift(sources, sources[0].commit).current

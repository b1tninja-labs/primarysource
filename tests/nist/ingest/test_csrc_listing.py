"""What `discover_nist` writes is the file `status` reads (ns.csrc_listing). The pages are invented."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.nist import catalogue
from primarysource.nist.ingest import discover_nist
from primarysource.nist.paths import PACKAGE_DATA


def listing_row(n: int, series: str, number: str, state: str, date: str, href: str) -> str:
    return (
        f'<tr id="result-{n}"><td id="pub-series-{n}">{series}</td><td id="pub-number-{n}">{number}</td>'
        f'<td><a href="{href}" id="pub-title-link-{n}">Invented &amp; title</a></td>'
        f'<td id="pub-status-{n}">{state}</td><td id="pub-release-date-{n}">{date}</td></tr>'
    )


PAGES = {
    "FIPS": listing_row(1, "FIPS", "999-1", "Withdrawn", "6/01/1999", "/pubs/fips/999-1/final"),
    "SP": listing_row(2, "SP", "800-999 Rev. 1", "Final", "3/01/2010", "/pubs/sp/800/999/r1/final"),
}
DETAIL = (
    '<a href="https://example.invalid/r1.pdf" id="pub-local-download-link">PDF</a>'
    "<p>Date Published: March 2010 Supersedes: SP 800-998 (1/05/2001)</p><p>Author(s) Nobody</p>"
)


def test_the_written_listing_is_the_one_status_reads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fetch_text(url: str) -> str:
        if "series-lg=" not in url:
            return DETAIL
        return PAGES["FIPS" if "series-lg=FIPS" in url else "SP"]

    assert catalogue.CATALOGUE == PACKAGE_DATA / "nist-catalog.json"
    monkeypatch.setattr(discover_nist, "fetch_text", fetch_text)
    monkeypatch.setattr(discover_nist, "PACKAGE_DATA", tmp_path)
    assert discover_nist.main([]) == 0
    monkeypatch.setattr(catalogue, "CATALOGUE", tmp_path / "nist-catalog.json")

    current = catalogue.status("800-999")
    assert "SP 800-999 Rev. 1 | Final | 3/01/2010 | - | https://csrc.nist.gov/pubs/sp/800/999/r1/final" in current
    assert "FIPS 999-1 | Withdrawn | 6/01/1999" in catalogue.status("FIPS 999-1", "Withdrawn")
    assert f"cite: CSRC publications listing, {discover_nist.BASE}/publications/search?" in current
    entries = catalogue.load_catalogue()["entries"]
    assert [(e["title"], e["reason"]) for e in entries] == [
        ("Invented & title", "status Withdrawn"),
        ("Invented & title", "final and current"),
    ]

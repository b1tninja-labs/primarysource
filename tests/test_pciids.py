"""The pciids parser, importer and readers over the invented file."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from pciids_fixture import DIGEST, PIN, SAMPLE, FakeTransport, install

from primarysource import registry
from primarysource.errors import LibError
from primarysource.pciids import COLLECTION, importer, tools
from primarysource.pciids.importer import Response, import_pciids
from primarysource.pciids.parse import parse, parse_ref

NO_SLEEP: dict[str, object] = {"sleep": lambda _s: None}


def run(base: Path, transport: FakeTransport | None = None, **kwargs: object) -> importer.Outcome:
    kwargs.setdefault("pin", PIN)
    return import_pciids(base=base, transport=transport or FakeTransport(), **NO_SLEEP, **kwargs)  # type: ignore[arg-type]


@pytest.fixture
def base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.delenv("PRIMARYSOURCE_READONLY", raising=False)
    return install(tmp_path)


def test_the_parser_places_vendors_devices_two_word_subsystems_and_classes() -> None:
    ids = parse(SAMPLE)
    assert ids.problem_count == 0 and ids.version == "2099.01.02" and ids.date == "2099-01-02 03:04:05"
    assert ids.counts() == {
        "vendor": 2,
        "device": 3,
        "subsystem": 2,
        "class": 3,
        "subclass": 2,
        "programming interface": 2,
    }
    sub = ids.get("vendor", ("0001", "0002", "0a0a", "0003"))
    assert sub is not None and sub.name == "Frobnicator 2000 on a Sprocket card" and sub.level_name == "subsystem"
    assert sub.ref == "pciids:0001:0002:0a0a:0003"
    assert ids.get("vendor", ("0a0a",)) is not None, "an upper-case id is lower-cased"
    assert [k.name for k in ids.kids(ids.get("vendor", ("0001", "0002")) or sub)] == [
        "Frobnicator 2000 on a Sprocket card",
        "Frobnicator 2000 OEM",
    ]
    assert ids.get("class", ("06", "04", "01")).name == "Subtractive decode"  # type: ignore[union-attr]


def test_a_line_that_cannot_be_placed_is_a_problem_not_a_guess() -> None:
    ids = parse(
        b"\t0009  orphan before any vendor\n0001  Gizmo\n\t\t0001  one word where a subsystem needs two\n"
        b"\t0002 0003  two words on a device\nzzzz  not hex\n"
    )
    assert [p.line for p in ids.problems] == [1, 3, 4, 5]
    assert list(ids.entries) == [("vendor", ("0001",))]


def test_a_ref_names_one_entry_or_is_refused() -> None:
    assert parse_ref("pciids:8086:1237") == ("vendor", ("8086", "1237"))
    assert parse_ref("8086:1237:1AF4:1100") == ("vendor", ("8086", "1237", "1af4", "1100"))
    assert parse_ref("pciids:class/06/04") == ("class", ("06", "04"))
    for bad in ("pciids:8086:1237:1af4", "pciids:class/6", "pciids:xyz", "8086:"):
        with pytest.raises(LibError):
            parse_ref(bad)


def test_the_pinned_snapshot_installs_exactly_as_served_one_request_with_an_agent(tmp_path: Path) -> None:
    root = tmp_path / "pciids"
    transport = FakeTransport()
    out = run(root, transport)
    assert out.status == "fetched" and out.pinned and out.sha256 == DIGEST and out.requests == 1
    assert (root / "pci.ids").read_bytes() == SAMPLE
    record = json.loads((root / "manifest.json").read_text(encoding="utf-8"))["file"]
    assert record["licence"] == "GPL-2.0-or-later OR BSD-3-Clause" and record["counts"]["vendor"] == 2
    url, headers = transport.calls[0]
    assert url.startswith("https://") and headers["User-Agent"].startswith("primarysource-pciids/")
    assert headers["Accept-Encoding"] == "gzip" and "If-None-Match" not in headers
    again = run(root, FakeTransport())
    assert again.status == "unchanged"


def test_another_snapshot_needs_latest_and_a_damaged_pinned_one_is_refused(tmp_path: Path) -> None:
    newer = SAMPLE.replace(b"2099.01.02", b"2099.02.03").replace(b"Gizmo Works", b"Gizmo Works II")
    with pytest.raises(LibError) as refused:
        run(tmp_path / "a", FakeTransport(newer))
    assert "--latest" in str(refused.value.hint)
    assert not (tmp_path / "a" / "pci.ids").exists(), "nothing is written on a refusal"
    assert run(tmp_path / "a", FakeTransport(newer), latest=True).status
    damaged = SAMPLE.replace(b"Gizmo Works", b"Gizmo Wurks")
    with pytest.raises(LibError, match="damaged or altered"):
        run(tmp_path / "b", FakeTransport(damaged))


def test_a_gzip_reply_is_decompressed_with_a_ceiling() -> None:
    assert importer.gunzip(gzip.compress(SAMPLE)) == SAMPLE
    with pytest.raises(LibError, match="not"):
        importer.gunzip(b"plain text claiming gzip")
    bomb = gzip.compress(b"\0" * (importer.MAX_BYTES + 10))
    assert len(importer.gunzip(bomb)) == importer.MAX_BYTES + 1, "cut off one byte over, then refused by size"


def test_a_source_that_answers_500_falls_through_to_the_mirror(tmp_path: Path) -> None:
    first, second = importer.SOURCES
    transport = FakeTransport(plan={first: Response(500, {}, b"")})
    out = run(tmp_path / "pciids", transport)
    assert out.url == second and out.requests == 2


def test_lookup_shows_a_subsystem_its_device_and_vendor_and_cites_the_snapshot(base: Path) -> None:
    out = tools.lookup("pciids:0001:0002:0a0a:0003")
    assert out.startswith("pciids:0001:0002:0a0a:0003  Frobnicator 2000 on a Sprocket card  [subsystem]")
    assert "within: pciids:0001  Gizmo Works  [vendor]" in out and "within: pciids:0001:0002  Frobnicator 2000" in out
    assert "cite: PCI ID Database pci.ids 2099.01.02 (2099-01-02 03:04:05)" in out
    listing = tools.lookup("pciids:0001:0002")
    assert "  pciids:0001:0002:0001:0004  Frobnicator 2000 OEM" in listing


def test_lookup_of_a_missing_entry_names_its_parent_and_the_search_tool(base: Path) -> None:
    with pytest.raises(LibError) as under:
        tools.lookup("pciids:0001:0099")
    assert "Gizmo Works" in str(under.value.message) and "pciids_lookup('pciids:0001')" in str(under.value.hint)
    with pytest.raises(LibError, match="not in pci.ids"):
        tools.lookup("pciids:ffff")


def test_search_matches_names_through_the_vendor_and_the_subsystem_vendor(base: Path) -> None:
    hits = tools.search("gizmo frobnicator")
    assert "pciids:0001:0002  Gizmo Works / Frobnicator 2000" in hits
    assert "no entry matches" in tools.search("nonesuch")
    by_subvendor = tools.search("sprocket", section="vendor")
    assert "pciids:0001:0002:0a0a:0003" in by_subvendor and "pciids:0a0a:0001" in by_subvendor
    assert "pciids:class/06" not in by_subvendor
    with pytest.raises(LibError, match="unknown section"):
        tools.search("x", section="hut")


def test_classify_reads_three_bytes_apart_or_together(base: Path) -> None:
    apart = tools.classify("06", "04", "01")
    assert "pciids:class/06  Bridge  [class]" in apart and "pciids:class/06/04/01  Subtractive decode" in apart
    assert tools.classify("0x060401").splitlines()[:3] == apart.splitlines()[:3]
    assert "pciids:class/06/04" in tools.classify("0604")
    with pytest.raises(LibError):
        tools.classify("ee")


def test_the_collection_is_registered_with_its_prefix() -> None:
    assert registry.BUILTIN["pciids"].startswith("primarysource.pciids:COLLECTION")
    assert COLLECTION.prefix == "pciids_" and COLLECTION.name == "pciids"

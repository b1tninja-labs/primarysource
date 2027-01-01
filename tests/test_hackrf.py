"""The `hackrf` collection over invented RST. No HackRF text anywhere."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource.hackrf import catalogue as hackrf
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library

PAGE = """Updating firmware
=================

Flash the invented image.

Recovering
----------

Hold the invented button.
"""


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_the_pin_is_a_commit_with_a_digest_and_the_licence_names_copying() -> None:
    [tree] = hackrf.SPEC.trees
    [pin] = tree.pins
    assert len(pin.commit) == 40 and pin.files_sha256 and len(pin.files_sha256) == 64
    assert all(pin.commit in s.url for s in pin.sources)
    assert hackrf.SPEC.licence.spdx == "GPL-2.0-only"
    assert "COPYING" in hackrf.SPEC.licence.evidence
    assert hackrf.SPEC.prefix == "hackrf_" and "Loop:" in hackrf.SPEC.instructions


def test_rst_files_become_documents_named_by_stem() -> None:
    tree = hackrf.SPEC.trees[0]
    assert tree.include("updating_firmware.rst") and not tree.include("notes.txt")
    build = tree.build({"updating_firmware.rst": PAGE.encode()}, hackrf.PIN)
    docs = {d.id: d for d in build.docs}
    assert list(docs) == ["updating_firmware"]
    assert "invented image" in docs["updating_firmware"].sections[0].units[0] or any(
        "invented image" in u for s in docs["updating_firmware"].sections for u in s.units
    )


def test_import_reads_and_cites_through_an_injected_transport(tmp_path: Path) -> None:
    tree = hackrf.SPEC.trees[0]
    source = tree.pins[0].sources[0]
    url = "https://forge.invalid/hackrf.tar.gz"
    members = {"docs/source/updating_firmware.rst": PAGE.encode()}
    pin = replace(
        tree.pins[0],
        files_sha256=fetch.manifest_digest({"updating_firmware.rst": PAGE.encode()}),
        sources=(replace(source, url=url),),
    )
    spec = replace(hackrf.SPEC, trees=(replace(tree, pins=(pin,)),))
    library = Library(spec, tmp_path)
    library.import_edition(opener=opener_for({url: make_tar(members, prefix="hackrf-1/")}), throttle=no_wait())
    text = library.read("updating_firmware")
    assert "invented image" in text
    assert "GPL-2.0" in library.cite("updating_firmware")

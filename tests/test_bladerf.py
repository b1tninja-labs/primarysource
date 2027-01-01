"""The `bladerf` collection over invented Markdown. No bladeRF text."""

from __future__ import annotations

from primarysource.bladerf import catalogue as bladerf

README = b"# Invented radio\n\n## Setup\n\nPlug in the invented board.\n"


def test_selected_markdown_becomes_documents() -> None:
    assert bladerf.include("README.md") and bladerf.include("doc/packaging.md")
    assert not bladerf.include("hdl/fpga/ip/analogdevicesinc/README-adi.md")
    build = bladerf.build({"README.md": README, "doc/packaging.md": README}, bladerf.PIN)
    docs = {d.id: d for d in build.docs}
    assert sorted(docs) == ["README", "doc-packaging"]

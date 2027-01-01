"""The `uhd` collection over invented Markdown and Doxygen pages. No UHD text."""

from __future__ import annotations

from primarysource.uhd import catalogue as uhd

MD = b"# Invented FPGA\n\nBuild the invented image.\n"
DOX = b"/*! \\page page_dev Invented Device\n\n\\section sec_use Usage\n\nOpen the invented device.\n*/\n"


def test_markdown_and_dox_pages_are_read() -> None:
    assert uhd.include("host/docs/06_fpga.md") and uhd.include("host/docs/02_devices.dox")
    assert not uhd.include("fpga/usrp3/README.md")
    build = uhd.build({"host/docs/06_fpga.md": MD, "host/docs/02_devices.dox": DOX}, uhd.PIN)
    docs = {d.id: d for d in build.docs}
    assert "06_fpga" in docs and "02_devices" in docs
    assert docs["02_devices"].title == "Invented Device"

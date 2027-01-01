"""The `gnuradio` collection over invented man pages and GRC YAML. No GNU Radio text."""

from __future__ import annotations

from primarysource.gnuradio import catalogue as gnuradio

MAN = b""".TH gnuradio-companion 1
.SH NAME
gnuradio-companion \\- invent a flowgraph
.SH OPTIONS
.TP
.B \\-h
Show help.
"""
BLOCK = b"""id: invented_add_xx
label: Add
documentation: |-
  Adds invented streams.
file_format: 1
"""


def test_man_templates_and_block_yaml_are_read() -> None:
    assert gnuradio.include("docs/man/gnuradio-companion.1.in")
    assert gnuradio.include("gr-blocks/grc/invented_add_xx.block.yml")
    assert not gnuradio.include("docs/man/gr-perf-monitorx.1.in")
    build = gnuradio.build(
        {"docs/man/gnuradio-companion.1.in": MAN, "gr-blocks/grc/invented_add_xx.block.yml": BLOCK},
        gnuradio.PIN,
    )
    docs = {d.id: d for d in build.docs}
    assert "gnuradio-companion" in docs and "invented_add_xx" in docs
    assert docs["invented_add_xx"].title == "Add"

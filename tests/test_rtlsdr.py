"""The `rtlsdr` collection over invented man pages and headers. No rtl-sdr text."""

from __future__ import annotations

from primarysource.rtlsdr import catalogue as rtlsdr

MAN = b""".TH rtl_widget 1
.SH NAME
rtl_widget \\- invent a widget
.SH DESCRIPTION
The invented tool writes widgets.
"""
HEADER = b"""/*!
 * Open an invented radio.
 */
int radio_open(void);
"""


def test_man_pages_and_headers_are_selected_and_read() -> None:
    assert rtlsdr.include("debian/rtl_widget.1")
    assert rtlsdr.include("include/rtl-sdr.h")
    assert not rtlsdr.include("src/librtlsdr.c")
    build = rtlsdr.build(
        {"debian/rtl_sdr.1": MAN.replace(b"rtl_widget", b"rtl_sdr"), "include/rtl-sdr.h": HEADER}, rtlsdr.PIN
    )
    docs = {d.id: d for d in build.docs}
    assert "rtl_sdr" in docs and "rtl-sdr.h" in docs
    assert any(s.title == "radio_open" for s in docs["rtl-sdr.h"].sections)

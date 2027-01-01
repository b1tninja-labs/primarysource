"""The `soapysdr` collection over invented README and headers. No SoapySDR text."""

from __future__ import annotations

from primarysource.soapysdr import catalogue as soapysdr

README = b"# Invented Soapy\n\nA vendor neutral invented API.\n"
HEADER = b"""/*!
 * Open an invented device.
 */
int soapy_open(void);
"""


def test_readme_and_headers_are_read() -> None:
    assert soapysdr.include("README.md") and soapysdr.include("include/SoapySDR/Device.hpp")
    assert not soapysdr.include("lib/Device.cpp")
    build = soapysdr.build({"README.md": README, "include/SoapySDR/Device.hpp": HEADER}, soapysdr.PIN)
    docs = {d.id: d for d in build.docs}
    assert "README" in docs and "Device.hpp" in docs
    bare = soapysdr.build({"include/SoapySDR/Config.h": b"#pragma once\n#define SOAPY_VERSION 1\n"}, soapysdr.PIN)
    assert "SOAPY_VERSION" in bare.docs[0].sections[0].units[0]

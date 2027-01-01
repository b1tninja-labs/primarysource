"""Readers added for SDR documentation: Doxygen pages, GRC YAML, C headers with Doxygen comments. Invented text."""

from __future__ import annotations

from primarysource.pkgdocs.readers.cheader import read_cheader
from primarysource.pkgdocs.readers.dox import read_dox
from primarysource.pkgdocs.readers.grcyaml import read_grcyaml

DOXY_HEADER = b"""/*!
 * \\brief Open an invented radio.
 *
 * \\param dev the device handle
 * \\return 0 on success
 */
int radio_open(void *dev);

/*!
 * \\fn int radio_close(void *dev)
 * Close the invented radio.
 */
int radio_close(void *dev);
"""

DOX = b"""/*! \\page page_widget Invented Widget Module

\\tableofcontents

Intro paragraph about widgets.

\\section sec_open Opening

Call the open function.

\\subsection sub_close Closing

Call the close function.
*/
"""

BLOCK = b"""id: invented_add_xx
label: Add
parameters:
- id: n
  label: Count
  dtype: int
inputs:
- domain: stream
  dtype: float
outputs:
- domain: stream
  dtype: float
documentation: |-
  Adds invented streams.
file_format: 1
"""


def test_a_doxygen_header_is_titled_by_the_c_function_or_the_fn_command() -> None:
    doc = read_cheader(DOXY_HEADER, "radio.h")
    titles = [s.title for s in doc.sections]
    assert "radio_open" in titles
    assert "radio_close" in titles
    opened = next(s for s in doc.sections if s.title == "radio_open")
    assert any("Open an invented radio" in u for u in opened.units)


def test_a_doxygen_page_is_cut_on_page_section_and_subsection() -> None:
    doc = read_dox(DOX, "widget")
    assert doc.title == "Invented Widget Module"
    titles = [s.title for s in doc.sections]
    assert "Opening" in titles and "Closing" in titles
    opening = next(s for s in doc.sections if s.title == "Opening")
    assert opening.anchor == "sec_open"
    assert any("Call the open function" in u for u in opening.units)


def test_a_grc_block_keeps_its_label_documentation_and_ports() -> None:
    doc = read_grcyaml(BLOCK, "invented_add_xx")
    assert doc.title == "Add"
    by_title = {s.title: s.units for s in doc.sections}
    assert "Adds invented streams." in by_title["Documentation"][0]
    assert any("id: n" in u and "label: Count" in u for u in by_title["Parameters"])
    assert any("dtype: float" in u for u in by_title["Inputs"])

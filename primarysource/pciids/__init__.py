"""The PCI ID database: vendors, devices, subsystems and device classes from the `pci.ids` file.

One collection, `pciids`. The file is published by the PCI ID Project (pci-ids.ucw.cz), which says its contents
"can be distributed under the terms of either the GNU General Public License (version 2 or later) or of the
3-clause BSD License" and that the copyright covers only the aggregation and formatting (docs/pciids.md has the
URL and date). It is not PCI-SIG's text. It names the vendor, device and class codes that the PCI specifications
define the registers for.

Standard library only. `primarysource pciids import` fetches the file (`importer.py`); `server.py` needs `mcp`
and is imported only when served (`primarysource mcp --collection pciids`); `primarysource pciids ...` runs
`cli.py`.
"""

from __future__ import annotations

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pciids.parse import format_ref, parse_ref
from primarysource.refs import Ref
from primarysource.registry import Collection


class PciidsRefs:
    """The collection's `RefParser`. A ref names one entry, so the core's `Ref` carries `pciids` in `doc` and the
    entry's ids in `section`: `pciids:8086:1237` is doc `pciids`, section `8086:1237`; `pciids:class/06/04` is doc
    `pciids`, section `class/06/04`."""

    def parse(self, text: str) -> Ref:
        section, key = parse_ref(text)
        return Ref("pciids", ":".join(key) if section == "vendor" else "class/" + "/".join(key))

    def format(self, ref: Ref) -> str:
        if ref.doc not in (None, "pciids") or ref.section is None or ref.para or ref.anchor or ref.lines:
            raise LibError(f"not a pciids ref: {ref!r}", "a pciids ref is a doc `pciids` and a section only")
        section, key = parse_ref(ref.section)
        return format_ref(section, key)


COLLECTION = Collection(
    name="pciids",
    title="PCI ID Database (pci.ids)",
    prefix="pciids_",
    unit=Unit.BLOCK,
    grammar=PciidsRefs(),
    server="primarysource.pciids.server:server",
    cli="primarysource.pciids.cli:main",
)
"""Refs name one entry, not a section of a document, so they do not fit `RefGrammar` (`<doc>§<section>`);
`PciidsRefs` parses the spelling with `parse.parse_ref`:

    pciids:8086                a vendor        pciids:8086:1237           a device (vendor id : device id, hex)
    pciids:8086:1237:1af4:1100 a subsystem (subsystem vendor id : subsystem device id)
    pciids:class/06            a class         pciids:class/06/04/01      class / subclass / programming interface

`¶n` is not used: every entry is one line, and a result's `unit` is `line`."""

__all__ = ["COLLECTION"]

"""MCP server for the pciids collection: `primarysource mcp --collection pciids`.

Imported only when served, so `mcp` (the `[mcp]` extra) is needed only then. Tools carry the `pciids_` prefix,
answer in text with the fixed footer, read the local database only (none writes or fetches), and turn a
`LibError` into an MCP tool error whose text names the remedy.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.pciids import tools
from primarysource.scaffold import add_tools

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "The PCI ID Database (pci.ids from the PCI ID Project, pci-ids.ucw.cz), imported by the user: vendor, device "
    "and subsystem ids and the class codes lspci prints. It names things; it is not a PCI specification. Loop: "
    "pciids_search('<name or id>') -> pciids_lookup('<ref>'). Refs: 'pciids:8086' (vendor), 'pciids:8086:1237' "
    "(device), 'pciids:8086:1237:1af4:1100' (subsystem: vendor, device, subvendor, subdevice), "
    "'pciids:class/06/04' (class/subclass/programming interface); 0x and capitals are accepted. "
    "pciids_decode('1af4:1041') names vendor, device and subsystem in one answer ('vvvv:dddd ssss:ssss' adds the "
    "subsystem; '0c0330' is a class code). pciids_search also matches ids: '1af4', '0x1041', '1af4 1041'. "
    "pciids_classify('060400') decodes a class code. The cite: footer line names the snapshot. If the database "
    "is not imported, the error says how."
)


def pciids_lookup(ref: str, max_tokens: int = 2000) -> str:
    """Read one entry by ref with its parents and children. ref: 'pciids:8086' (a vendor, lists its devices),
    'pciids:8086:1237' (a device, lists its subsystems), 'pciids:class/06' (a class, lists subclasses),
    'pciids:8086¶40' (that listing from its 40th line). A 'next: <ref>' footer line is the ref that reads the next
    page: pass it back as ref."""
    return tools.lookup(ref, max_tokens=max_tokens)


def pciids_search(text: str, section: str | None = None, limit: int = 20, start: int = 0) -> str:
    """Find entries whose name contains every word of text (the names of the vendor and device above an entry
    count for it; a word of four hex digits such as 1af4, 1041 or 0x1041 also matches ids, so '1af4 1041' finds
    device 1af4:1041). One line per hit: '<ref>  <name>'. section: vendor (vendors, devices, subsystems) |
    class. A 'next: start=N' footer line means call again with start=N (a 0-based offset)."""
    return tools.search(text, section=section, limit=limit, start=start)


def pciids_classify(base_class: str, subclass: str | None = None, prog_if: str | None = None) -> str:
    """Name a PCI class code (hex, with or without 0x): pciids_classify('06', '04', '01') or the three bytes
    together, pciids_classify('060401')."""
    return tools.classify(base_class, subclass=subclass, protocol=prog_if)


def pciids_decode(ids: str) -> str:
    """Name what an id string means, in one answer: 'vvvv:dddd' (vendor and device), 'vvvv:dddd ssss:ssss' (plus the
    subsystem vendor and device), a bare 'vvvv' (vendor), or a six-digit class code '0c0330' (class, subclass,
    programming interface; 'class 0c03' for four digits). Upper case and 0x are accepted. Each id pci.ids lacks
    says 'not listed'; a vendor or class it does not know at all is an error."""
    return tools.decode(ids)


def pciids_sections() -> str:
    """The imported snapshot: version, date, sha256, source, licence and entry counts per section."""
    return tools.sections()


server = MCPServer("primarysource-pciids", version=__version__, instructions=INSTRUCTIONS)
add_tools(
    server, (pciids_lookup, pciids_search, pciids_classify, pciids_decode, pciids_sections), annotations=READ_ONLY
)

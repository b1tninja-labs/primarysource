"""The MCP server for `linuxsrc` (`primarysource mcp --collection linuxsrc`). Imports `mcp` when this module loads.

Every tool reads what is imported. Only `linuxsrc_read`, `linuxsrc_outline` and `linuxsrc_cite` may import, and only a
catalogue path at a tag, when the network setting allows; nothing here searches the network or fetches another path.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.linuxsrc.library import Library
from primarysource.scaffold import add_tools

DEFAULT_MAX_TOKENS = 2000
READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "Source files of the Linux kernel (the GitHub mirror, over git), cited by repository, refspec and path. "
    "Sixty-two files are "
    "catalogued (the Hyper-V video, input and HID drivers, the EFI and simple framebuffers, EDID, i8042, atkbd and "
    "the screen_info, virtio-gpu, virtio-input and input-event-codes uapi headers, the x86 boot protocol, sysfb and "
    "vesafb, the virtio-gpu and virtio-input drivers and the VMBus header and transport; "
    "and the PC platform: pci_regs.h, x86 PCI "
    "configuration access, ECAM and $PIR routing, MP tables, segment and gate descriptors, the switch to protected "
    "mode, the EBDA, E820, the ACPI headers actbl.h and actbl2.h, and SMBIOS/DMI); any other file is fetched by a "
    "person with `primarysource linuxsrc fetch`. Loop: linuxsrc_files() -> linuxsrc_outline('<path>') -> "
    "linuxsrc_read('<ref>'). A ref is '[<repo>//]<path>[@<refspec>][§<section>][¶<n>]' or '<path>[@<refspec>]:"
    "<first>-<last>': the repo defaults to torvalds, the refspec to the tag v6.6 (the footer says 'defaulted'), a "
    "section is a function, 'struct x', 'enum x', 'typedef x' or a #define name. Every result's status: line gives "
    "the commit the refspec resolved to: cite that commit, not a branch name. Each file records its SPDX licence."
)


def linuxsrc_read(ref: str, max_tokens: int = DEFAULT_MAX_TOKENS) -> str:
    """Read source lines by ref, cut at line boundaries within max_tokens. ref: 'drivers/video/fbdev/hyperv_fb.c@v6.6
    §synthvid_send_situ', '<path>@<refspec>:100-140' (file lines), or '<path>' for the whole file; '¶n' starts at the
    section's nth line. A 'next: <ref>' footer line is the ref that reads the next page (it names the commit). The
    status: line says which commit was read; the cite: line is the citation."""
    return Library().read(ref, max_tokens=max_tokens)


def linuxsrc_outline(path: str, start: int = 0, max_tokens: int = 4000) -> str:
    """A file's sections (functions, struct/enum/union/typedef, #define names and blocks), each with its kind, its
    lines and the ref that reads it. path: '[<repo>//]<path>[@<refspec>]'. A 'next: start=N' footer line means call
    again with start=N."""
    return Library().outline(path, start=start, max_tokens=max_tokens)


def linuxsrc_search(query: str, doc_prefix: str = "", limit: int = 10, start: int = 0) -> str:
    """Find sections of the imported files by words (all of them, else some). It searches only what is imported and
    never fetches. doc_prefix narrows to paths starting with it. A 'next: start=N' footer line means call again with
    start=N."""
    return Library().search(query, limit=limit, start=start, doc_prefix=doc_prefix)


def linuxsrc_cite(ref: str) -> str:
    """The citation for a ref: the ref with its commit, the lines, the file's sha256, the licence, and the hash of the
    exact text cited."""
    return Library().cite(ref)


def linuxsrc_files(prefix: str = "", limit: int = 200, start: int = 0) -> str:
    """The catalogued paths and the other paths fetched by name, with where each is imported."""
    return Library().files(prefix, limit=limit, start=start)


def linuxsrc_versions() -> str:
    """The imported editions: repository, refspecs (tags, branches and the commits they resolved to), files."""
    return Library().versions()


def linuxsrc_status() -> str:
    """What is pinned, what is imported, the network setting and the licence."""
    return Library().status()


server = MCPServer("primarysource-linuxsrc", version=__version__, instructions=INSTRUCTIONS)
add_tools(
    server,
    (
        linuxsrc_read,
        linuxsrc_outline,
        linuxsrc_search,
        linuxsrc_cite,
        linuxsrc_files,
        linuxsrc_versions,
        linuxsrc_status,
    ),
    prefix="linuxsrc_",
    annotations=READ_ONLY,
)

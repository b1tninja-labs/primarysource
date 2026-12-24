"""The MCP server for `edk2src` (`primarysource mcp --collection edk2src`). Imports `mcp` when this module loads.

Every tool reads what is imported. Only `edk2src_read`, `edk2src_outline` and `edk2src_cite` may import, and only a
catalogue path at a tag, when the network setting allows; nothing here searches the network or fetches another path.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.edk2src.library import Library
from primarysource.scaffold import add_tools

DEFAULT_MAX_TOKENS = 2000
READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "EDK II source headers (github.com/tianocore/edk2, over git), cited by repository, refspec and path. The "
    "catalogue is 31 headers of MdePkg/Include/IndustryStandard/: PCI and PCI Express registers and class codes, "
    "the MCFG table, SMBIOS, the MP table, and ACPI 1.0 to 6.7 with AML opcodes; any other file is fetched by a "
    "person with `primarysource edk2src fetch`. These are EDK II's definitions, not the specifications they "
    "follow; EDK II's prose is the tianocore collection. Loop: edk2src_files() -> edk2src_outline('<path>') -> "
    "edk2src_read('<ref>'). A ref is '[<repo>//]<path>[@<refspec>][§<section>][¶<n>]' or "
    "'<path>[@<refspec>]:<first>-<last>': the repo defaults to edk2, the refspec to the tag edk2-stable202611 "
    "(the footer says 'defaulted'), a section is a #define name, 'typedef x', 'struct x', 'enum x' or a "
    "function. Every result's status: line gives the commit the refspec resolved to: cite that commit, not a "
    "branch name. Each file records its SPDX licence."
)


def edk2src_read(ref: str, max_tokens: int = DEFAULT_MAX_TOKENS) -> str:
    """Read source lines by ref, cut at line boundaries within max_tokens. ref:
    'MdePkg/Include/IndustryStandard/Pci22.h§typedef PCI_DEVICE_HEADER_TYPE_REGION', '<path>@<refspec>:100-140' (file
    lines), or '<path>' for the whole file; '¶n' starts at the section's nth line. A 'next: <ref>' footer line is the
    ref that reads the next page (it names the commit). The
    status: line says which commit was read; the cite: line is the citation."""
    return Library().read(ref, max_tokens=max_tokens)


def edk2src_outline(path: str, start: int = 0, max_tokens: int = 4000) -> str:
    """A file's sections (functions, struct/enum/union/typedef, #define names and blocks), each with its kind, its
    lines and the ref that reads it. path: '[<repo>//]<path>[@<refspec>]'. A 'next: start=N' footer line means call
    again with start=N."""
    return Library().outline(path, start=start, max_tokens=max_tokens)


def edk2src_search(query: str, doc_prefix: str = "", limit: int = 10, start: int = 0) -> str:
    """Find sections of the imported files by words (all of them, else some). It searches only what is imported and
    never fetches. doc_prefix narrows to paths starting with it. A 'next: start=N' footer line means call again with
    start=N."""
    return Library().search(query, limit=limit, start=start, doc_prefix=doc_prefix)


def edk2src_cite(ref: str) -> str:
    """The citation for a ref: the ref with its commit, the lines, the file's sha256, the licence, and the hash of the
    exact text cited."""
    return Library().cite(ref)


def edk2src_files(prefix: str = "", limit: int = 200, start: int = 0) -> str:
    """The catalogued paths and the other paths fetched by name, with where each is imported."""
    return Library().files(prefix, limit=limit, start=start)


def edk2src_versions() -> str:
    """The imported editions: repository, refspecs (tags, branches and the commits they resolved to), files."""
    return Library().versions()


def edk2src_status() -> str:
    """What is pinned, what is imported, the network setting and the licence."""
    return Library().status()


server = MCPServer("primarysource-edk2src", version=__version__, instructions=INSTRUCTIONS)
add_tools(
    server,
    (
        edk2src_read,
        edk2src_outline,
        edk2src_search,
        edk2src_cite,
        edk2src_files,
        edk2src_versions,
        edk2src_status,
    ),
    prefix="edk2src_",
    annotations=READ_ONLY,
)

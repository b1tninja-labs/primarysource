"""MCP server for the Arm documents and data: the shared server (primarysource.pdfcorpus.server) with the arm spec,
and four tools over the machine-readable registers, instructions and features. `primarysource mcp --collection arm`
serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.arm.mrs import library
from primarysource.arm.spec import SPEC
from primarysource.pdfcorpus.server import READ_ONLY, CorpusServer
from primarysource.scaffold import add_tools

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def data_read(ref: str, max_tokens: int = 2000) -> str:
    """Read an Arm register, instruction or architecture feature from the machine-readable data, cut at unit
    boundaries within max_tokens. ref: 'arm:reg/HCR_EL2' (accessors with their op0/op1/CRn/CRm/op2
    encodings, then every
    field with its bit range, value patterns and the conditions that define it) | 'arm:insn/ADD' (every encoding and
    alias that assembles to ADD, in A64, A32 and T32) | 'arm:insn/ADD_32_addsub_imm' (one encoding: syntax, bit
    layout, operand mapping, aliases) | 'arm:feat/FEAT_VHE' (the constraints tying it to the architecture version and
    the ID register fields). Names ignore case; the kind may be left out. '¶n' starts at the nth unit; a 'next: <ref>'
    footer line reads the next page. The open-source data has no prose: a field has bit ranges and values, not
    descriptions."""
    return library.read(ref, max_tokens=max_tokens)


def data_search(query: str, kind: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find registers, instruction encodings and architecture features whose name, field names or conditions contain
    every word of the query, one line per hit (a ref to pass to data_read). A register name ('SCTLR_EL1'), a field
    ('TWEDEL'), a mnemonic ('LDXR'), a feature ('FEAT_SVE') or a condition word find their page. kind restricts to
    reg, insn or feat."""
    return library.search(query, kind=kind, limit=limit, start=start)


def data_cite(ref: str) -> str:
    """The citation string for a data ref, with the sha256 prefix of the exact text cited."""
    return library.cite(ref)


def data_info(filter: str = "") -> str:  # noqa: A002 - the tool's argument name
    """The imported release, its licence line and how many registers, instructions and features it holds; with
    filter, the names containing it."""
    return library.info(filter)


add_tools(mcp, (data_read, data_search, data_cite, data_info), annotations=READ_ONLY)


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection arm` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

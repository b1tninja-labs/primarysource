"""MCP server for the Arm documents and data: the shared server (primarysource.pdfcorpus.server) with the arm spec,
and four tools over the machine-readable registers, instructions and features. `primarysource mcp --collection arm`
serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.arm import search as abi_search
from primarysource.arm.mrs import library
from primarysource.arm.spec import SPEC
from primarysource.pdfcorpus.server import READ_ONLY, CorpusServer
from primarysource.scaffold import add_tools

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def search(query: str, doc: str | None = None, limit: int = 8, start: int = 0) -> str:
    """Find ABI sections by keywords (BM25 over the local FTS5 index; a heading match weighs more), best first.

    Each hit starts with a ref '<doc_id>§<section>' to pass to read() and cite(), then the heading, line range and a
    snippet. doc restricts the search to one document (doc_id or number). Every word is required first; if no
    section has them all, sections with some of them are returned and a 'relaxed:' line says so. A 'next:
    start=N' line means call again with start=N for more. The 64-bit documents rank above the 32-bit ones unless
    the query names the 32-bit world; an identifier (R_AARCH64_CALL26) ranks the sections that define it first;
    'red zone', 'struct' and other common phrases also search for the standard's own words. On the first page, a
    register, instruction or feature the query names (HCR_EL2, ERET, FEAT_VHE, an S3_4_C1_C1_0 encoding) is shown
    under the sections: read it with data_read."""
    return abi_search.search(SERVER._load(), query, doc, limit, start)


mcp.remove_tool("search")
add_tools(mcp, (search,), annotations=READ_ONLY)
SERVER.search = search


def data_read(ref: str, max_tokens: int = 2000) -> str:
    """Read an Arm register, instruction or architecture feature from the machine-readable data, cut at unit
    boundaries within max_tokens. ref: 'arm:reg/HCR_EL2' (accessors with their op0/op1/CRn/CRm/op2 encodings and
    S3_4_C1_C1_0 names, then every field with its bit range, value patterns and the conditions that define it) |
    'arm:reg/HCR_EL2.TWI' (one field) | 'arm:reg/ESR_EL2.EC' (with the exception-class names) |
    'arm:reg/ICH_LR3_EL2' (element of an array) | 'arm:reg/DC ZVA' (a system instruction) |
    'arm:insn/ADD' (every encoding and alias that assembles to ADD, in A64, A32 and T32) |
    'arm:insn/ADD_32_addsub_imm' (one encoding: syntax, bit layout, operand mapping, aliases) |
    'arm:feat/FEAT_VHE' (the constraints tying it to the architecture version and the ID register fields). Names
    ignore case; the kind may be left out. '¶n' starts at the nth unit; a 'next: <ref>' footer line reads the next
    page. The open-source data has no prose: a field has bit ranges and values, not
    descriptions."""
    return library.read(ref, max_tokens=max_tokens)


def data_search(query: str, kind: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find registers, instruction encodings and architecture features, one line per hit (a ref to pass to
    data_read). A register name ('SCTLR_EL1'), an element ('ICH_LR3_EL2') or VHE alias ('SCTLR_EL12'), a field
    ('HCR_EL2.TWI' or 'TWEDEL'), a mnemonic ('LDXR'), a system instruction ('DC ZVA', 'TLBI VMALLE1'), a feature
    ('FEAT_SVE'), words of the query that every hit holds, or a plain phrase ('thread pointer', 'virtual timer',
    'pointer authentication') find their page. An encoding finds the register: 'S3_4_C1_C1_0',
    'op0=3 op1=4 CRn=1 CRm=1 op2=0' (any subset of the fields), 'sys_reg(3, 4, 1, 1, 0)', 'SYS #3, C7, C4, #1'. An
    A64 instruction word ('0xd4000002') finds the encodings that allow it; 'ESR_EL2 EC 0x16' names the exception
    class. kind restricts to reg, insn or feat."""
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

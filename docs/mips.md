# mips: MIPS architecture documents

`mips` is the MIPS32/MIPS64 architecture manuals, indexed from copies the owner has. There is no official address to
download from, and the collection records why.

    primarysource mips list
    primarysource mips fetch --file md00087=PATH     # import your copy of a document
    primarysource mips fetch md00086 --accept-terms  # the unofficial LSU mirror (see below), one request
    primarysource mcp --collection mips              # mips_search, mips_read, mips_outline, mips_info, mips_cite

Home: `$PRIMARYSOURCE_MIPS_HOME`, else `$PRIMARYSOURCE_HOME/mips`. The extra `[mips]` is `pypdf`; `pdftotext` does the
extraction.

## Research finding (2026-12-19)

The official MIPS document bucket is gone and nothing official is fetchable. Every MIPS document source in the
collection is therefore `manual = true`, `restricted = true`, with `urls = []`: a bare `fetch` skips it and
`fetch --file DOC_ID=PATH` imports the owner's copy. No licence reading was possible, so none is claimed: the owner's
copy carries its own terms. Nothing is kept in a repository or image.

| doc_id | document |
| --- | --- |
| `md00086` | MIPS32 Architecture for Programmers Volume II: the MIPS32 instruction set (see the mirror below) |
| `md00087` | MIPS64 Architecture for Programmers Volume II: the MIPS64 instruction set |
| `md00090` | MIPS32 Architecture for Programmers Volume III: the privileged resource architecture |
| `md00582` | microMIPS32 |
| `md00374` | the MIPS32 DSP module |
| `md00868` | the MIPS SIMD architecture (MSA) module |
| `md00846` | the virtualization (VZ) module |
| `md00452` | the multithreading (MT) module |
| `md00305` | MIPS ABIs Described |

Titles are as the owner listed them; `date` is when the source was listed, not the document's. Only `md00086` has been
seen as a file.

## The unofficial LSU mirror (md00086)

`https://www.ece.lsu.edu/ee4720/doc/mips32-r6-2a.pdf` is a copy on a Louisiana State University ECE 4720 course site
(6.5 MB). No licence is stated on the page or in the file, and the mirror is not MIPS's: it grants nothing, so the source
is behind the terms gate (`restricted`) and the owner accepts that with `--accept-terms`. The user approved including it.
It is the only mips source with a URL (host `www.ece.lsu.edu`, one request, `primarysource-importer` User-Agent) and is
pinned by sha256 `e9e831dc52b0cd5d...` after the first fetch.

**Does the file's own title page match the claim? Yes.** Its first page reads "MIPS Architecture for Programmers Volume
II-A: The MIPS32 Instruction Set Manual", "Document Number: MD00086", "Revision 6.06", "December 15, 2016", and it says
"Public". That is MD00086 revision 6.06 as claimed. It is a release 6 manual: it describes the R6 encodings beside
the pre-release-6 ones on a page, and has no `LWL`/`LWR` heading of their own that the splitter could use.

## Splitter

`primarysource/x86docs/mips.py` (`splitter = "mips"`) cuts an instruction-set volume: the shared splitter finds the
numbered chapters, and each instruction page is a section named by its first mnemonic (`ADD`, `ADD.fmt`, `C.cond.fmt`),
recognised by a heading line (`ADD   Add Word`) with a `Format:` or `Purpose:` label within 40 lines. A second page that
repeats the heading is not a new section; a revision-marker `I` stuck to a title is dropped. It was designed from the
layout, tested on invented pages (`tests/test_mips.py`), and then run on the one real file: 307 sections, of which 246
are instructions (`ADD`, `ADDIU`, `BC1F`, `JALR`, `LUI`, `SC`, `XORI` ...).

Known defects on that file: `LWL` and `LWR` have no section (their first page puts a figure where the labels would
be); `CTC1` has a mangled slug (`CTC1-mi-ove-control-word-to-floating-point`) from a ligature in the title; an
instruction that appears in both a pre-R6 and an R6 form on non-adjacent pages gets a title-slug suffix
(`DIV`, `DIV-divide-word`). The other volumes (MD00087 and the privileged and module manuals) were not seen, so they use
the same splitter unchecked.

## Asked and answered from the index (2026-12-19)

`md00086§ADD`: the encoding diagram (SPECIAL 000000, rs, rt, rd, 0, ADD 100000), `Format: ADD rd, rs, rt`, the
integer-overflow exception and the operation pseudocode.

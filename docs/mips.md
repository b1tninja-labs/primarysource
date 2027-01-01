# mips: MIPS architecture documents

`mips` is the MIPS32/MIPS64 architecture manuals, indexed from copies the owner has. There is no official address to
download from, and the collection records why.

    primarysource mips list
    primarysource mips fetch --file md00087=PATH     # import your copy of a document
    primarysource mips fetch md00086 --accept-terms  # the unofficial LSU mirror (see below), one request
    primarysource mips fetch md00090 --accept-terms  # Volume III from the same site, one request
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

Titles are as the owner listed them; `date` is when the source was listed, not the document's, except for `md00086` and
`md00090`, the two that have been seen as files.

## Volume III from the same mirror (md00090)

`https://www.ece.lsu.edu/ee4720/doc/mips32-r6-3.pdf`, added with the owner's approval on 2026-12-23 and behind the same
terms gate. The site's robots.txt does not disallow the path. The title page says "Document Number: MD00090",
"Revision 6.02", "July 10, 2015"; it is pinned by sha256 `1f16bb9b83fff84f...`. No official MIPS copy was found.

It is a numbered volume, so it uses `splitter = "mips-pra"` (the shared splitter, with the colon the contents puts after
each number removed) and has `§table-N` reads. The instruction splitter read its table rows as instructions and lost the
sections between them.

- The heading of §9.21 (Wired) is not in the PDF's text, so its text is inside `§9.20`.
- A short query such as `Status register` does not rank `§9.32` first. Add the field names, or read `§9.32` (Status),
  `§9.36` (Cause), `§9.29` (EntryHi), `§9.33` (IntCtl).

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

The list sets `robots = true`, so `mips fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

## Splitter

`primarysource/x86docs/mips.py` (`splitter = "mips"`) cuts an instruction-set volume: the shared splitter finds the
numbered chapters, and each instruction is a section named by its first mnemonic (`ADD`, `ADD.fmt`, `C.cond.fmt`).
Run on the one real file (QA pass of 2026-12-19, 60+ questions) it gives **352 sections**: 260 instructions (the
first version gave 246, several of them stubs), the front matter, and the appendices.

- **A page is not a section; an instruction is.** Every page of an instruction repeats its heading, so consecutive
  headings with one first mnemonic are one section, whatever their titles. A release-6 page that replaces a pre-release-6
  one (`DIV  Divide Word`, then `DIV MOD DIVU MODU  Divide Integers`) therefore joins the same section; the section's
  heading names both (`DIV Divide Word / DIV MOD DIVU MODU Divide Integers (with result to GPR)`).
- **A heading line** is a mnemonic list (separated by a comma *or a single space*: `BC1EQZ BC1NEZ`, `MUL MUH MULU MUHU`),
  two or more spaces, and a one-spaced title (lower-case titles such as `AND  and`, a trailing full stop as in
  `PAUSE`, and a revision-marker `I` stuck to the title all count). A table row with column gaps in its title is not a
  heading.
- **Anchored by a label**: a heading counts when `Format:`, `Purpose:`, `Description:`, `Restrictions:`, `Operation:` or
  `Exceptions:` follows within 60 lines and before the next heading-like line. A page that opens on a figure (`LWL`)
  has only `Restrictions:` below it, and is found.
- **Families named by a pattern** (`B{LE,GE,GT,LT,EQ,NE}ZALC`, `B<cond>C`) are not legal section ids: the id is the
  first instruction the format block spells (`BLEZALC`, `BEQC`) and the heading lists the rest.
- **Garbled running heads** (`MI ove Control Word`, the revision marker landing inside the first word) are repaired
  and outvoted by the heading the pages repeat most; they no longer make a section (`CTC1` is `CTC1`).
- **A mnemonic on two separate pages** (another instruction between) is `X` and `X.2`. It does not occur in MD00086.
- **Appendices**, which the shared splitter does not see and which used to be swallowed by `XORI`:
  `appendix-A` (the instruction bit encodings), `A.1` ... `A.4`, one section per encoding table (`table-A.2` the
  opcode map ... `table-A.26`, the B*C compact branch encodings) and `appendix-B` (the revision history). `appendix-A`
  and not `A`/`B` because `B` is the branch instruction.

The other volumes (MD00087 and the privileged and module manuals) were not seen, so they use the same splitter
unchecked.

## Asked and answered from the index (2026-12-19)

Every row is a query to `mips_search` (top 5) answered by the ref in the second column, read with `mips_read`.

| question | ref |
| --- | --- |
| what does ADD do, which exceptions (Integer Overflow), its pseudocode | `md00086§ADD` (encoding diagram, `Format: ADD rd, rs, rt`, `Operation:`, `Exceptions:`) |
| ADDIU / ADDI / ADDU / AND / ANDI / OR / NOR / XOR / SLL / SRA / ROTR / SLT / SLTIU / LUI / AUI | the mnemonic is the id: `md00086§ADDIU`, `§AND`, ... |
| which instruction is opcode `001001` / function `100100` | search `001001` -> `ADDIU`; `100100 function AND` -> `AND`; the opcode map is `table-A.2` |
| LW / SW / LL / SC / LWL / LWR / SWL / SWR (unaligned access, endianness pseudocode) | `md00086§LW`, `§LL`, `§SC`, `§LWL`, `§LWR` |
| BEQ and branch delay slots; R6 forbidden slots; branch likely (removed) | `§BEQ`, `§J`, `§JAL`; `§BC`, `§BALC`; `§BEQL` |
| compact branches `BEQC BNEC BLTC BGEC BEQZC BNEZC` / `BLEZALC BGEZALC ...` | `§BEQC` and `§BLEZALC` (each family's section; the instruction names are in its heading) |
| `BC1EQZ`, `BC1NEZ`, `BOVC`, `BNVC` | `§BC1EQZ`, `§BOVC` |
| `MUL MUH MULU MUHU`, `DIV MOD DIVU MODU` (R6) next to pre-R6 `MULT`, `DIV` | `§MUL`, `§DIV` (both forms in one section), `§MULT`, `§DIVU` |
| SYSCALL, BREAK, SDBBP, ERET, ERETNC, DERET, WAIT, PAUSE, SIGRIE | `§SYSCALL`, `§ERET`, ... |
| MFC0 / MTC0 / MFHC0, DI, EI, RDHWR | `§MFC0`, `§MTC0`, `§DI`, `§RDHWR` |
| SYNC (stype values), SYNCI, CACHE (op field), PREF (hints), GINVI, GINVT | `§SYNC`, `§CACHE`, `§PREF` |
| TLBWI, TLBWR, TLBP, TLBR, TLBINV | `§TLBWI`, ... |
| CLZ, CLO, WSBH, SEB, SEH, BITSWAP, EXT, INS, ALIGN, LSA, SELEQZ/SELNEZ | `§CLZ`, ... (`EXT`, `INS`, `ALIGN`: see gaps) |
| floating point: `ADD.fmt`, `CMP.condn.fmt`, `C.cond.fmt`, `MADDF.fmt`, `MAX.fmt`, `CLASS.fmt`, `RINT.fmt`, `SEL.fmt` | the mnemonic with `.fmt` |
| `DADDIU`, `DADD`, `DMFC0` (64-bit) | not in this volume (`mips_search` finds nothing): they are in MD00087 |
| instruction field names and bit positions | `§2.1.1`; the encoding diagram of each instruction is its first lines |
| the conventions: UNPREDICTABLE / UNDEFINED, notation, pseudocode functions | `§1.2.1`, `§1.2.2`, `§2.2`, `§2.2.2` (`§2.2.2.2.1` misaligned access, `§2.2.2.5.1` SignalException) |
| instruction encoding tables | `§appendix-A`, `§A.2`, then `§table-A.2` (opcode map), `§table-A.3` (SPECIAL function), `§table-A.4` (REGIMM), `§table-A.11`/`A.12` (COP0), `§table-A.13` (PCREL), `§table-A.26` (R6 compact branches) |
| revision history (what changed in R6) | `§appendix-B` |

`primarysource mips fetch md00086 --force --file md00086=PATH --accept-terms` re-indexes offline from the raw file.

## Defects found and fixed (2026-12-19)

Fixed at the cause, with `tests/test_mips_split.py` (invented pages):

| defect | cause | test |
| --- | --- | --- |
| `LWL`, `LWR`, `AND`, `PAUSE` had no section | a heading needed `Format:`/`Purpose:` within 40 lines; `LWL`'s first page opens on a figure | `test_a_page_that_opens_on_a_figure_is_still_an_instruction`, `test_a_title_that_is_lower_case_or_ends_in_a_full_stop_is_a_heading` |
| `LWLE`, `LWRE`, `EXT`, `INS`, `CVT.PS.S` were 4-11 line stubs | a running head near the next instruction's labels was taken for the heading | `test_running_heads_at_the_foot_of_an_instruction_do_not_steal_the_next_ones_labels` |
| `CTC1-mi-ove-control-word-to-floating-point` | the revision marker landed inside a running head's first word; each variant title became a section | `test_a_running_head_with_a_marker_inside_its_first_word_does_not_make_a_section`, `test_a_marker_split_from_the_first_word_is_repaired_when_it_is_the_only_head` (also `CFC2`, `LHE`, `WSBH`) |
| pre-R6 and R6 forms: `DIV` and `DIV-divide-integers...` | a different title started a new section | `test_a_release_6_form_replacing_a_pre_release_6_one_joins_its_section`, `test_one_mnemonic_on_two_separate_pages_is_x_and_x_dot_2` |
| `BC1EQZ`, `BC2EQZ`, `BOVC`, `MADDF.fmt`, `MAX.fmt`, `SELEQZ`, `SELEQZ.fmt` had no section | a heading with mnemonics separated by a space, not a comma, did not match | `test_mnemonics_separated_by_a_space_or_a_comma_head_one_instruction` |
| `BEQC`, `BNEC`, `BLTC`, `BGEC`, `BEQZC`, `BLEZALC`, `BGEZALC` ... inside `BGEZALL`'s section | the families `B<cond>C` and `B{LE,GE,...}ZALC` were not mnemonics | `test_a_family_named_by_a_pattern_takes_the_first_instruction_its_format_block_spells` |
| `AND`, `CACHEE` (multi-page) | `AND` has a lower-case title; `CACHEE` was only found through its running heads | `test_a_title_that_is_lower_case_or_ends_in_a_full_stop_is_a_heading` |
| `XORI`'s section held appendices A and B, so the encoding tables were unreachable | the shared splitter does not see `Appendix A` or `A.1`; the last instruction ran to the end of the file | `test_the_last_instruction_does_not_swallow_the_appendices` |
| a table row (`NGT   Signaling Equal   FFTF   T   2`) in `C.cond.fmt` became a section | titles allowed runs of spaces | `test_a_table_row_with_wide_gaps_is_not_a_heading_even_when_labels_follow_it` |

## Gaps (what the index cannot answer)

- **Image pages.** 13 pages of the PDF have no text layer (`pdftotext` returns nothing): the first page of `ALIGN`,
  `EXT`, `INS`, `LWL`, `LWLE`, `LWR`, `LWRE`, `CVT.PS.S` (the whole instruction), a page each of `CACHE`/`CACHEE`
  (printed pages 115 and 121), one of `CVT.L.fmt` and one before `table-A.2`. Their `Format:`, the encoding diagram and
  the description of `EXT`, `INS`, `ALIGN`, `LWL`, `LWR` are not in the index (`§EXT` holds only its `Exceptions:`).
  Their opcode and function are in `table-A.2`/`table-A.3`. OCR would be a new dependency, so none was added.
- **The opcode and function tables are layout text**: a cell can detach from its row (`table-A.3` shows `MOVCI`
  beside the wrong row). A raw-mode read would be better; the shared table sidecar only recognises captions such as
  `Table 12` or `Table B-3`, not `Table A.2` (shared change needed: `_CAPTION` in `pdfcorpus/tables.py` and
  `TABLE_SECTION` in `pdfcorpus/tools.py` accept a letter-dot number).
- **A mnemonic inside a combined heading is found by search, not by id.** `§MUH`, `§MODU`, `§BNEC`, `§BNVC`, `§SELNEZ`
  give "no section"; `§MUL`, `§DIV`, `§BEQC`, `§BOVC`, `§SELEQZ` do. A section has one id, and the ref grammar has no alias
  (shared change: an alias table in `Section`/`resolve_section`).
- **Ranking is the shared BM25.** A mnemonic query puts the instruction first (every mnemonic asked), but a natural-language
  name query can lose to a shorter section: `move to coprocessor 0` lists `CTC2`, `MTC2`, `MFC2` before `MTC0` (the
  `0` is dropped as a one-character term and `MTC0`'s section is longer); `load linked store conditional` finds
  `SCWP`/`LLWP` before `LL`/`SC`; `store half` finds nothing but the revision history (the title says `Halfword`, and
  stemming does not split it). Search the mnemonic.
- **`appendix-B` (the revision history) names every instruction**, so it appears as a hit for many queries. It is
  document text, and `revision history` finds it.
- MIPS64 (`DADDIU`, `DDIV`...), microMIPS and the modules, VZ included, are other documents (`md00087`, `md00582`,
  `md00846`, ...) and are not imported.

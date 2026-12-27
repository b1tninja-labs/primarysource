# x86platform: x86 platform and device references

`x86platform` holds the chipset and classic PC device documents an x86 firmware or emulator author reaches for: the Intel
VT-d and TDX specifications, the 100 and 200 series PCH datasheets, the 8259A, 8254 and IOAPIC, the MultiProcessor
Specification, HPET, the 16550 UART and a 146818-style RTC, and the BIOS Boot and Plug and Play BIOS specifications.
Seven device references are fetched from two university mirrors, six documents (Intel's five and TI's one) are fetched
behind the terms gate, and of the two BIOS specifications (below) one is fetched and one is listed only.

    primarysource x86platform list
    primarysource x86platform fetch --accept-terms              # every address in the list, one request a second
    primarysource x86platform fetch --file vt-d=PATH            # import your copy of a document with no address
    primarysource mcp --collection x86platform                  # x86platform_search, _read, _outline, _info, _cite

Home: `$PRIMARYSOURCE_X86PLATFORM_HOME`, else `$PRIMARYSOURCE_HOME/x86platform`. The extra `[x86platform]` is `pypdf`;
`pdftotext` does the extraction.

## Intel and TI documents (all fetched, all behind the terms gate)

| doc_id | document | address |
| --- | --- | --- |
| `vt-d` | Intel VT-d Directed I/O architecture specification, D51397-019 | `https://cdrdv2.intel.com/v1/dl/getContent/671081` |
| `tdx-module` | Intel TDX Module base architecture specification, 348549-009 | `https://cdrdv2.intel.com/v1/dl/getContent/733575` |
| `tdx-1.0` | Intel TDX 1.0, 344425-005 | `https://cdrdv2.intel.com/v1/dl/getContent/733568` |
| `pch-100-vol2` | 100 series chipset family PCH datasheet, volume 2, 332691 | `https://cdrdv2.intel.com/v1/dl/getContent/332691` |
| `pch-200-vol2` | 200 series chipset family PCH datasheet, volume 2, 335193 | `https://cdrdv2.intel.com/v1/dl/getContent/335193` |
| `tl16c550c` | TI TL16C550C UART with FIFOs | `https://www.ti.com/lit/ds/symlink/tl16c550c.pdf` |

**robots.txt.** `cdrdv2.intel.com/robots.txt` reads `Disallow: /` (2026-12-19), so no automated client may request these
documents. This collection was written with the five Intel documents as local import only (`manual = true`,
`urls = []`, the address above in the note, for the owner to open in a browser); the source list now in the tree lists
them with those addresses behind the terms gate, with a note that the owner chose to disregard robots.txt, as the
`intel` collection does. That is a decision about a host that disallows automated clients, and it is the owner's to
confirm: none of these five was requested while this collection was built, and none of them has been seen, so the
section parser for them is the shared one, unchecked.

**Why TI's is fetched.** `www.ti.com/robots.txt` allows `/lit/` (crawl delay 1 s), but its terms of use (read
2026-12-19) forbid "data mining, robots, or similar data scraping or extraction methods in connection with TI Services".
The robots file and the terms disagree; the owner decided on 2026-12-20 to fetch this one datasheet anyway, as the
`intel` collection did for cdrdv2.intel.com: one request a second, behind the terms gate, never a bulk crawl. The
fetched file (2.35 MB, sha256 `3ef2d687...`, pinned) confirms the document number SLLS177 and the 16C550 name. The
PC16550D mirror below carries the same register set.

## Unofficial mirrors (the user approved these; each behind the terms gate and pinned)

| doc_id | document | source | title page reads |
| --- | --- | --- | --- |
| `ioapic-82093aa` | 82093AA I/O APIC datasheet | pdos.csail.mit.edu 6.828/2018 readings | Order Number 290566-001, May 1996, PRELIMINARY |
| `mp-spec-1.4` | MultiProcessor Specification | same | Version 1.4, May 1997 |
| `8259a` | 8259A PIC datasheet | same | Order Number 231468-003, December 1988 |
| `82c54` | 82C54 PIT datasheet (the 8254) | same | Order Number 231244-006, October 1994 |
| `pc16550d` | PC16550D UART | same | National Semiconductor, June 1995 |
| `m48t86` | M48T86 PC real-time clock | same | ST, April 2004 |
| `hpet-1.0a` | IA-PC HPET specification | courses.cs.washington.edu CSE 451 24sp | Revision 1.0a, October 2004 |

These are copies on course pages, not the publishers': no licence is stated for most, the MP specification's title page
grants copying "for internal use only", and the HPET and MP disclaimers grant no other licence. The HPET address on
Intel's own site refuses automated clients, so the Washington copy is the only fetchable one. **`m48t86` is a stand-in
for the Motorola MC146818**, whose datasheet is not available: the ST part is register-compatible (clock and control
registers 00h to 0Dh, RAM from 0Eh) but it is not the MC146818 document. Both hosts' `robots.txt` were read before
fetching: the University of Washington's disallows only `/Shibboleth.sso`; pdos.csail.mit.edu serves none (404), so
nothing is disallowed. Each source is pinned by sha256 after the first fetch.

## BIOS specifications

| doc_id | document | address | bytes | how it arrives |
| --- | --- | --- | --- | --- |
| `bios-boot-1.01` | BIOS Boot Specification 1.01 | `https://www.scs.stanford.edu/05au-cs240c/lab/specsbbs101.pdf` | 183180 | `fetch bios-boot-1.01 --accept-terms` |
| `pnp-bios-1.0a` | Plug and Play BIOS Specification 1.0A | `http://www.osdever.net/documents/PNPBIOSSpecification-v1.0a.pdf` | 198965 | download it yourself, then `fetch --file pnp-bios-1.0a=PATH` |

Both are unofficial mirrors behind the terms gate. `bios-boot-1.01` was fetched on 2026-12-23 and is pinned by sha256; its title
page (January 11, 1996) grants the right to use, implement, reproduce and distribute the specification at no charge and
leaves it the property of Compaq, Phoenix and Intel. `pnp-bios-1.0a` has not been requested: its notice is unread, it has
no sha256, and its publisher and edition are as commonly cited.

`pnp-bios-1.0a` is import-only because the loader requires https and osdever.net's https address redirects to http. An
import checks neither length nor digest against the list, and a plain HTTP download can be altered in transit.

`robots.txt` (read 2026-12-23): www.scs.stanford.edu does not disallow the BIOS Boot path; www.osdever.net serves none
(404).

## What has no official document

- **MC146818 real-time clock**: no datasheet is obtainable. Use `m48t86` for the register model, and the PCH
  datasheets' RTC register sections (once imported) for the register map PCs use today. There is no document that
  defines the AT CMOS RAM map (the BIOS's own use of bytes 0Eh to 7Fh) either: it is convention, recorded in BIOS
  references, not in a standard.
- **8042 keyboard controller**: no Intel datasheet is available; the PCH datasheet's LPC section describes the port 60h and
  64h emulation of a modern chipset.
- **PCI Express Base Specification**: PCI-SIG members only. It is not held and no mirror is used.

## Splitter

`x86docs/datasheet.py` (`splitter = "datasheet"`, for `8259a`, `82c54`, `pc16550d`, `m48t86`). These datasheets are two
columns; `pdftotext -layout` interleaves them line by line, so the parser reads `-raw` text, which follows the content
stream. The shared splitter found nothing (sections named `A7 A6 A5 0 0 1 0 0`). The parser reads numbered headings whose
dots were lost in extraction (`8 4 Line Status Register`), ALL-CAPS headings (`INITIALIZATION COMMAND WORDS`), Title Case
sub-headings (`Control Word Format`, `Fully Nested Mode`, `Poll Command`) in a document with no contents list, and a title
the document's own contents lists with leaders. Result: 23 sections for the PC16550D, 38 for the 8259A, 32 for the 82C54,
36 for the M48T86.

`ioapic-82093aa`, `mp-spec-1.4` and `hpet-1.0a` have clean numbered headings and use the shared splitter, whose output
is repaired by `datasheet.split_numbered` **once it is registered** (see "Shared change wanted"). Unrepaired, they have:
a table row taken for a chapter (`4 Nand Tree`), the table cell that rides on a HPET heading (`Main Counter Register   0`),
no chapter 5 of the MP specification (it opens on a centred `5` over `Default Configurations`, so default configurations
were found only inside 4.4.3), none of its appendices (A.3 `Programming the APIC for Virtual Wire Mode`, B.4 application
processor start-up) and the contents list inside chapter 1. Repaired: 89 sections for the MP specification, 50 for the
HPET, 22 for the IOAPIC; ids `1.0` become `1`, and a heading's own number is not repeated in its title.

### Shared change wanted (not made here; `x86docs/__init__.py` and `sources.toml` are outside this collection's files)

- In `primarysource/x86docs/__init__.py`: add `"datasheet-numbered": datasheet.split_numbered` to the table in
  `splitter()` and `"datasheet-numbered"` to `NAMES` (not to `RAW`: it reads layout text).
- In `x86platform/data/sources.toml`: `splitter = "datasheet-numbered"` for `ioapic-82093aa`, `mp-spec-1.4`, `hpet-1.0a`,
  then re-import each with `--file DOC_ID=PATH` (an `index` alone does not re-split).
- Until then nothing in the repaired list above is in an index; the figures were measured with a patched copy of the
  source list and a scratch home.

### Defects fixed here (each has an invented-page test in `tests/test_x86platform_datasheet.py`)

- **Section missing because the heading carries test conditions**: PC16550D `3 0 AC Electrical Characteristics TA e 0 C
  to a70 C VDD e a5V g10%` was no heading, so chapter 3 sat inside chapter 2. The conditions are cut off the title.
- **Diagram labels as sections** (82C54 `OUTPUT`, `COUNTER`, `WAVEFORMS`; M48T86 `CAPHAT`, `SWITCH`, `PROTECT`,
  `INTERFACE`, `MOT VCC`): a one-word caps line, or a caps heading over a bare label (`AI01641`, `28`, `NULL`), is not
  a heading. The M48T86's 12.8 kB `CAPHAT` section (it held the whole contents list) is now `table-of-contents` and a
  small cover section.
- **Wrapped heading**: `MODE 1 HARDWARE RETRIGGERABLE` over `ONE-SHOT` stays one heading although `ONE-SHOT` alone would be
  a label. A heading that begins with a part number (`82C54 SYSTEM INTERFACE`) is found.
- **Unnumbered sub-headings swallowed**: the 8259A's OCW section was one 13.5 kB section, the 82C54's control word format
  sat inside `OPERATIONAL DESCRIPTION`. Title Case lines now cut them (not table heads, not mid-sentence lines, not a
  `(See ...)` cross-reference).
- Not fixed: `THIS ACTION CAUSES` (the 82C54's null-count table head) and `MIN MAX COUNT COUNT` are still small sections;
  `INTA Sequence`, `All Outputs Floating` style table captions occasionally become tiny sections.

### Table sidecars (`tables = true`, 2026-12-19)

On for `vt-d`, `tdx-module`, `tdx-1.0`, `pch-100-vol2`, `pch-200-vol2`, `82c54`, `ioapic-82093aa`, `hpet-1.0a` and `mp-spec-1.4`: each
`§table-N` read was compared with `pdftotext -layout` of the page it names (vt-d 3 and 28, tdx-1.0 2.1, tdx-module 1.4, pch 5-2,
1-1, 4-1, 2-1, mp-spec 4-14, 5-1, ioapic 5, hpet 3, 82c54 1) and returns the captioned table; a table that continues over pages
(the PCH register summaries) is read from its first page, where the first caption is. **`m48t86` is on too** (2026-12-20): its contents list ends `Pack. Mech. Data24` and `Data. . . 26` with no usable leader, so
Tables 16 and 18 were first found on page 4. `tables.find_tables` now drops a caption that a later page repeats once its
trailing page number is taken off (a contents row), so `§table-16` and `§table-18` read pages 24 and 26. `8259a`, `pc16550d` and `tl16c550c` have no `Table N` captions, so a sidecar
would be empty. Shared changes for this: `_CAPTION` also takes a title that begins with a width (`32-Bit`) and a comma after the
number; `refdocs._write_tables` reads a `-raw` splitter's pages as the splitter cleaned them. Tests: `tests/test_pdfcorpus_tables.py`.

### Re-check, 2026-12-20 (72 invented developer questions, top five, expected section by hand)

54 hit before, 59 after. Two root causes: a contents list outranked the body (`mp-spec-1.4§contents`, `m48t86§table-of-contents`
now rank at half weight with the index), and document titles lacked the names a developer types (`UART`, `RTC`, `CMOS`,
`MC146818`, `IOAPIC`, `PIC`, `MP`): the titles in the source list now carry them. The 13 left are queries with a word that
no section holds (`SP/EN`, `femtoseconds` is spelled `femptoseconds` in the HPET text, `spec`) and PCH sections that
describe the same legacy device.

### Gaps that no splitter can close

- **Figures are not text.** The 8259A's ICW1 to ICW4 and OCW1 to OCW3 bit layouts are figures (`231468-10` ...); the
  prose of `initialization-command-words` and `operation-command-word-format` names each bit (`LTIM`, `ADI`, `SNGL`,
  `IC4`, `SFNM`, `BUF`, `M/S`, `AEOI`, `mPM`) but not its position. Read the figure in the PDF for D7..D0 order.
- **The extractor spells `=` as `e` and `+` as `a`** in these old scans: `A0 e 0` is A0 = 0, `DLABe1` is DLAB = 1, `a5V` is
  +5 V, `±` is `g`, and `e` between two letters is part of a word. Quote values from the PDF.
- **Page placement moves tables.** PC16550D Table II (register summary, every bit of every register) is in
  `pc16550d§7`, Table III (baud divisors for 1.8432, 3.072 and 18.432 MHz crystals) in `§8.1`, and Table IV (IIR codes:
  `0110` line status, `0100` data, `1100` timeout, `0010` THRE, `0000` modem) in `§8.4`, not `§8.6`; the register address
  table (DLAB, A2..A0) is in `§6`.
- Section ids of the all-caps documents are the heading's words and can be long
  (`interrupt-request-register-irr-and-in-service-register-isr`): take them from the outline or the table below.
- No document here defines the AT CMOS RAM map, the 8042, or the MC146818 itself (the `m48t86` stand-in is
  register-compatible; its address map is a figure, the text gives 10 time, calendar and alarm bytes then 4 control bytes then
  114 bytes of RAM, so A to D are 0Ah to 0Dh by count).

## Asked and answered from the index (2026-12-19; 179 questions, top five results)

Questions were put as a VMM author emulating legacy devices would put them: 167 of 179 had the expected section in the top
five, 12 did not (natural-language phrasing that shares no word with the document, or a section whose words are in a
neighbour: the 8259A cascade question ranks `programmable-interrupt-controller` first, `cascade-mode` is the answer).

| question | ref |
| --- | --- |
| IOAPIC redirection table entry: address offsets, 24 entries of 64 bits, fields (vector, delivery mode, destination mode, polarity, remote IRR, trigger, mask) | `ioapic-82093aa§3.2.4`; the select/window registers `§3.1.1`, `§3.1.2` |
| IOAPIC ID, version (max redirection entry), arbitration | `ioapic-82093aa§3.2.1`, `§3.2.2`, `§3.2.3` |
| 8259A ICW1 (A0=0, D4=1; IC4, SNGL, LTIM, ADI), ICW2 to ICW4, cascade ICW3 | `8259a§initialization-command-words`; slave and master wiring `§cascade-mode` |
| 8259A OCW1 (mask), OCW2 (EOI, rotate), OCW3 (read IRR/ISR, poll, special mask) | `8259a§operation-command-words`, `§operation-command-word-format` |
| 8259A fully nested, automatic and specific rotation, special mask, poll, edge versus level, special fully nested, buffered | `8259a§fully-nested-mode`, `§automatic-rotation`, `§specific-rotation`, `§special-mask-mode`, `§poll-command`, `§edge-and-level-triggered-modes`, `§the-special-fully-nest-mode`, `§buffered-mode` |
| 8259A interrupt acknowledge bytes, 8086 and MCS-80 | `8259a§interrupt-sequence`, `§interrupt-sequence-outputs-mcs-80-mcs-85` |
| 8254 control word (SC, RW, M, BCD) | `82c54§control-word-format`, `§control-word-register` |
| 8254 counter latch, read-back, status byte, null count | `82c54§counter-latch-command`, `§read-back-command`, `§this-action-causes` |
| 8254 modes 0 to 5, gate | `82c54§mode-0-interrupt-on-terminal-count` ... `§mode-5-hardware-triggered-strobe` |
| 8254 programming order, reading a running counter | `82c54§write-operations`, `§read-operations` |
| 16550 register at each offset, DLAB | `pc16550d§6` (address table), `§7` (Table II, bits) |
| 16550 LCR, baud divisor, LSR, FCR, IIR, IER, MCR, MSR, scratch | `pc16550d§8.1`, `§8.3`, `§8.4`, `§8.5`, `§8.6`, `§8.7`, `§8.8`, `§8.9`, `§8.10` |
| 16550 IIR codes and priorities (Table IV); FIFO interrupt and polled modes | `pc16550d§8.4`, `§8.6`; `§8.11`, `§8.12` |
| 16550 AC timing | `pc16550d§3` |
| MP floating pointer, IMCR bit, feature bytes | `mp-spec-1.4§4.1`; IMCR and PIC mode `§3.6.2.1` |
| MP configuration table header and entry types 0 to 4 | `§4.2`, `§4.3.1` processor, `§4.3.2` bus, `§4.3.3` I/O APIC, `§4.3.4` I/O interrupt, `§4.3.5` local interrupt |
| MP default configurations 1 to 7 | `mp-spec-1.4§5`, `§5.1`, `§5.2` (chapter 5 only after the shared change) |
| MP virtual wire, symmetric I/O mode | `§3.6.2.2`, `§3.6.2.3`; BIOS programming `§A.3` (after the shared change) |
| MP application processor start-up (INIT and STARTUP IPI) | `§B.4`, `§B.4.1`, `§B.4.2` (after the shared change) |
| HPET capabilities, configuration, interrupt status, main counter (offset F0h) | `hpet-1.0a§2.3.4`, `§2.3.5`, `§2.3.6`, `§2.3.7` |
| HPET timer N configuration, comparator and periodic mode, FSB route | `§2.3.8`, `§2.3.9`, `§2.3.9.2.2`, `§2.3.10` |
| HPET legacy replacement routing, memory map, ACPI table | `§2.4.2`, `§2.1.1`, `§3.2.4` |
| RTC register map and the 12/24 hour, BCD/binary, alarm formats | `m48t86§clock-operations-address-map`, `§time-calendar-and-alarm-locations` |
| RTC registers A (UIP, DV, RS), B (SET, PIE, AIE, UIE, SQWE, DM, 24/12, DSE), C (IRQF, PF, AF, UF), D (VRT) | `m48t86§register-a`, `§register-b`, `§register-c`, `§register-d` |
| RTC periodic rates, update cycle, alarm interrupt, square wave | `§square-wave-output-selection`, `§update-cycle`, `§alarm-interrupt`, `§periodic-interrupt` |

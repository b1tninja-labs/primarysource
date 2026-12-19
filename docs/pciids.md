# pciids: the PCI ID database

`pciids` is the `pci.ids` file of the PCI ID Project (pci-ids.ucw.cz) as a primarysource collection: vendor ids,
device ids, subsystem ids and the class codes `lspci` prints. It is the sibling of `usbids` (same shape, same
importer design) and answers "what is 1022:14d8" and "what is class 0x060400". It names things; the PCI Express
specification that defines what the registers mean is PCI-SIG's, and is not in this collection.

    primarysource pciids import          # one conditional request, gzip, into $PRIMARYSOURCE_HOME/pciids/
    primarysource pciids sections        # snapshot version, digest, counts
    primarysource pciids lookup pciids:1022:14d8
    primarysource pciids search "root complex" --section vendor
    primarysource pciids classify 060400
    primarysource pciids decode 1af4:1041 1af4:1100     # vendor, device and subsystem in one answer
    primarysource pciids decode 0x0c0330                # class, subclass, programming interface
    primarysource mcp --collection pciids      # tools pciids_lookup, pciids_search, pciids_classify, pciids_decode,
                                               # pciids_sections

Refs name one entry: `pciids:8086` (vendor), `pciids:8086:1237` (device), `pciids:8086:1237:1af4:1100` (subsystem:
subsystem vendor and subsystem device), `pciids:class/06/04/01` (class / subclass / programming interface). Ids are
four hex digits (two for a class). Capitals, a `0x` before each id (`pciids:0x1AF4:0x1041`), square brackets
(`[8086:1237]`) and a class written as one number (`pciids:class/0c0330`) are accepted and read as the plain ref.

**Search matches names and ids.** The words of a name must all be present in the entry, the vendor above it or the
subsystem vendor. A word of four hex digits with a digit in it (`1af4`, `1041`) or any four hex digits written with
`0x` (`0xbeef`) also matches ids: `1af4` finds the vendor, then its devices, then subsystems carrying the id;
`1041` finds the vendor `1041`, then every `xxxx:1041` device; `1af4 1041` finds device `1af4:1041` first. A word of
only letters (`face`) is a name unless written `0xface`. Within a result, a word in the entry's own name outranks one
found only in the vendor above it, and a vendor ranks before its devices before their subsystems. An id nobody
carries says so (`no vendor, device or subsystem id 9999 in pci.ids ...`).

**`decode` is the one-call answer.** `pciids_decode` takes `vvvv:dddd`, `vvvv:dddd ssss:ssss`, a bare `vvvv` or a
six-digit class code (`class 0c03` for four digits), in either case and with or without `0x`, and prints the vendor,
device, subsystem (with its subsystem vendor) or class lines with their refs. An id pci.ids lacks under a known
parent is a line that says `not listed`; an unknown vendor or class is an error, and a token it cannot read is
refused rather than skipped.

## Sources, read 2026-12-19

| What | Finding | Source |
| --- | --- | --- |
| Licence | "can be distributed under the terms of either the GNU General Public License (version 2 or later) or of the 3-clause BSD License"; "The database is a compilation of factual data, and as such the copyright only covers the aggregation and formatting." The file header repeats both, and names the holders (Martin Mares and Albert Pool). | `https://pci-ids.ucw.cz/` and the first 20 lines of `pci.ids` |
| Automated download | "please put the name of your program in the User-Agent HTTP header", cache responsibly, use compression; "hundreds of requests per day or more" can get an address banned. The importer sends `primarysource-pciids/0.1`, makes one conditional request per run (`If-None-Match`, `If-Modified-Since`) and asks for gzip. | `https://pci-ids.ucw.cz/` |
| Transport | `https://pci-ids.ucw.cz/v2.2/pci.ids` (1,704,387 bytes; served gzip, 379,701 bytes) and the pciutils mirror `https://raw.githubusercontent.com/pciutils/pciids/master/pci.ids` give the same file. https only, no redirects followed, only those two hosts. | curl, 2026-12-19 |
| Cadence | "daily snapshots", changed only when approved changes land. | the project page |

## The format, measured on the 2026.12.19 snapshot

1,704,387 bytes, 44,023 lines, longest 195 characters, valid UTF-8, **0 lines the parser cannot place**. A line is
`<id>  <name>` (two spaces) indented by zero to two tabs; `#` is a comment (`# Version:` and `# Date:` come first).

| Section | Levels | Entries |
| --- | --- | --- |
| vendors | vendor > device (one tab) > subsystem (two tabs, `<subvendor> <subdevice>  <name>`) | 2,526 vendors, 22,156 devices, 18,287 subsystems |
| classes (`C xx`) | class > subclass (one tab) > programming interface (two tabs) | 22, 118, 84 |

## What the importer does

The file changes daily, so a pin is a statement about one snapshot, not a promise. `PIN` is the snapshot the code
was built against (version 2026.12.19, sha256 `852fa3ca...bfef4`). A body with that digest installs. A different
snapshot installs only with `--latest` (or `--sha256 <digest>`), and a body claiming the pinned version with other
bytes is refused as damaged. The parse is checked first: no entries, or any unplaceable line, refuses the import and
writes nothing. Bytes are stored as served, atomically, with `manifest.json` (url, digest, version, date, validators,
licence, counts). A gzip reply is inflated with a ceiling (16 MB).

## Looked up and searched, 2026-12-19

Thirty-six lookups against the 2026.12.19 snapshot, all answered: classes `0c0330` XHCI, `010802` NVM Express,
`060400` PCI bridge (normal decode), `030000` VGA controller, `0c0320` EHCI; virtio `1af4:1000` to `1009` (legacy)
and `1041` to `1053`, `1058`, `1059` (modern: net, block, console, RNG, balloon, SCSI, 9P, WLAN MAC, GPU, input,
socket, mem, sound); QEMU `1b36:000d` XHCI, `1b36:0010` NVMe, `1b36:0100` QXL, and `1af4:1110` ivshmem; Hyper-V
`1414:5353` virtual VGA and `1414:00ba` Azure network adapter (no other Hyper-V device is listed under `1414`); VMware `15ad:07b0` VMXNET3; Intel `8086:100e` (82540EM, the e1000 QEMU emulates, with the
subsystem `1af4:1100` QEMU Virtual Machine) and `8086:7010` PIIX3 IDE; AMD `1022:14d8`, `1022:14da` and `1022:1481`
(Raphael/Granite Ridge root complex, dummy host bridge, IOMMU), `1022:15b6` xHCI; NVIDIA `10de:2684`; Realtek
`10ec:8168`.

## Not right with this source

- **Volunteer-submitted data.** Names can be wrong or stale; entries marked "(wrong ID)" and comments such as
  "is not Compaq but there is a board misprogrammed" are part of the file. The importer drops comments.
- **An older firmware's class code or a vendor-specific class** may be missing; `classify` and `decode` say `not
  listed`. `038000` (other display controller) and `028000` (other network controller) have their class and subclass
  but no programming-interface line, because the file has none.
- **A name search for a product nickname finds the wrong thing.** `e1000` finds an unrelated Aculab device, not
  `8086:100e`: pci.ids names the chip (`82540EM`), not the driver. Search the chip name or the id.
- **`1af4:1100` is a subsystem, not a device.** It is the id QEMU puts in the subsystem fields; `decode` of it as
  `vvvv:dddd` says `not listed` under vendor `1af4`.
- A vendor with thousands of subsystems (`nvidia`, `qemu`) returns them after the vendor and its devices; use
  `--section vendor` with an id word, or `lookup` of the vendor.
- Class codes are not searchable by id; `decode` and `classify` read them.

## Tests

`tests/test_pciids.py::test_the_parser_places_vendors_devices_two_word_subsystems_and_classes`,
`tests/test_pciids.py::test_a_line_that_cannot_be_placed_is_a_problem_not_a_guess`,
`tests/test_pciids.py::test_a_ref_names_one_entry_or_is_refused`,
`tests/test_pciids.py::test_the_pinned_snapshot_installs_exactly_as_served_one_request_with_an_agent`,
`tests/test_pciids.py::test_another_snapshot_needs_latest_and_a_damaged_pinned_one_is_refused`,
`tests/test_pciids.py::test_a_gzip_reply_is_decompressed_with_a_ceiling`,
`tests/test_pciids.py::test_a_source_that_answers_500_falls_through_to_the_mirror`,
`tests/test_pciids.py::test_lookup_shows_a_subsystem_its_device_and_vendor_and_cites_the_snapshot`,
`tests/test_pciids.py::test_search_matches_names_through_the_vendor_and_the_subsystem_vendor`,
`tests/test_pciids.py::test_classify_reads_three_bytes_apart_or_together`,
`tests/test_pciids_qa.py::test_a_four_digit_word_matches_ids_with_the_vendor_first_then_its_devices`,
`tests/test_pciids_qa.py::test_the_0x_prefix_and_capitals_are_ignored_in_a_search`,
`tests/test_pciids_qa.py::test_a_device_id_found_under_every_vendor_and_the_vendor_with_that_id_ranks_first`,
`tests/test_pciids_qa.py::test_a_word_that_is_only_letters_is_a_name_unless_written_with_0x`,
`tests/test_pciids_qa.py::test_an_absent_id_says_so_by_name_of_the_kind_of_id`,
`tests/test_pciids_qa.py::test_a_word_in_the_entrys_own_name_outranks_one_found_only_in_the_vendor_above`,
`tests/test_pciids_qa.py::test_a_vendor_ranks_before_its_devices_and_devices_before_subsystems`,
`tests/test_pciids_qa.py::test_decode_names_vendor_device_and_subsystem_in_one_answer`,
`tests/test_pciids_qa.py::test_decode_of_a_bare_vendor_and_of_a_class_code`,
`tests/test_pciids_qa.py::test_decode_marks_what_pci_ids_lacks_but_refuses_an_unknown_vendor_or_class`,
`tests/test_pciids_qa.py::test_decode_refuses_what_it_cannot_read_instead_of_guessing`,
`tests/test_pciids_qa.py::test_refs_take_0x_capitals_brackets_and_a_class_written_together`,
`tests/test_pciids_qa.py::test_lookup_accepts_a_0x_ref_and_a_missing_vendor_points_at_id_search`,
`tests/test_pciids_qa.py::test_the_server_registers_decode_and_names_it_in_its_instructions`. The tests use an invented file; the real one
was parsed and queried by hand on 2026-12-19 (`1022:14d8` is the Raphael/Granite Ridge root complex of the Zen 4/5
desktop parts, `1af4:1000` virtio-net, `1414:5353` Hyper-V virtual VGA, class `010802` NVM Express).

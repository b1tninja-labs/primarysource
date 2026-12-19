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
    primarysource mcp --collection pciids      # tools pciids_lookup, pciids_search, pciids_classify, pciids_sections

Refs name one entry: `pciids:8086` (vendor), `pciids:8086:1237` (device), `pciids:8086:1237:1af4:1100` (subsystem:
subsystem vendor and subsystem device), `pciids:class/06/04/01` (class / subclass / programming interface). Ids are
four hex digits (two for a class). Search matches the words of an entry's name and of the vendor and device names
above it; it does not match an id, so use `lookup` when you have the id.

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

## Not right with this source

- **Search does not match ids.** `search "1af4"` finds nothing; `lookup pciids:1af4` does.
- **Volunteer-submitted data.** Names can be wrong or stale; entries marked "(wrong ID)" and comments such as
  "is not Compaq but there is a board misprogrammed" are part of the file. The importer drops comments.
- **An older firmware's class code or a vendor-specific class** may be missing; `classify` says `not listed`.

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
`tests/test_pciids.py::test_classify_reads_three_bytes_apart_or_together`. The tests use an invented file; the real one
was parsed and queried by hand on 2026-12-19 (`1022:14d8` is the Raphael/Granite Ridge root complex of the Zen 4/5
desktop parts, `1af4:1000` virtio-net, `1414:5353` Hyper-V virtual VGA, class `010802` NVM Express).

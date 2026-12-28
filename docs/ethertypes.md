# ethertypes: EtherType lookup

`ethertypes` maps an EtherType value to its name, holder and notes, from two files fetched by the collection's own
command: the IEEE Registration Authority's EtherType list (`eth.txt`) and IANA's IEEE 802 Numbers registry
(`ieee-802-numbers.txt`, the Ethertypes table). It answers "what is 0x88CC" and "which EtherType is ARP", and every
result cites the file, the day it was retrieved and the first digits of its sha256. It names values; it does not define
frames. RFC 894 (IP over Ethernet) and RFC 1042 (IP over IEEE 802 networks) are in the `rfc` collection.

    primarysource ethertypes import                  # IANA only, unless the IEEE terms variable is set
    primarysource ethertypes import --source ieee    # needs PRIMARYSOURCE_ETHERTYPES_ACCEPT_TERMS=1
    primarysource ethertypes sources                 # what is imported, digests, counts
    primarysource ethertypes lookup 0x86DD           # by hex value; a range that holds it counts
    primarysource ethertypes lookup arp --by name
    primarysource ethertypes lookup ethertypes:ieee/0800
    primarysource ethertypes search "vlan tag" --source iana
    primarysource ethertypes list --source ieee --limit 50
    primarysource mcp --collection ethertypes        # ethertypes_lookup, _search, _list, _sources

Refs name one record: `ethertypes:ieee/0800`, `ethertypes:iana/0000-05dc` (a range), and `/<n>` for the n-th record
when a file lists the same value for several holders (`ethertypes:ieee/8100/2`). A value that is one to four hex
digits (with or without `0x`) is read as a value, anything else as a name; `--by` forces either.

## Not the same as the `iana` collection

The `iana` collection already serves the registry `ieee-802-numbers` from IANA's XML (`docs/iana.md`: Ethertypes are
its registry `ieee-802-numbers-1`, searchable by decimal or hex). This collection does not replace it: it takes the
**text** rendering, which is the file the owner asked to have, and adds the IEEE list, which IANA does not carry (the
IEEE file names the registered holder and address of each value; IANA's table is "contributed unverified information").
For the IANA table alone, the XML-backed `iana` reader has exact cells; this one reconstructs them from the wrapped text
(see "Not right with this source").

## Sources, read 2026-12-19

| What | Finding |
| --- | --- |
| IEEE `eth.txt` | `https://standards-oui.ieee.org/ethertype/eth.txt`, 1,863,831 bytes, sha256 `a0e043fe...a82f3`, `text/plain; charset=UTF-8`, CRLF, `Last-Modified` the day of the fetch (the file appears to be regenerated daily, so its digest is a statement about one snapshot). `robots.txt` answers 404 (no rules). **IEEE's terms for this file were not read.** |
| IANA text | `https://www.iana.org/assignments/ieee-802-numbers/ieee-802-numbers.txt`, 40,610 bytes, sha256 `c6019ad4...2267c`, "Last Updated 2024-11-03" on the page, `Last-Modified` 2026-10-13. `robots.txt` allows it. IANA registries are CC0 (`docs/iana.md`). |
| Conduct | User-Agent `primarysource/<version> (+https://github.com/b1tninja-labs/primarysource; ...)`, never a browser's. `robots.txt` of each host is read before the first request to it (a 401, 403, 429, 5xx or an unreachable host stops the fetch; any other 4xx means no rules; a `Crawl-delay` raises the spacing, and one over a day stops the fetch). Requests are at least 5 seconds apart, robots.txt included. Conditional requests (`If-None-Match`, `If-Modified-Since`). No redirects followed, https only, only these two hosts, bodies over 8 MB refused. |

## The terms gate on the IEEE file

IEEE's terms for `eth.txt` were not read, so this package makes no statement about what they allow. The fetch of that
file is behind the owner's variable `PRIMARYSOURCE_ETHERTYPES_ACCEPT_TERMS` (`docs/terms-gate.md`): `import` with no
`--source` fetches the IANA file and says on stderr that the IEEE file was left out; `import --source ieee` without the
variable is refused before any request and creates nothing. With it, the import records the acknowledgement in
`manifest.json` (`terms_acknowledgement`). It is a fetch gate only: reads are not gated, and the file never enters the
repository or a built image (it stays in the collection home).

**The first fetch of 2026-12-19.** The owner explicitly approved, in chat, fetching exactly these two files with the
collection's own tooling. That instruction, not any reading of IEEE's terms, is the basis on which the variable was
passed for that one run (on the command line of the run; nothing was written to a `.env`). It is the owner's
assertion, not this package's.

## The formats

**IEEE `eth.txt`**: fixed columns. A header line (`EtherType`, `ORGANIZATION / ADDRESS` at column 30, `PROTOCOL` at
column 135), then blocks. A block starts with four hex digits at column 0, the organization from column 30 and the
protocol text from column 135; the next lines carry the address from column 30 and the rest of the protocol text from
column 135. 3,583 records for 3,563 distinct values (20 values are listed for more than one holder), 0 lines the parser
cannot place, one record (`22F0`) with a stray quotation mark before the value and a tab before the organization, which
the parser reads and counts as a quirk. The protocol column often holds a reference's text (`Hornig, C., A Standard for
the Transmission of IP Datagrams over Ethernet Networks ... rfc894`), which is kept as written.

**IANA text**: the page rendered as text. The Ethertypes table has decimal (column 0), hex (20), Exp. Ethernet decimal
(36) and octal (50), description (64) and reference (98); a cell that wraps is centred on the line with the values.
216 rows, 0 problems, and the registries after it (OUIs, LLC, LLDP subtypes) are not parsed.

## Not right with this source

- **IANA wrapped text is reconstructed, not read.** The text does not say which wrapped lines belong to which row.
  `parse._assign` uses the centring rule (a row of k lines has (k-1)//2 lines above its value line) and, where two splits
  both fit, prefers the one with no description line that could have fitted on the line above, then bracket-balanced
  references, then a description ending a sentence. The 216 rows of the 2026-12-19 file were all placed and the
  long or suspicious ones read by hand (`0200`, `0201`, `88b6`, `b7ea`, `ff00`), but the split is a heuristic: for exact cells use the XML-backed `iana`
  collection. Checked 2026-12-19 against the `iana` collection's XML (`ieee-802-numbers-1`): all 216 descriptions equal the
  XML's up to whitespace, and every row's reference-bracket count equals its xref count. 32 rows have a wrapped-line gap
  that the centring rule alone leaves ambiguous (lines 75, 77, 81, 85, 88, 96, 216, 218 and the 277-346 run); all read
  correctly. A table that cannot be split is a problem and refuses the import, it is not guessed at.
- **IEEE and IANA disagree** in places (the IEEE holder of a value may differ from IANA's description); both are shown,
  never merged.
- **A value can have several IEEE holders**, and a range in IANA (`0000-05DC`) holds values that have their own rows;
  `lookup` lists the narrowest first.
- **`lookup` by name matches the name and the holder; `search` also matches addresses (IEEE) and references (IANA)**,
  so `lookup bad --by name` is an error rather than every holder in Baden.
- **Search matches words, not values**; use `lookup` with the hex value. A name made only of hex digits (`dead`, `cafe`)
  reads as a value unless `--by name` is given.
- **Pins are one day's snapshot.** A different body installs only with `--latest` or `--sha256 <digest>`.

## Tests

`tests/test_ethertypes.py` over invented files (`tests/ethertypes_fixture.py`; the real files were parsed and queried by
hand on 2026-12-19, outside the repository):
`test_the_ieee_parser_places_fixed_columns_wrapped_protocol_text_and_a_value_listed_twice`,
`test_an_ieee_line_that_belongs_to_no_record_is_a_problem_and_a_wrong_file_is_refused`,
`test_the_iana_parser_splits_wrapped_cells_centred_on_the_value_line_and_stops_at_the_next_registry`,
`test_a_row_whose_decimal_and_hex_disagree_or_a_table_that_cannot_be_split_is_a_problem`,
`test_a_ref_names_one_record_or_is_refused`,
`test_the_default_import_checks_robots_first_paces_names_the_program_and_leaves_the_gated_file_out`,
`test_the_ieee_file_is_refused_before_any_request_without_the_owners_variable`,
`test_with_the_variable_both_files_install_exactly_as_served_and_the_acknowledgement_is_recorded`,
`test_a_second_run_costs_a_304_and_another_snapshot_needs_latest`,
`test_a_body_with_a_line_that_cannot_be_placed_or_over_the_ceiling_writes_nothing`,
`test_robots_disallow_or_an_unreachable_robots_file_stops_the_fetch_and_a_404_allows_it`,
`test_a_refused_robots_file_closes_the_host`,
`test_another_4xx_for_the_robots_file_means_no_rules`,
`test_a_crawl_delay_in_robots_txt_raises_the_spacing`,
`test_lookup_by_hex_value_names_both_sources_a_range_that_holds_it_and_cites_the_retrieval`,
`test_lookup_by_ref_and_by_name_and_an_unlisted_value_is_an_error_with_a_hint`,
`test_a_name_lookup_does_not_match_addresses_but_search_does`,
`test_the_collection_is_registered_with_its_prefix_and_its_refs_round_trip`.

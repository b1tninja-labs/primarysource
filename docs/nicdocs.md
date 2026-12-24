# nicdocs: Ethernet controller programming documents

Recorded 2026-12-19, revised 2026-12-20 after the first fetch and again the same day to add DSP0222. For writing or checking a NIC driver or an emulated device: six PDFs, fetched by the user on the
shared fetch-and-index path (`primarysource/refdocs.py`), pinned and indexed in the owner's home. **No document text is
in this repository.** The Linux driver sources (`nicsrc`) and the EtherType registries are separate work in other
branches and are not part of this collection.

```
primarysource nicdocs list
primarysource nicdocs fetch --accept-terms     # 6 PDFs, about 26 MB; or set PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS=1
primarysource mcp --collection nicdocs         # nicdocs_search, nicdocs_read, nicdocs_outline, nicdocs_info, nicdocs_cite
```

Home: `$PRIMARYSOURCE_NICDOCS_HOME`, else `$PRIMARYSOURCE_HOME/nicdocs`.

## How a fetch behaves

- **Terms first.** A gated source is not requested, not even its host's `robots.txt`, until the owner accepts
  (`PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS=1` or `--accept-terms`). Acceptance is the owner's statement; see `docs/terms-gate.md`.
- **robots.txt.** `robots = true` in the list makes the fetcher read each host's `robots.txt` once, before the first
  request, and refuse an address it disallows to `primarysource-importer` (RFC 9309: a 4xx answer other than 429 means no
  rules; any other failure to read the file treats the host as closed). A redirect target is not checked separately;
  the MS-RNDIS address answers 308 to another host, which is listed in `hosts`.
- **Honest client.** The User-Agent is `primarysource-importer (+https://github.com/b1tninja-labs/primarysource)` and
  cannot be replaced; `interval` is 5 s.
- **Size and digest.** `bytes` in the list is checked on every fetch; a file of another length is refused and
  reported, never forced. A source without `sha256` is pinned by its first fetch, which prints each full digest and
  records it in `pins.json`; the owner then copies it into `sources.toml` as `sha256`,
  after which a different file is refused. A later fetch that differs from `pins.json` needs `--repin`.

## nicdocs sources

| doc_id | what | publisher / host | bytes | terms |
| --- | --- | --- | --- | --- |
| `intel-8254x-sdm` | 8254x Gigabit Ethernet controllers software developer's manual (e1000), Revision 4.0, March 2009 | Intel; a copy on `pdos.csail.mit.edu` (MIT 6.828) | 2,252,534 | gated: Intel copyright, no grant found |
| `intel-82599-ds` | 82599 10 GbE controller datasheet, Revision 3.5, November 2024 | Intel, `cdrdv2-public.intel.com` | 8,046,017 | gated |
| `amd-am79c970a` | Am79C970A PCnet-PCI II datasheet (publication 21510), Rev E, August 2000; imported from a browser copy | AMD archived tech docs, `www.amd.com` | 2,142,319 | gated |
| `amd-am79c970a-bitsavers` | Am79C970A, Publication 19436 Rev. C, November 1997 | bitsavers.org | 10,489,163 | gated |
| `ms-rndis` | [MS-RNDIS], v20140501 (May 2014) | Microsoft WinArchive, 308 to `winprotocoldoc.z19.web.core.windows.net` | 829,369 | gated until the notice is read |
| `dsp0222` | Network Controller Sideband Interface (NC-SI) Specification, 1.2.1 | DMTF, `www.dmtf.org` | 1,915,842 | no gate: the copyright notice grants reproduction with attribution |

Revisions below were read from the fetched text (title page and revision history) on 2026-12-20:

- **82599 revision.** The title page reads Revision 3.5, November 2024, 331520-005, matching the file name `rev3_5`; the
  revision history lists 3.4 as November 2019, so Intel's page showing v3.4 was an older listing.
- **8254x.** Revision 4.0, March 2009, Intel 317453006EN (82540EP/EM, 82541xx, 82544GC/EI, 82545GM/EM, 82546GB/EB, 82547xx).
- **MS-RNDIS** is v20140501, released 1 May 2014, under `WinArchive` ("no longer part of the document set"). Its
  intellectual property notice (page 1) permits copies to develop implementations; the document stays behind the terms
  gate because the owner, not the list, accepts. The `openspecs` collection holds only an archive pointer for it.
- **Am79C970A, bitsavers copy.** Publication# 19436 Rev. C, issue date November 1997, marked PRELIMINARY: not publication
  21510, so it may be an earlier edition than AMD's own file (not compared).
- `date` in the list is the document's own date (`YYYY-MM`), not the day the entry was written.

## What the index looks like

Measured on the fetched corpus on 2026-12-20:

| doc_id | pages | sections | notes |
| --- | --- | --- | --- |
| `intel-8254x-sdm` | 410 | 533 | the manual's contents pages decide the headings (`splitter = "intel-ds"`); register chapter 13 is split per register (`13.4.22` RCTL); all 15 chapters present; no wrapped sentence is an id |
| `intel-82599-ds` | 1064 | 1861 | contents pages decide the headings (`splitter = "intel-ds"`): ids `1` to `8` are the chapters (`8` Programming Interface) and `A`, `B` the appendices; dotted ids reach `8.2.3.8.7` |
| `ms-rndis` | 46 | 82 | complete and matches the contents; message layouts come out as one field per line, in order |
| `amd-am79c970a-bitsavers` | 222 | one per page (`p1` ... `p222`) | OCR of a scan: unnumbered headings, garbled characters, two columns; `by_page = true` in the list |

The two Intel documents are split by `primarysource/x86docs/intel_ds.py` (`splitter = "intel-ds"`), which reads the
manual's own contents pages first and treats them as the authority: a heading is a line that carries a contents entry's
id and title, found in the contents' order after the heading before it, so a numbered list item (`1 ...`) or a wrapped
sentence that begins with a number is not one. A heading whose number the text extraction lost is found by its whole
title between its neighbours; a contents entry that carries a second number inside its title (the 8254x chapter 11)
takes the inner one, and a stale contents number gives way to the one the body prints when that is not another entry's.
Headings deeper than the contents goes (`8.2.3.8.7`) are added when the parent is found, the number follows its
previous sibling by at most four and the title is capitalised and short. Table sidecars are unaffected: they are keyed
by the stored text's lines, not by sections. Re-split with `fetch --force --file DOC_ID=PATH`.

`tables = true` keeps the raw-mode text beside the layout text: `read('intel-8254x-sdm§table-13-67')` returns the RCTL bit
table with each field beside its bit and initial value, which the layout text of the same page does not (the field names
come apart from their descriptions). The raw text is the whole page, so a table that continues continues there.
The AMD sections need a fetch with `--force` (or `--file amd-am79c970a-bitsavers=PATH`) to take the page split.

## robots.txt findings and what is not included

| Document | Finding | Decision |
| --- | --- | --- |
| Intel 82574L datasheet | not fetchable by this tooling (robots/terms) | not included |
| PXE 2.1 | not fetchable | not included |
| PCI-SIG specifications | not fetchable (members only) | not included |
| DMTF NC-SI DSP0222 1.2.1 (1,915,842 B) | robots.txt (read 2026-12-20) disallows AI crawlers by name (ClaudeBot, GPTBot, ...) but its `User-agent: *` group allows `/`, and the importer is not named | included: fetched from `www.dmtf.org` as `dsp0222`, no gate, `splitter = "dmtf"` (as the `pmci` collection already fetches the same file) |

Also not included: the Linux driver sources (`nicsrc`), the EtherType registries, Realtek and DP8390 documents, Microsoft Learn OID pages, iPXE.

## Tests

`tests/test_x86docs_intel_ds.py` (the contents-led splitter, on invented pages) and `tests/test_nicdocs.py`: the shipped list (`test_the_shipped_source_list_names_six_documents_each_with_an_address_a_file_name_a_size_and_terms`),
the gate (`test_a_fetch_is_refused_until_the_owner_accepts_the_terms_and_asks_for_nothing`), robots
(`test_a_fetch_refuses_an_address_robots_disallows_and_requests_only_robots`,
`test_robots_that_is_missing_allows_and_robots_that_cannot_be_read_closes_the_host`) size
(`test_a_file_of_another_length_than_the_list_records_is_refused_before_anything_is_kept`), the recorded revisions
(`test_the_shipped_list_records_the_revision_each_title_page_states_and_not_the_day_the_entry_was_written`) and the page
split (`test_a_source_marked_by_page_is_indexed_as_one_section_per_page`), all on invented data.

## Status

All six are pinned by `sha256` in `sources.toml`. Five were fetched, pinned in `pins.json` and indexed in the owner's
home; `amd-am79c970a` was saved from a browser by the owner and imported with `--file amd-am79c970a=PATH`. `dsp0222` is the same file the `pmci` collection fetches (same sha256), split by the `dmtf`
splitter there; a `nicdocs` fetch indexes it into this collection's own home.

## The AMD datasheet, two entries

`amd-am79c970a` is AMD's own file (`21510.pdf`, Publication 21510 Rev E, Amendment 0, August 2000). On 2026-12-19
`www.amd.com` did not answer an automated client within about 70 seconds for either its robots.txt or the PDF, so the
owner saved it from a browser and it was imported with `--file`. `amd-am79c970a-bitsavers`
is the bitsavers.org copy (`1997_79C970A_PCnet_PCI_II.pdf`, 10,489,163 bytes, empty robots.txt), added and fetched on
the owner's explicit instruction as the substitute. It is a third-party archive copy of an AMD document, behind the
terms gate. Its title page reads publication 19436 Rev. C, not 21510; the two texts were not compared.

`robots_open` in `sources.toml` names hosts whose *unreadable* robots.txt counts as no rules (Intel's cdrdv2 answers
403, AMD does not answer). It was set on the owner's explicit instruction; a robots.txt that can be read and disallows
a path is still obeyed.

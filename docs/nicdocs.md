# nicdocs: Ethernet controller programming documents

Recorded 2026-12-19. For writing or checking a NIC driver or an emulated device: four PDFs, fetched by the user on the
shared fetch-and-index path (`primarysource/refdocs.py`), pinned and indexed in the owner's home. **No document text is
in this repository.** The Linux driver sources (`nicsrc`) and the EtherType registries are separate work in other
branches and are not part of this collection.

```
primarysource nicdocs list
primarysource nicdocs fetch --accept-terms     # 4 PDFs, about 13 MB; or set PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS=1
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
  reported, never forced. No `sha256` is set yet: nothing has been fetched by the tooling when this was written. The first
  fetch prints each full digest and records it in `pins.json`; the owner then copies it into `sources.toml` as `sha256`,
  after which a different file is refused. A later fetch that differs from `pins.json` needs `--repin`.

## nicdocs sources

| doc_id | what | publisher / host | bytes | terms |
| --- | --- | --- | --- | --- |
| `intel-8254x-sdm` | 8254x Gigabit Ethernet controllers software developer's manual (e1000) | Intel; a copy on `pdos.csail.mit.edu` (MIT 6.828) | 2,252,534 | gated: Intel copyright, no grant found |
| `intel-82599-ds` | 82599 10 GbE controller datasheet | Intel, `cdrdv2-public.intel.com` | 8,046,017 | gated |
| `amd-am79c970a` | Am79C970A PCnet-PCI II datasheet (publication 21510) | AMD archived tech docs, `www.amd.com` | 2,142,319 | gated |
| `ms-rndis` | [MS-RNDIS] | Microsoft WinArchive, 308 to `winprotocoldoc.z19.web.core.windows.net` | 829,369 | gated until the notice is read |

Notes recorded in the list and shown by `info`:

- **82599 revision.** Intel's download page says v3.4; the file name says `rev3_5`. Neither was read from the PDF;
  correct `version` from the title page after the first fetch.
- **MS-RNDIS** sits under `WinArchive` ("no longer part of the document set") with no revision stated. The Open
  Specifications intellectual property notice (copying permitted to develop implementations) was **not read from the
  PDF itself**, so the document stays gated until it has been. The `openspecs` collection holds only an archive
  pointer for it, not the text.
- The list's `date` is when each entry was written, not the document's revision date, which was not read.

## robots.txt findings and what is not included

| Document | Finding | Decision |
| --- | --- | --- |
| Intel 82574L datasheet | not fetchable by this tooling (robots/terms) | not included |
| PXE 2.1 | not fetchable | not included |
| PCI-SIG specifications | not fetchable (members only) | not included |
| DMTF NC-SI DSP0222 1.2.1 (1,915,842 B) | robots.txt disallows ClaudeBot and the file signals ai-train=no | not included: owner decision |

Also not included: the Linux driver sources (`nicsrc`), the EtherType registries, Realtek and DP8390 documents, Microsoft Learn OID pages, iPXE.

## Tests

`tests/test_nicdocs.py`: the shipped list (`test_the_shipped_source_list_names_five_documents_each_with_an_address_a_file_name_a_size_and_terms`),
the gate (`test_a_fetch_is_refused_until_the_owner_accepts_the_terms_and_asks_for_nothing`), robots
(`test_a_fetch_refuses_an_address_robots_disallows_and_requests_only_robots`,
`test_robots_that_is_missing_allows_and_robots_that_cannot_be_read_closes_the_host`) and size
(`test_a_file_of_another_length_than_the_list_records_is_refused_before_anything_is_kept`), all on invented data.

## Status

Nothing has been fetched by this tooling: the owner's confirmation of the fetch list was not given in chat to the
builder, so every `sha256` is empty and the first fetch records it.

## The AMD datasheet, two entries

`amd-am79c970a` is AMD's own file (`21510.pdf`). On 2026-12-19 `www.amd.com` did not answer an automated client within
about 70 seconds for either its robots.txt or the PDF, so that entry has not been fetched. `amd-am79c970a-bitsavers`
is the bitsavers.org copy (`1997_79C970A_PCnet_PCI_II.pdf`, 10,489,163 bytes, empty robots.txt), added and fetched on
the owner's explicit instruction as the substitute. It is a third-party archive copy of an AMD document, behind the
terms gate; whether it is the same revision as `21510.pdf` was not compared.

`robots_open` in `sources.toml` names hosts whose *unreadable* robots.txt counts as no rules (Intel's cdrdv2 answers
403, AMD does not answer). It was set on the owner's explicit instruction; a robots.txt that can be read and disallows
a path is still obeyed.

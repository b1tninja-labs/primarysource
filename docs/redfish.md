# redfish: the DMTF Redfish specifications, schemas and message registries

`redfish` is DMTF's management API for servers, fetched by the user and indexed in the owner's home. It holds four
files from dmtf.org in two parts:

- the **documents**, two PDFs read like any fetched document (`redfish_search`, `_read`, `_outline`, `_info`,
  `_cite`): DSP0266, the Redfish Specification (the protocol: service root, URIs, ETags, actions, query
  parameters, eventing), and DSP0268, the Redfish Data Model Specification (every resource and type in prose and
  tables);
- the **schemas**, two ZIPs of structured data read in place (`redfish_schema_read`, `_search`, `_cite`, `_docs`):
  DSP8010, the schema bundle (JSON Schema for every resource, every version), and DSP8011, the standard message
  registries. These answer "what are the properties of ComputerSystem, with their enumeration values and the
  version each arrived in" without paging through a PDF.

```
primarysource redfish list
primarysource redfish fetch                  # the two PDFs, 8 MB, one request a second
primarysource redfish schema list
primarysource redfish schema fetch           # the two ZIPs, 78 MB (DSP8010 is 74 MB)
primarysource mcp --collection redfish       # redfish_search, _read, _outline, _info, _cite,
                                             # redfish_schema_read, _search, _cite, _docs
```

Home: `$PRIMARYSOURCE_REDFISH_HOME`, else `$PRIMARYSOURCE_HOME/redfish`: `raw/` and `corpus/` for the PDFs (the same
layout as `smbios`), `schema/` for the ZIPs, their record `install.json` and `index.sqlite`. The extra `[redfish]` is
`pypdf`; `pdftotext` does the extraction. The schema reader needs only the standard library and the core. There is no
fetch on first use.

## Terms

All four files are free downloads with no click-through, so there is no terms gate. They are kept in the owner's
home, not in the repository or an image, and the tests use invented schemas.

- **The PDFs.** Both carry the same copyright notice (read 2026-12-19): DMTF "Members and non-members may reproduce DMTF
  specifications and documents", provided that correct attribution is given, and it asks that the version and release
  date be noted. The DMTF copyright policy page adds that the reproduction is for uses
  consistent with DMTF's purpose of promoting enterprise and systems management and interoperability.
- **The schemas** (DSP8010). Each JSON Schema file's `copyright` key says `Copyright 2014-2026 DMTF` and points to the
  same policy page. Citations from the collection say "copyright DMTF" and name the version.
- **The registries** (DSP8011). Each registry file's `@Redfish.License` names the Creative Commons Attribution 4.0
  License, with `@Redfish.Copyright` Copyright 2014-2026 DMTF: the one part of this collection with an open licence
  by its own words.
- **Hosts.** `redfish.dmtf.org/robots.txt` allows everything except Drupal system paths, with `Crawl-delay: 10`
  for all agents; `www.dmtf.org/robots.txt` allows `/` with `Content-Signal: search=yes,ai-train=no,use=reference`
  and disallows a list of crawlers by name, among them `ClaudeBot` and `anthropic-ai`. This collection is not those
  crawlers and does not crawl: it fetches four named files from `www.dmtf.org` when a person runs the command, one
  request a second, with the User-Agent `primarysource-importer`, and uses them as a local reference (the
  `use=reference` signal). It never requests `redfish.dmtf.org`, whose crawl delay it would otherwise exceed; the
  same bundles are served from there too. Anyone who fetches should read both files again; neither host's page terms
  were separately accepted by anyone here. Both lists (`sources.toml` and `bundles.toml`) set `robots = true`, so each
  fetch command reads `robots.txt` first and refuses an address it disallows to `primarysource-importer`.

## The documents (fetched 2026-12-19)

| doc_id | what | sections |
| --- | --- | --- |
| `dsp0266` | Redfish Specification 1.25.0 (supersedes 1.24.1), dated 2026-08-07, 1.2 MB, sha256 `385ee6d0...2149` | 378 |
| `dsp0268` | Redfish Data Model Specification 2026.2 (supersedes 2026.1), dated 2026-08-07, 6.8 MB, sha256 `b4ee9ee9...0180a` | 1,949 |

`https://www.dmtf.org/sites/default/files/standards/documents/DSP0266_1.25.0.pdf`, and `.../DSP0268_2026.2.pdf`;
the version histories are `https://www.dmtf.org/dsp/DSP0266` and `/dsp/DSP0268`, which list every published
edition and answered an ordinary client with a descriptive User-Agent on 2026-12-19. The newest published edition of
each is taken; the pages also list a separate work-in-progress area, which is not fetched.

Both sources set `tables = true`, so the shared importer keeps the `pdftotext -raw` text beside the layout text and a
table is read as `dsp0266§table-3` (cell with its row): the layout text of a table interleaves its columns (DSP0266
Table 3, the HTTP methods, reads as a column of methods, then a column of meanings, then Yes/No). Only DSP0266 has
captioned tables (23 found); DSP0268's property tables carry no caption, so they stay as the layout text. An existing
home gets the sidecars from `primarysource redfish fetch --force --file dsp0266=<home>/raw/dsp0266.pdf` (an import of
the PDF already held, no request).

Sections come from the shared numbered-section splitter with no collection-specific parser: DSP0266's `6.5` is
ETags, `7.2.3` the service root request, `9.6.2` the `@odata.id` property; DSP0268's chapter 6 is one section per
resource (`6.28` ComputerSystem, with `6.28.3` its properties and `6.28.6` an example response), numbered in
alphabetical order, so a resource's number changes between editions. Cite the resource name beside the number.

## The schemas (fetched 2026-12-19)

| bundle | what | size | entries |
| --- | --- | --- | --- |
| `dsp8010` | Redfish Schema Bundle 2026.2, sha256 `86df1429...fe680` | 74.5 MB | 15,049: `json-schema/` 7,112 files, `openapi/` YAML, `csdl/` XML, `dictionaries/`, four PDFs |
| `dsp8011` | Standard Registries Bundle 2026.2, sha256 `8ef6582f...e29a` | 3.2 MB | 359: every version of 24 registries, two PDFs |

`https://www.dmtf.org/sites/default/files/standards/documents/DSP8010_2026.2.zip` and `.../DSP8011_2026.2.zip`. One
ZIP each, so the bundle is practical as a single fetch: two requests. The ZIP is stored as fetched, checked against
its sha256 before it is first read, and read with `zipfile`; nothing is unpacked to disk. Only `json-schema/` is read:
the YAML (OpenAPI) and CSDL carry the same content in other forms, and the CSDL's `Redfish.Required` annotation is the
JSON Schema's `required` list (the two agree for ComputerSystem: `Id`, `Name` on the resource, `FunctionEnabled` and
`TimeoutAction` on `HostWatchdogTimer`). The four PDFs inside the ZIP (DSP2046 Resource and Schema Guide, DSP2053
Schema Supplement, and copies of DSP0268 and DSP8010) are not imported.

### How a schema is read

A schema file is one JSON Schema whose `definitions` hold the resource and every type it uses. Each version is a
complete file, so by default the **latest versioned file** (`ComputerSystem.v1_29_0.json`) states the resource; its
properties say which version added or deprecated them (`versionAdded`, `versionDeprecated`, `deprecated`, whose text
is the reason and is shown) and each enumeration value which version added or deprecated it (`enumVersionAdded`,
`enumDeprecated`, `enumVersionDeprecated`). The unversioned file (`ComputerSystem.json`) carries what a version does
not: the resource's `uris`, `urisDeprecated`, `insertable`, `updatable` and `deletable`, which the overview prints as
the URI patterns and the HTTP methods the schema allows (GET; PATCH if updatable, PUT being optional by
`dsp0266§6.2`; DELETE if deletable; POST on the collection if its collection is insertable).

Enumerations shared by many resources (`PowerState`, `ResetType`,
`Health`) live in the unversioned `Resource.json`; a `$ref` to another file is followed, and the read says where an
enumeration is defined. A reference that is either an `idRef` or a whole resource is a link (`link to
ChassisCollection`).

**An older version is read by naming it**, in the `@odata.type` form or with an at sign: `ComputerSystem.v1_5_0`,
`ComputerSystem@v1_5_0§Boot.BootSourceOverrideTarget`; a type of another schema file is read at its latest version.
The overview lists the last version of each minor. An older registry is `Base.registry@1.15.0§Success`. Only the
latest version of each schema is searched.

Refs (the schema tools take them bare or with `redfish-schema:`):

- `ComputerSystem`: the resource: description, versions, URI patterns, HTTP methods, where DSP0268 describes it
  (`dsp0268§6.28 (6.28.1 Description, ...)`, found from the imported specification's section list when there is one),
  its collection, `Redfish.Required` properties, a line per property, the `Links` properties, a line per action. A
  collection (`ChassisCollection`) reads its `Members`, `Members@odata.count` and `Members@odata.nextLink`.
- `ComputerSystem§Boot`, `ComputerSystem§Boot.BootSourceOverrideEnabled`: a property by its dotted path from the
  resource, with its type, read-only or read-write, required, nullable, version added, units and limits, and an
  enumeration's values, each with its description (and the normative `shall` text) and the version that added it. A
  type of another schema file (`§Status.Health`) is followed on request.
- `ComputerSystem§Actions.Reset`: an action, with `POST <resource URI>/Actions/ComputerSystem.Reset`, its
  parameters and each parameter's allowed values.
- `Resource§ResetType`: a shared type by its name.
- `Base.registry§PropertyValueNotInList`: one message of the latest version of a registry (`Base` is 1.24.0); the
  `MessageId` it forms (`Base.1.24.PropertyValueNotInList`: prefix, major, minor, key, per `dsp0266§9.5.11.2`), the
  message text, severity, the number, kind and meaning of each argument, the example, the version added, any
  deprecation, and the resolution. `Base.registry` lists the messages and the versions held.
  `schema_docs('.registry')` lists the registries.

`¶n` counts blocks (a line per property in a resource read; the facts, the description, then one per value in a
property read). The index holds 8,248 sections (2026-12-19): every property reachable through types of the same
file, every action, every type not so reached and not an action's own, and every message. `schema_search` finds by
description text and by an enumeration value (`GracefulRestart` finds every reset action), and ranks a section named
for a query word first (`PowerState` leads with `ComputerSystem.PowerState`, then Chassis and Manager; `Reset` with
`ComputerSystem.Actions.Reset`), the core resources before an obscure one, and a plain word through a short alias
table (`server` and `machine` mean ComputerSystem, `mount` InsertMedia, `user` ManagerAccount, `restart` Reset).
`schema_docs` lists 311 entries: 287 schemas (each `[resource]`, `[collection]` or `[shared types]`, with its versions
held and what it describes) and 24 registries (messages, versions); its filter matches the name first, then the
summary.

## Asked and answered from the index (2026-12-19)

1. **The service root.** `dsp0266§7.2.3`: "The root URL for Redfish version 1.x services shall be /redfish/v1/", and
   the service returns the `ServiceRoot` resource there; services shall not require authentication to retrieve the
   service root and `/redfish`. Every resource and collection in a response has an `@odata.id` whose value is the
   resource URI (`dsp0266§9.6.2`); a reference property is an object holding only `@odata.id` (`§9.5.7`). The schema
   `ServiceRoot` (v1_22_0) links `Systems`, `Chassis`, `Managers` and the rest from the root.
2. **ComputerSystem** (`ComputerSystem§...`, latest v1_29_0, release 2026.2; DSP0268 `§6.28`):
   - `PowerState`: `On`, `Off`, `PoweringOn`, `PoweringOff`, `Paused` (added v1_13_0), `Sleeping` and `Hibernating`
     (both v1_24_0); the enumeration is `Resource.PowerState`.
   - `Boot`: `BootSourceOverrideEnabled` `Disabled`, `Once`, `Continuous`; `BootSourceOverrideMode` `Legacy`, `UEFI`;
     `BootSourceOverrideTarget` `None`, `Pxe`, `Floppy`, `Cd`, `Usb`, `Hdd`, `BiosSetup`, `Utilities`, `Diags`,
     `UefiShell`, `UefiTarget`, `SDCard`, `UefiHttp`, `RemoteDrive`, `UefiBootNext`, `Recovery`, among its other
     properties (`BootOrder`, `BootNext`, `AutomaticRetryConfig`, `StopBootOnFault` ...).
   - `ProcessorSummary`: `Count`, `CoreCount`, `LogicalProcessorCount`, `Model`, `ThreadingEnabled`, `Metrics` (a
     link) and a deprecated `Status`.
3. **`ComputerSystem.Reset`, `ResetType`** (`ComputerSystem§Actions.Reset`): `On`, `ForceOff`, `GracefulShutdown`,
   `GracefulRestart`, `ForceRestart`, `Nmi`, `ForceOn`, `PushPowerButton`, `PowerCycle`, `Suspend`, `Pause`, `Resume`,
   `FullPowerCycle`, `Sleep`, `Hibernate`. These are the schema's values; a service lists the ones it accepts in
   `ResetType@Redfish.AllowableValues` (or its `ActionInfo`), which the parameter's own text says it should.
4. **ETags** (`dsp0266§6.5`): a service should return an ETag property and header for each resource; it shall
   return the ETag header for `ManagerAccount` GETs. A client doing PUT or PATCH should send an ETag from a previous
   GET in `If-Match` or `If-None-Match`; if the service returns ETags it may answer 428 Precondition Required when
   the header is missing, and a stale `If-Match` gets 412 Precondition Failed. PATCH requests to resources that
   return ETags shall support `If-Match` (`§7.1`). ETags are opaque, weak comparison is used, and properties named
   `DateTime` should be left out of the calculation. `§9.6.4` is the `@odata.etag` property.

## QA pass, 2026-12-19: asked and answered

Run through the tools on the real files, 45 questions; the refs are what to read.

| question | where it is answered |
| --- | --- |
| service root and its links | `ServiceRoot` (URIs `/redfish/v1`, `Links` required; `Systems`, `Chassis`, `Managers`, `Tasks`, `SessionService`, `UpdateService`, `TelemetryService`), `dsp0266§7.2.3` |
| boot override | `ComputerSystem§Boot`, `§Boot.BootSourceOverrideTarget` (all 16 values), `§Boot.BootSourceOverrideEnabled`, `§Boot.UefiTargetBootSourceOverride`, `§Boot.BootNext` |
| BootProgress, TrustedModules, SecureBoot | `ComputerSystem§BootProgress.LastState`; `§TrustedModules` (deprecated v1_19_0, with the reason shown); `ComputerSystem§SecureBoot` link and the `SecureBoot` schema |
| Processors, Memory, Storage links; Reset; SetDefaultBootOrder | `ComputerSystem` overview; `ComputerSystem§Actions.Reset` (15 values); `§Actions.SetDefaultBootOrder` |
| Chassis, Manager, VirtualMedia, EthernetInterface | `Chassis`, `Manager` (`§VirtualMedia` is deprecated v1_10_0), `VirtualMedia§Actions.InsertMedia`, `Manager§EthernetInterfaces` |
| UpdateService | `UpdateService§Actions.SimpleUpdate`, `§MultipartHttpPushUri` (v1_6_0), `§HttpPushUri` (deprecated v1_15_0), `§FirmwareInventory`; `dsp0266§12.7.2.2` |
| TelemetryService, MetricReport | `TelemetryService`, `MetricReport` (deletable), `MetricReportDefinition§ReportUpdates` |
| EventService, subscriptions | `EventDestinationCollection` (POST creates), `EventDestination§SubscriptionType`, `dsp0266§12.1.5`, `§13.7` |
| SessionService, AccountService, Task | `SessionCollection`, `SessionService§SessionTimeout`, `ManagerAccount§RoleId` (required on create), `AccountService§AccountLockoutThreshold`, `Task§TaskState`, `dsp0266§13.3.4.2` (login) |
| registries | `Base.registry§PropertyValueNotInList`, `ResourceEvent.registry`, `EventService.registry`; `dsp0266§9.5.11.2` |
| OData query parameters | `dsp0266§7.3.1` (the parameters), `§7.3.2` $expand, `§7.3.3` $select, `§7.3.4` $filter, `ServiceRoot§ProtocolFeaturesSupported` |
| schema versioning, deprecation | `dsp0266§11.4` schema modification rules, `§9.9.14` deprecated annotation; a property's `added` and `deprecated` |
| error responses, MessageId | `redfish-error§error.@Message.ExtendedInfo`, `dsp0266§8.6` |
| authentication, ETag | `dsp0266§13.3.1`, `§13.3.3` (Basic), `§13.3.4.2` (session, `X-Auth-Token`), `§6.5` (ETags), `§7.1` |
| long-running operations | `dsp0266§12.2` (202 and a Task), `§7.12` operation apply time |
| HTTP methods | `dsp0266§6.2` and `dsp0266§table-3` (after re-import); per resource, the overview's "HTTP methods the schema allows" |
| URI patterns | the overview's `URIs:` line; `dsp0266§9.13.5` (the annotation), `dsp0268§6.28.2` and its siblings |
| Host Interface, RDE | `dsp0266§14` (a stub that names its own document), `§3.3.8` (a term only); the `HostInterface` schema |
| DSP0268 tables | `dsp0268§6.28.3` (properties, 1,586 lines), `§6.28.5.x` (one property each); the schema read is the exact form |

## Not right with this source

Found in this pass and fixed (each has a test in `tests/test_redfish_qa.py`): a collection read as empty; a link to a
Swordfish schema (`ServiceRoot.NVMeDomains`) not marked as a link; the `deprecated` reason and write-only dropped;
`@Message.ExtendedInfo` and `@Redfish.Settings` hidden as annotations, and `redfish-error` unreadable (no definition
of its own name, a hyphen in the name); `Members@odata.count`-style noise on every `Links` array; the URI patterns and
allowed methods, which the merge of the versioned over the unversioned definition discarded; no way to read an older
schema or registry version; a registry message without its `MessageId`, argument meanings, version added or
deprecation; an action's own type indexed as a second hit beside the action; ranking that put `Processor` or `Outlet`
before `ComputerSystem` for `PowerState`; plain-word questions (`reset the server`) missing the action; `schema_docs`
a bare list; the server instructions naming a ref (`ComputerSystem#Reset`) the grammar refuses; DSP0266 tables
interleaved; PDF searches that were all-or-nothing (now blended).

Still not right:

- **Page furniture in the PDFs.** The shared splitter leaves the running header and footer (`Version 1.25.0
  Published 35`) in the text, so a paragraph that crosses a page has them in the middle. Searching is not affected;
  quoting a passage means skipping them. Shared code (`pdfcorpus`, `refdocs`).
- **DSP0268 headings.** Eleven carry the table's column titles (`6.4.3 Properties Type Attributes Notes`), and the
  headings under a resource are bare (`Properties`, `URIs`, `Example response`, `Description`: 172, 154, 157 and 177
  of them), so a hit says `dsp0268§6.28.3 Properties` without saying ComputerSystem, and a query for a resource
  name finds few of its sections. The schema overview names the chapter (`dsp0268§6.28`); the splitter should prefix
  a chapter-6 child with its parent's name. The property tables are one section each of up to 1,900 lines
  (`6.4.3`, `6.103.3`, `6.28.3`); the per-property `6.x.5.n` sections and the schema are the better source.
- **Tables.** DSP0268's property tables are flattened to text (`AliasBootOrder (v1.6+) [ ] array read-write ...`) and
  have no caption, so `§table-n` does not reach them and there is no raw-mode remedy. The layout text is legible rather
  than scrambled (a property's name, type, attributes and notes stay together, with a page header between rows at a
  page break); a nested object's members are indented under its `Boot {` line. Anything exact (type, enum values,
  read-only) is better read from the schema (`ComputerSystem§Boot`) or the per-property `6.x.5.n` section. Of DSP0266's tables only the 23 whose caption starts a line
  are found (Table 14, the status codes, is not).
- **Older versions are read, not searched.** `ComputerSystem.v1_5_0§Boot` reads; a search finds only the latest. A
  type of another schema file is read at its latest version, not the one an old version referenced.
- **Not followed:** the `Oem` extension points beyond a pointer to `dsp0266§9.8`; a `$ref` to a schema file the bundle
  does not hold (Swordfish's: shown as `link to <name>`, not readable); `@Redfish.AllowableValues` annotations (a
  runtime term, not in the schema); the CSDL's `Redfish.Revisions` and `OData.Permissions` as separate facts
  (`readonly` carries the permission); the `openapi/` and `dictionaries/` forms; the two PDFs DSP2046 and DSP2053;
  `excerpt` and `excerptCopy` are shown on a property but the `excerpt` query is not expanded.
- **Section numbers move.** DSP0268 numbers its resources alphabetically, so `6.28` is ComputerSystem today and
  another number when a resource is added before it; the overview's cross-reference is found by name.
- **The `Allow` text.** "A service answers 405 and an Allow header for the others" restates `dsp0266§6.2` and `§8.1`;
  whether PUT is supported is the service's, the schema says only `updatable`.

## Tests

Source lists and registration: `tests/test_redfish.py::test_the_source_list_is_two_open_pinned_pdfs_from_dmtf`,
`tests/test_redfish.py::test_the_bundle_list_is_two_pinned_zips_each_with_a_licence_reading`,
`tests/test_redfish.py::test_a_bundle_without_a_licence_or_with_a_bad_digest_is_refused`,
`tests/test_redfish.py::test_the_collection_declares_its_prefix_and_server`.

The reader, on an invented bundle (`tests/redfish_fixture.py`):
`tests/test_redfish.py::test_a_resource_reads_with_its_required_properties_and_a_line_per_property`,
`tests/test_redfish.py::test_the_latest_version_is_the_highest_not_the_last_in_the_file`,
`tests/test_redfish.py::test_an_enumeration_in_another_schema_file_is_followed_and_shown_with_its_values`,
`tests/test_redfish.py::test_a_local_enumeration_and_a_nested_type_are_walked_by_path`,
`tests/test_redfish.py::test_a_link_names_the_resource_it_points_at_and_a_collection_stays_a_resource`,
`tests/test_redfish.py::test_an_action_reads_with_its_parameters_and_their_allowed_values`,
`tests/test_redfish.py::test_the_model_reads_required_flags_from_the_owning_definition`,
`tests/test_redfish.py::test_a_registry_message_reads_from_the_latest_registry_version`,
`tests/test_redfish.py::test_search_finds_properties_enumeration_values_actions_and_messages`,
`tests/test_redfish.py::test_docs_lists_each_schema_with_its_latest_version_and_each_registry`,
`tests/test_redfish.py::test_cite_names_the_file_the_zip_and_the_exact_block`,
`tests/test_redfish.py::test_errors_name_what_to_do`,
`tests/test_redfish.py::test_the_ref_grammar_takes_a_path_an_action_a_registry_and_an_optional_prefix`.

The fetch: `tests/test_redfish.py::test_a_second_fetch_asks_for_nothing`,
`tests/test_redfish.py::test_bytes_that_differ_from_bundles_toml_are_refused_and_nothing_is_written`,
`tests/test_redfish.py::test_a_bundle_pinned_only_in_the_record_refuses_changed_bytes_until_repinned`,
`tests/test_redfish.py::test_a_file_that_is_not_a_zip_or_holds_no_schemas_is_refused`,
`tests/test_redfish.py::test_a_stored_zip_that_no_longer_matches_its_record_is_refused`.

The tools: `tests/test_redfish.py::test_the_server_has_the_five_document_tools_and_four_schema_tools`.

The QA regressions, `tests/test_redfish_qa.py` (an invented `Gadget` bundle): sources
`test_both_pdfs_keep_their_raw_tables_so_a_table_reads_cell_by_cell`; versions
`test_a_version_is_part_of_the_ref_in_the_odata_type_form_or_with_an_at_sign`,
`test_an_older_schema_version_reads_with_the_properties_and_values_it_had`,
`test_a_version_that_does_not_exist_names_the_ones_that_do`,
`test_the_overview_lists_the_last_version_of_each_minor`,
`test_a_registry_version_reads_with_its_own_message_id_and_text`; registries
`test_a_message_shows_its_argument_descriptions_deprecation_and_version_added`,
`test_the_registry_overview_lists_its_messages_and_its_versions`; resources
`test_a_collection_that_is_anyof_an_idref_and_an_object_reads_its_members`,
`test_a_resource_states_its_uris_and_the_methods_its_schema_allows`,
`test_odata_annotations_on_a_links_array_are_not_properties`,
`test_a_link_to_a_schema_outside_the_bundle_is_still_a_link`,
`test_a_deprecated_property_says_why_and_since_when`,
`test_a_write_only_property_is_flagged_and_an_enum_value_keeps_its_deprecation`,
`test_required_on_create_and_the_long_description_are_kept_whole`,
`test_an_action_without_parameters_and_one_with_a_required_parameter`,
`test_the_oem_extension_point_points_at_the_spec_rules`,
`test_a_schema_whose_resource_is_named_by_its_top_level_ref_and_has_a_hyphenated_name_reads`,
`test_declared_message_and_redfish_annotations_are_properties_but_odata_counts_are_not`; search
`test_a_property_name_finds_the_core_resource_before_an_obscure_one`,
`test_a_section_named_for_a_query_word_leads_and_plain_words_name_the_resource`,
`test_the_type_an_action_is_defined_by_is_not_a_second_search_hit`, `test_search_by_uri_finds_the_resource`; docs
`test_docs_says_what_each_entry_is_and_what_it_describes`,
`test_docs_filter_matches_a_summary_and_puts_name_matches_first`; the cross-reference
`test_the_overview_says_where_the_data_model_specification_describes_it`,
`test_without_the_specification_imported_the_overview_has_no_cross_reference`; the model
`test_a_reference_the_bundle_does_not_hold_is_a_link_only_when_the_text_or_the_path_says_so`,
`test_the_ref_parser_reads_a_swordfish_file_name`.

The PDFs go through the shared splitter, which has its own tests; the answers above were read from the real files and
are not run in CI.

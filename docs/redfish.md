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
  were separately accepted by anyone here.

## The documents (fetched 2026-12-19)

| doc_id | what | sections |
| --- | --- | --- |
| `dsp0266` | Redfish Specification 1.25.0 (supersedes 1.24.1), dated 2026-08-07, 1.2 MB, sha256 `385ee6d0...2149` | 378 |
| `dsp0268` | Redfish Data Model Specification 2026.2 (supersedes 2026.1), dated 2026-08-07, 6.8 MB, sha256 `b4ee9ee9...0180a` | 1,949 |

`https://www.dmtf.org/sites/default/files/standards/documents/DSP0266_1.25.0.pdf`, and `.../DSP0268_2026.2.pdf`;
the version histories are `https://www.dmtf.org/dsp/DSP0266` and `/dsp/DSP0268`, which list every published
edition and answered an ordinary client with a descriptive User-Agent on 2026-12-19. The newest published edition of
each is taken; the pages also list a separate work-in-progress area, which is not fetched.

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
complete file, so the **latest versioned file** (`ComputerSystem.v1_29_0.json`) states the resource; its properties
say which version added or deprecated them (`versionAdded`, `versionDeprecated`, `deprecated`) and each enumeration
value which version added it (`enumVersionAdded`). Enumerations shared by many resources (`PowerState`, `ResetType`,
`Health`) live in the unversioned `Resource.json`; a `$ref` to another file is followed, and the read says where an
enumeration is defined. A reference that is either an `idRef` or a whole resource is a link (`link to
ChassisCollection`). The older versions' files are not read, only counted.

Refs (the schema tools take them bare or with `redfish-schema:`):

- `ComputerSystem`: the resource: description, versions, `Redfish.Required` properties, a line per property, a line per
  action.
- `ComputerSystem§Boot`, `ComputerSystem§Boot.BootSourceOverrideEnabled`: a property by its dotted path from the
  resource, with its type, read-only or read-write, required, nullable, version added, units and limits, and an
  enumeration's values, each with its description (and the normative `shall` text) and the version that added it. A
  type of another schema file (`§Status.Health`) is followed on request.
- `ComputerSystem§Actions.Reset`: an action, with `POST <resource URI>/Actions/ComputerSystem.Reset`, its
  parameters and each parameter's allowed values.
- `Resource§ResetType`: a shared type by its name.
- `Base.registry§PropertyValueNotInList`: one message of the latest version of a registry (`Base` is 1.24.0); the
  message text, severity, number and kind of arguments, and the resolution. `schema_docs('.registry')` lists them.

`¶n` counts blocks (a line per property in a resource read; the facts, the description, then one per value in a
property read). The index holds 8,099 sections: every property reachable through types of the same file, every
action, every type not so reached, and every message. `schema_search` finds by description text and by an
enumeration value (`GracefulRestart` finds every reset action).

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

## Not right with this source

- **Page furniture in the PDFs.** The shared splitter leaves the running header and footer (`Version 1.25.0
  Published 35`) in the text, so a paragraph that crosses a page has them in the middle. Searching is not affected;
  quoting a passage means skipping them.
- **Tables.** DSP0268's property tables are flattened to text (`AliasBootOrder (v1.6+) [ ] array read-write ...`);
  the schema reader is the exact form of the same content, and the better source for an enumeration.
- **Only the latest version.** The older schema versions' files and the older registry versions are in the ZIP but not
  indexed; `versionAdded` answers "since when" for a property, but not "what did v1_3_0 say".
- **Not followed:** the `Oem` extension points; a `$ref` to a schema file the bundle does not hold (a property of that
  kind reads with the target's name and no `link to`); `@Redfish.AllowableValues` annotations (a runtime term, not in
  the schema); the CSDL's `Redfish.Revisions` and `OData.Permissions` as separate facts (`readonly` carries the
  permission); the `openapi/` and `dictionaries/` forms; the two PDFs DSP2046 and DSP2053.
- **Section numbers move.** DSP0268 numbers its resources alphabetically, so `6.28` is ComputerSystem today and
  another number when a resource is added before it.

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

The tools: `tests/test_redfish.py::test_the_server_has_the_five_document_tools_and_four_schema_tools`. The PDFs go
through the shared splitter, which has its own tests; the answers above were read from the real files and are not run
in CI.

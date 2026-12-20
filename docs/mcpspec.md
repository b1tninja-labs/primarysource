# mcpspec: the Model Context Protocol specification

One tree, `spec`, MDX: `docs/specification/<revision>/` of `modelcontextprotocol/modelcontextprotocol` at the commit of the
tag `2026-07-28` (`5f5440bb26a6`, 2026-07-28). It holds four revisions: `2025-03-26`, `2025-06-18`, `2025-11-25` and
`2026-07-28` (the newest released). The moving `draft/` folder and `2024-11-05` are not read. Measured 2026-12-20: 93
documents, 1,609 sections, 5,269 blocks, 2.2 MB selected.

Import: `primarysource mcpspec import` (`git` over HTTPS, one commit with no blobs and then the blobs of
`docs/specification/`; the repository is about 100 MB, so no tarball). Serve: `primarysource mcp --collection mcpspec`.
Tools: `mcpspec_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

Pin: manifest sha256 `13e08bc941ccc5223bdfe193316473adf4744853f5c7b10ccdc22a5185074e4a` (full digest in `catalogue.py`).

Licence, from the repository's `LICENSE` (read 2026-12-20): the project is moving from MIT to Apache-2.0; all new code and
specification contributions are Apache-2.0, documentation other than the specification is CC-BY-4.0, and contributions of
authors who have not agreed to relicense stay MIT (notice: Copyright (c) 2024-2025 Model Context Protocol a Series of LF
Projects, LLC). Recorded as `Apache-2.0 AND MIT`; placement **layer**; the licence and the tag travel in every citation.

## Refs

`mcpspec:<revision>/<path without .mdx>[@<commit>]§<section>`. The same page exists once per revision, so name the revision:

- `mcpspec:2025-06-18/basic/transports` §1 stdio, §2 Streamable HTTP (§2.1 Security Warning, §2.6 Session Management)
- `mcpspec:2025-06-18/basic/lifecycle` §1.1 Initialization, §1.2 Operation, §1.3 Shutdown
- `mcpspec:2025-06-18/server/tools` §5.1 Tool (annotations), §5.2.6 Structured Content, §5.2.7 Output Schema, §6 Error
  Handling (`isError`), §7 Security Considerations
- `mcpspec:2025-06-18/server/resources`, `.../server/prompts`, `.../basic/authorization` §3 Security Considerations
- `mcpspec:2025-06-18/schema` the generated schema reference (also per revision)
- `mcpspec:2026-07-28/basic/transports/stdio`, `.../transports/streamable-http`, `.../basic/versioning`,
  `.../basic/authorization/security-considerations`. 2026-07-28 restructures the transports into a folder and replaces the
  initialize lifecycle with per-request metadata; its `versioning` §4 has the compatibility matrix.

An MDX page is read as Markdown: front matter gives the title, and JSX tags such as `<Note>` stay in the text.

## Not done

`2024-11-05` and `draft` are not imported. The `schema.mdx` pages are generated HTML-in-Markdown; they search and read but
are long. The text has not been compared with the website.

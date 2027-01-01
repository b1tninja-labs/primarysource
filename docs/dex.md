# dex: Android DEX format and Dalvik runtime documentation

Four live HTML pages on source.android.com, the official description of the Dalvik executable format and the
bytecode the Android runtime verifies. Import: `primarysource dex import` (four requests, one a second). Serve:
`primarysource mcp --collection dex`. Tools: `dex_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

Licence **Apache-2.0**. Placement **layer**. Stdlib only. No terms gate: fetching does not need
`PRIMARYSOURCE_DEX_ACCEPT_TERMS`.

## 1. Sources, retrieved 2027-01-01

| id | page | last updated | article sha256 |
|---|---|---|---|
| `dex-format` | https://source.android.com/docs/core/runtime/dex-format | 2026-10-09 UTC | `fafcdc1be1f741abeb175ab080697e468405b2a6dcd197f26511ac933f486983` |
| `dalvik-bytecode` | https://source.android.com/docs/core/runtime/dalvik-bytecode | 2026-10-09 UTC | `59ec2dcb4add5b5c8d235b6396348d7bd2872c41e86688425c9fd974fb7a3387` |
| `instruction-formats` | https://source.android.com/docs/core/runtime/instruction-formats | 2026-10-09 UTC | `b389f4bdae7821aa23116fd57d0144080604672f5488916b347fcd10dba4cb68` |
| `constraints` | https://source.android.com/docs/core/runtime/constraints | 2026-10-09 UTC | `472524c1a2397988961880c3deee161b307366844950a2f453beb2d93fac0d75` |

A raw response is **not** byte-stable: two fetches of the same URL minutes apart differed, and the differing
bytes sat in `<script nonce="...">`. The converted article did not. The pin is therefore the sha256 of the
article extracted from the fetched HTML (`h1.devsite-page-title` with the DevSite bookmark chrome left out,
plus `div.devsite-article-body`), not of the raw response. The edition pin is the pkgdocs manifest of those
four extracted files:

`c05691251f65be787d01d89f1010cba37ec60416c2a33b83cb623a9be5675bd0`

Measured on the import of 2027-01-01: 4 documents, 156 sections, 194 blocks. A later fetch whose extracted
article differs is refused until the catalogue pin is updated. `--archive` takes a tar of the four extracted
files (`dex-format.html`, …), as `import` packs them.

`robots.txt` (read 2027-01-01) is:

```
User-agent: *
Disallow: /*?*authuser=
Sitemap: https://source.android.com/sitemap.xml
```

The four catalogued URLs have no query string, so robots.txt does not disallow them. Requests go only to
`source.android.com`, one a second.

## 2. Licence, as read 2027-01-01

https://source.android.com/license (page last updated 2023-12-06 UTC) divides the site into documentation
content and everything else. Documentation content, including sample code, "is licensed under the Apache 2.0
license, the preferred license for all parts of the Android Open Source Project." Exceptions named there are
documentation extracted from a source module under another licence (the ICU and W3C notices on that page);
these four pages are the runtime's own format documents, not API docs extracted from a library. Each article
body begins with a comment that the Android Open Source Project licenses the page under the Apache License.
Trademarks and brand features are outside that grant; this collection indexes the documentation text.

Apache-2.0 permits redistribution, so placement is **layer**. No document text is in this repository: tests
use invented HTML, and the corpus lives in the user's home after `import`.

## 3. Reader and refs

The fetch stores the extracted article HTML. The build converts it with `primarysource.readers.html` and reads
the Markdown, as `ghidrahelp` does. A heading's HTML `id` is its anchor, so `dex:dex-format§types` is the
page's `#types`. A section may also be named by its ordinal id, its heading, or a unique part of one.
`¶n` is a block.

Refs: `dex:dex-format§types`, `dex:dalvik-bytecode§design`, `dex:instruction-formats§formats`,
`dex:constraints§gen-constraints`.

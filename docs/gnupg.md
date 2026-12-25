# gnupg: the documents that define what GnuPG speaks

| id | what | from |
|---|---|---|
| `openpgp-card` | OpenPGP smart card application specification (PDF) | `gnupg.org/ftp/specs/OpenPGP-smart-card-application-3.4.pdf` |
| `agent-protocol` | gpg-agent's protocol, GnuPG manual (HTML index) | `gnupg.org/documentation/manuals/gnupg-devel/Agent-Protocol.html` |
| `scdaemon-protocol` | scdaemon's protocol, GnuPG manual (HTML index) | `gnupg.org/documentation/manuals/gnupg-devel/Scdaemon-Protocol.html` |
| `assuan` | the Assuan manual (PDF) | `gnupg.org/documentation/manuals/assuan.pdf` |

The OpenPGP message format is RFC 9580, which the `rfc` collection serves.

```
primarysource gnupg docs                        # the list, what is fetched
primarysource gnupg sync                        # fetch everything; --only assuan fetches one
primarysource gnupg outline assuan
primarysource gnupg search "serialno"
primarysource mcp --collection gnupg            # gnupg_read, _search, _outline, _cite, _docs
```

## Fetching

One request per second, to `gnupg.org` only, after reading its `robots.txt`; a URL it disallows is not requested.
Bytes are kept under `$PRIMARYSOURCE_HOME/gnupg/pages/`, with each URL, size, sha256 and fetch time in
`manifest.json`. Nothing is pinned in this package: a later `sync` reports a changed digest, and a file that
differs from the manifest is refused on read.

For the two HTML index pages, `sync` also fetches the pages they link to on the same host and directory whose file
names start with `Agent-` or `Scdaemon-`: one level only, at most 40 per index, texinfo's Next, Previous and Up
links left out. They get ids such as `agent-protocol-<name>`. PDFs are extracted at sync with the core's PDF
reader (`pip install "primarysource[gnupg]"`).

The addresses have not been opened by the authors of this package. In particular the manual's page names are
assumed: check `docs` after the first sync to see which pages each index brought. The specification's address says
3.4; its cover may say otherwise, so quote the version from the document itself.

## Terms

No licence or website terms were read for these documents when this collection was written. **Read them before the
first `sync`.** The package ships no text.

## Refs

`gnupg:assuan§3.1¶2`: `gnupg:` is optional; `§` names a heading by its text, slug or clause number; `¶n` is the
nth block of that heading's span, subsections included. A block of a PDF is a sentence. Extraction can scramble
tables and command layouts: check them against the file before relying on them.

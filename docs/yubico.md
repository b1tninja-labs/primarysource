# yubico: Yubico's developer documentation for the YubiKey interfaces

A fixed list of thirteen pages: the OATH, PIV, OpenPGP, management and OTP interfaces as Yubico publishes them on
developers.yubico.com and docs.yubico.com, and `ykdef.h` from the archived `yubikey-personalization` repository. It
exists so that the `ybkit` project (D:\code\yubikeykit) can cite Yubico's own text instead of memory.

```
primarysource yubico docs                       # the list, each page's kind and interface, what is fetched
primarysource yubico sync                       # fetch every page; --only ykoath fetches one
primarysource yubico outline ykoath
primarysource yubico read "ykoath§LIST"
primarysource yubico search "calculate all" --doc ykoath
primarysource mcp --collection yubico           # yubico_read, _search, _outline, _cite, _docs
```

## What each page is

`docs` and every `cite:` line say the kind, because the pages are not alike:

| kind | meaning | pages |
|---|---|---|
| `specification` | Yubico's own description of a device-level protocol | `ykoath`, `piv-extensions` |
| `reference` | a guide that does not call itself a specification | `config-reference`, `piv-attestation`, `pgp-attestation`, `openpgp-enhancements` |
| `sdk-manual` | documentation of Yubico's SDK that shows APDUs; secondary | `oath-commands`, `piv-commands`, `set-device-info`, `otp-commands`, `otp-read-status`, `otp-configure-slot` |
| `source` | code, read as one fenced block | `ykdef` |

No versioned specification was found for the management or OTP interface. The catalogue's URLs were located on
2026-12-21 from search digests and have not all been read whole (the two OpenPGP pages were given by the owner on
2026-12-23 and have not been opened); `sync` reports a page that does not open.

## Fetching

One request per second, to `developers.yubico.com`, `docs.yubico.com` and `raw.githubusercontent.com` only, after
reading each host's `robots.txt` (on 2026-12-21 the first two answered 404, which states no rule; a URL a
`robots.txt` disallows is not requested). Bytes are kept as published under `$PRIMARYSOURCE_HOME/yubico/pages/<id>.bin`;
`manifest.json` records each URL, size, sha256 and fetch time. The pages carry no version or date, so **nothing is
pinned in this package**: a later `sync` reports a page whose digest changed, and a file whose digest differs from
the manifest is refused on read. `ykdef` is fetched from the `master` branch of an archived repository.

## Terms

Yubico grants no licence to copy or redistribute these pages: the Technical Manual says all rights reserved, and
the website terms (2020-05-13) show no grant. The package ships no text and the corpus stays on the reader's disk,
like the ITU and UEFI ones. **Read Yubico's terms before the first `sync`.** `docs` prints this note.

## Refs

`yubico:ykoath§LIST¶2`: `yubico:` is optional; `§` names a heading by its text, else its slug, else ignoring case;
`¶n` is the nth block of that heading's span, subsections included, its own heading excluded. No `§` reads the whole
page. HTML becomes Markdown through the core's HTML reader; tables come back as pipe tables. Check a table or an APDU
block against the page in a browser before relying on it: extraction can scramble columns.

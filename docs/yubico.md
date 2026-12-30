# yubico: Yubico's developer documentation for the YubiKey interfaces

A fixed list of fifty-seven pages: the OATH, PIV, OpenPGP, management, OTP, U2F, YubiHSM Auth, Security Domain and Bio interfaces as Yubico publishes them on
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
| `reference` | a guide that does not call itself a specification | `config-reference`, `piv-attestation`, `pgp-attestation`, `openpgp-enhancements`, `openpgp-pin-retries`, `scp-specifics`, `ykpersonalize-manual` |
| `sdk-manual` | documentation of Yubico's SDK that shows APDUs; secondary | `oath-commands`, `piv-commands`, `set-device-info`, `get-device-info`, `otp-commands`, `otp-read-status`, `otp-configure-slot`, `yubico-otp`, `piv-verify`, `piv-reset`, `piv-set-mgmt-key`, `piv-auth-mgmt`, `piv-metadata`, `piv-version`, `piv-attest`, `u2f-commands`, `bio-mpe`, `hsmauth-*` (9), `otp-delete-slot`, `otp-access-codes`, `otp-swap-slots`, `otp-update-slot`, `otp-program-ndef`, `otp-ndef`, `otp-read-ndef`, `otp-scan-code-map`, `otp-static-password`, `otp-challenge-response`, `u2f-set-legacy-config`, `u2f-set-pin`, `u2f-fips-mode`, `oath-uri-format`, `otp-api-delete-slot`, `otp-api-slot-configure-base`, `scp-sdk`, `yubikit-*` (4) |
| `source` | code, read as one fenced block | `ykdef` |

No versioned specification was found for the management or OTP interface. The catalogue's URLs were located on
2026-12-21 from search digests and have not all been read whole (the two OpenPGP pages were given by the owner on
2026-12-23 and have not been opened); `sync` reports a page that does not open.

`bio-mpe`, `yubico-otp`, `get-device-info`, `piv-verify`, `piv-reset` and `piv-set-mgmt-key` are SDK guide pages
under `docs.yubico.com/yesdk/users-manual/`, named by the owner on 2026-12-23 and not yet fetched or opened. Their
titles are this package's, from the addresses. A corpus fetched before they were added still reads; `docs` shows
them as `not fetched` until `sync --only <id>`.

`piv-auth-mgmt`, `piv-metadata`, `piv-version`, `piv-attest` and `u2f-commands` were approved by the owner on 2026-12-25 and are
SDK guide pages too.

Twenty-six more were approved by the owner on 2026-12-29 and fetched that day: the YubiHSM Auth command index and eight
commands (`hsmauth-*`), ten OTP pages, three U2F pages, the OATH URI format, two .NET API reference classes (`otp-api-*`,
under `docs.yubico.com/yesdk/yubikey-api/`) and `openpgp-pin-retries`, which is about the ykneo-openpgp applet of the
YubiKey NEO. None of the `hsmauth-*` pages states the applet identifier.

Seven more were added when the owner asked for the gaps to be worked on: `scp-specifics` (from the YubiKey Technical
Manual, which names the Issuer Security Domain's identifier) and `scp-sdk`; four modules of the yk-manager API reference
(`yubikit-securitydomain`, `yubikit-scp`, `yubikit-management`, `yubikit-yubiotp`), which give instruction bytes, tags and
slot numbers; and `ykpersonalize-manual`. The API reference is generated from the library's docstrings and constants. Its
`_modules` pages render the source and are not catalogued. No catalogued page gives the value of the YubiHSM Auth applet
identifier: the reference lists the name `AID.HSMAUTH` with no value.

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

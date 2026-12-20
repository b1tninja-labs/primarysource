# Radio-communication sources: what can be fetched, and what was built

Read 2026-12-13 from the publishers' pages. No terms were accepted and no form was submitted. The research downloaded no specification; ITU-R PDF addresses were checked with HEAD requests. Afterwards, with the owner's approval, the title 47 XML and SM.1138-3 were downloaded to check the two collections (see `cfr.md`, `itur.md`). "Import" means the user obtains the file and it is indexed locally. These are readings of web pages, not legal advice.

The starting description (radio protocols specified as PHY, MAC and framing, and network profiles, plus ITU-R emission designators) is a fair way to sort documents. It was not checked against the specifications themselves.

## Already covered before this work

- IEEE 802, including 802.11 and 802.15.4: the `ieee802` collection (`docs/ieee.md`); fetching a family from the GET Program is in open pull request 9.
- Bluetooth: the `bluetooth` collection.
- ITU-T: the `itu` collection. It has no ITU-R documents.
- CAN: the `can` collection. ISO/IEC, including 14443 and 15693 if bought: the `iso` and `iec` collections.

No branch or pull request held work on ITU-R, ETSI, 3GPP or FCC rules.

## Ranking

| # | Source | Free, no account | What the terms allow | Catalogue | Format | Stable references | Result |
|---|---|---|---|---|---|---|---|
| 1 | FCC rules, 47 CFR ([eCFR bulk data](https://www.govinfo.gov/bulkdata/ECFR/title-47)) | yes | US Government works are not copyrighted ([govinfo](https://www.govinfo.gov/about/policies#copyright)); embedded third-party material may be | JSON listing on govinfo; eCFR API | XML | section numbers; paragraph letters can be redesignated, so cite with a date | **built: `cfr`** |
| 2 | [ITU-R](https://www.itu.int/pub/R-REC) Recommendations and Reports | yes | download and copy for personal, educational or non-commercial use; no redistribution ([terms](https://www.itu.int/en/about/Pages/terms-of-use.aspx)) | HTML listings only | PDF, DOCX | number plus revision and month | **built: `itur`** |
| 3 | [M17 specification](https://github.com/M17-Project/M17_spec) | yes | GPL-2.0 | git | LaTeX | headings; no tagged release seen, so pin a commit | **built: `m17`** (the prose is GFDL-1.3-or-later, the GPL-2.0 is the code samples: `docs/m17.md`) |
| 4 | [ETSI](https://www.etsi.org/standards/) (DMR, TETRA, DECT, DVB, EN 300 220) | yes | reproduction needs prior consent ([terms](https://www.etsi.org/terms/)); no permission to index is given | undocumented search endpoint; `deliver/` listings | PDF | version folders (`_60` is published) | **ask ETSI first** |
| 5 | [3GPP](https://www.3gpp.org/ftp/Specs/archive/) TS series | yes | no reproduction without permission, apart from in-house copies for standards work or design ([FAQ](https://3gpp.org/about-us/3gpp-faqs)) | directory listings, status report | ZIP of Word files | full version x.y.z | **ask first**; 3gpp.org's robots.txt refuses AI agents |
| 6 | [LoRa Alliance](https://resources.lora-alliance.org/technical-specifications) | yes, no form seen | no licence on the page; terms inside the PDF not read | HTML list | PDF | document id and version | import only, after reading a PDF's notice |
| 7 | Wi-Fi Alliance, CSA (Zigbee, Matter), Thread Group | behind a form or agreement | internal or personal use | HTML lists at most | PDF | versions | import only; the agreement is the user's to accept |
| 8 | TIA-102 (P25), ISO/IEC 14443 and 15693, NFC Forum | mostly paid | single-user purchase terms | none (ISO publishes metadata only) | PDF | editions | import only, through existing collections |

Also seen, not ranked: Meshtastic documentation (GPL-3.0 repository, Markdown), TAPR's [AX.25 2.2](https://web.tapr.org/tech_docs/AX25/) (free, no open licence found), [The 1090 MHz Riddle](https://github.com/junzis/the-1090mhz-riddle) on ADS-B (CC BY-NC-SA 4.0).

## Why the two that were built

`cfr` has the clearest rights, a machine format with section structure, and states the rules that decide what a device may transmit in the United States. `itur` adds the international vocabulary (bandwidth, emission designators, band names, unwanted emissions, IMT-2020 requirements) at the cost of a source list, on the loader `elf` already uses. The Radio Regulations themselves are not in it: they are a 70 MB ZIP and need their own splitter.

## Notes for later

- **ETSI and 3GPP** publish much of the PHY and MAC detail. A written answer from ETSI Legal would decide both, since ETSI republishes 3GPP specifications as PDF.
- **3gpp.org and portal.3gpp.org** disallow `ClaudeBot` and other AI agents in robots.txt. Some of their pages were fetched during this research before that was seen. Do not point an automated agent at them.
- **ISO** reportedly bars AI and machine-learning use of its standards. This came from a search excerpt (iso.org refused the fetch) and should be checked, because the `iso` collection serves purchased ISO text to agents.
- **eCFR** HTML pages answer automated clients with a CAPTCHA, and its robots.txt disallows the full-text API to crawlers. `cfr` uses govinfo's bulk file.

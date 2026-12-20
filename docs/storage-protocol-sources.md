# Reference material for the SMB, DCE/RPC and iSCSI projects

Measured 2026-12-19 for `smbkit`, `msrpckit`, `scsikit`, `iscsikit` and `gsskit`. This note records what
`primarysource` holds for them, what was fetched to close the gaps, and what is still missing with the terms
that apply. It holds no document text.

## Held and readable

| Need | Where | Example ref |
|---|---|---|
| SMB 2/3 | `openspecs` MS-SMB2 (514 pages), MS-SMBD (67) | `openspecs:MS-SMB2§3.3.5.15.2` |
| NTLM, SPNEGO, Kerberos, CredSSP | MS-NLMP (134), MS-SPNG (70), MS-KILE (163), MS-CSSP (40) | `openspecs:MS-SPNG` |
| RPC extensions, server service | MS-RPCE (440), MS-SRVS (255), MS-DTYP (200), MS-ERREF (24), MS-FSCC (264) | `openspecs:MS-SRVS` |
| Shared virtual disk over SMB | MS-RSVD (175), MS-VSOD (31), MS-HVRS (21) | `openspecs:MS-RSVD` |
| iSCSI | `rfc` RFC 7143 (obsoletes 3720, 3980, 4850, 5048; updates 3721), RFC 3721 | `RFC7143` |
| CHAP, SPNEGO, Kerberos | RFC 1994, RFC 4178, RFC 4120, RFC 4121 | `RFC1994` |
| Ports 445 and 3260 | `iana` service names registry | `microsoft-ds`, `iscsi-target` |

## Fetched on 2026-12-19 (were catalogued with no pages)

`primarysource openspecs sync --only <id>`, one request a second, one process, Learn hosts only.

| Document | Pages | Used by |
|---|---|---|
| MS-CIFS | 739 | `smbkit`: recognise and refuse an SMB1-only server |
| MS-SMB | 265 | same |
| MS-DFSC | 101 | `smbkit` DFS referral row |
| MS-FSA | 223 | `smbkit` file-system semantics behind create/query rows |
| MS-SAMR | 366 | `msrpckit` after `srvsvc` |
| MS-WKST | 152 | `msrpckit` `wkssvc` |
| MS-LSAT | 83 | `msrpckit` name/SID translation |

## Not held, and not fetched

| Document | Source | Terms | Mechanism that fits |
|---|---|---|---|
| T10 SAM-5/-6, SPC-4/-5/-6, SBC-3/-4/-5 | Approved standards: INCITS (ANSI webstore, or the INCITS store that t10.org links). Drafts: `t10.org/drafts.htm` | The drafts page marks the final working drafts for T10 members only. The standards are sold. No licence for redistribution is stated | `localpdf` (the shape of `can` and `gm`): the owner's own PDF, terms gate, never copied |
| DCE 1.1 RPC, Open Group C706 (737 pages, 1997) | `publications.opengroup.org/c706` (free PDF edition, login shown); HTML at `pubs.opengroup.org/onlinepubs/9629399/` | Notice: no reproduction without prior permission of The Open Group | `localpdf` for the owner's own PDF. Not a fetched corpus |

Chapters that matter to `msrpckit`: 11 connection-oriented protocol machines, 12 PDU encodings, 14 NDR
transfer syntax (chapter numbers inferred from the HTML file names).

## T10 final drafts (read 2026-12-19)

`drafts.htm` lists one final draft per SAM, SPC and SBC project; the project pages list every revision. Sizes are the
byte counts `drafts.htm` prints. **Access, measured:** `https://www.t10.org/cgi-bin/ac.pl?t=f&f=<file>.pdf` answers
HEAD and GET with an HTML "File Access Monitor" page (7,694 bytes, no PDF), which asks for a guest-access form or a
T10 member password before it serves a file. `primarysource t10 fetch` refuses a draft until the owner supplies the form's
values (below); it never invents a person. `robots.txt` on `www.t10.org` is HTTP 404. T10's INCITS Guest Notification (t10.org/incits_guest.htm) lets guests read most T10 documents after signing in and
agreeing. The fetcher completes that form only from **your own** values, in the environment or `.env`:

```
PRIMARYSOURCE_T10_ACCEPT_TERMS=1
PRIMARYSOURCE_T10_ACCEPT_GUEST_NOTIFICATION=1     # ticks "I agree to the INCITS Guest Notification"
PRIMARYSOURCE_T10_GUEST_FIRST_NAME=...            # required
PRIMARYSOURCE_T10_GUEST_LAST_NAME=...             # required
PRIMARYSOURCE_T10_GUEST_ORG=...                   # required
PRIMARYSOURCE_T10_GUEST_EMAIL=...                 # required
PRIMARYSOURCE_T10_GUEST_HONORIFIC=  PRIMARYSOURCE_T10_GUEST_PHONE=     # optional
```

The form is submitted only with `--yes` (one POST, then the file is requested with the cookie T10 sets); the values
are never printed or written to `sources.json`. The form flow is tested against a scripted fake only: it has not
been run against t10.org. Or fill in the form in a browser, save the PDFs under the names below, and run
`primarysource t10 import <folder> --accept-terms`.

| File | Size (bytes) | Standard it became |
|---|---|---|
| `sam2r24.pdf` | 913,781 | SAM-2 |
| `sam4r14.pdf` | 1,261,479 | SAM-4 |
| `sam5r21.pdf` | 1,782,764 | INCITS 515 (SAM-5) |
| `sam6r08.pdf` | 1,378,653 | INCITS 546 (SAM-6) |
| `spc2r20.pdf` | 5,572,469 | SPC-2 |
| `spc3r23.pdf` | 3,044,469 | SPC-3 |
| `spc4r37.pdf` | 4,269,360 | INCITS 513 (SPC-4) |
| `spc5r22.pdf` | 19,736,385 | INCITS 502 (SPC-5) |
| `spc6r13.pdf` | 3,805,768 | INCITS 566 (SPC-6) |
| `spc7r05.pdf` | 5,801,115 | in development |
| `sbc2r16.pdf` | 1,170,146 | SBC-2 |
| `sbc3r36.pdf` | 2,853,983 | INCITS 514 (SBC-3) |
| `sbc4r22.pdf` | 5,103,904 | INCITS 506 (SBC-4) |
| `sbc5r08.pdf` | 5,182,648 | INCITS 571 (SBC-5) |
| `sbc6r02.pdf` | 4,781,643 | in development |

The approved standards are sold through ANSI and the INCITS store and are never fetched.

## Commands

`primarysource c706 fetch` and `primarysource t10 fetch` list their sources. A fetch needs the terms accepted
(`--accept-terms` or the `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS` variable), checks `robots.txt`, sends one `HEAD`, prints
file, URL and size, and downloads nothing without `--yes` (or an interactive yes). A login, registration, paywall or
non-PDF answer is refused and explained. The T10 sources are enabled but T10's server answers with a registration form, which the tool refuses; the C706
source has no verified URL, so `--url` must be an address taken from the publisher's page. Each result is recorded in
`sources.json` in the collection's home (URL, UTC time, size, sha256). Importing your own copy:
`primarysource t10 import <file> --accept-terms`.


## ATA, AHCI and NVMe (added 2026-12-20)

Asked for by the hvworker session (ATA PIO semantics, AHCI and NVMe register layouts). Three local-PDF collections,
each with a confirmed `fetch` (robots.txt, `HEAD`, file name, source and size shown, `--yes` to download):

| Collection | What | Result on 2026-12-20 |
|---|---|---|
| `ahci` | Intel Serial ATA AHCI 1.3.1 (`intel.com`, public PDF) | fetched: 1,705,346 bytes, 137 pages. Intel sends it with no length, so the source carries an 8 MiB cap and the preview says the size was not reported |
| `nvme` | NVM Express Base 2.0 (6,988,716 bytes), 1.4c (4,832,211), 1.4 (4,806,266), the archived revisions nvmexpress.org links | fetched and indexed. The current 2.4 release has no link on the pages read: import it from your own copy as `nvme-base-2.4.pdf` |
| `t13` | ATA8-ACS, ACS-2 to ACS-7 project drafts linked from t13.org | refused: every file answers `HTTP 403` (t13.org says downloads need a subscription and login). Import your own PDFs: `primarysource t13 import <folder> --accept-terms` |

The approved ACS standards (INCITS 452-2008, 482-2012, and ACS-3 and ACS-4) are sold through ANSI and are only ever
imported from the owner's copy. NVMe and Intel's pages gave no licence wording that was read; the preview shows that.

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

Neither mechanism exists yet as a collection: each needs a `LocalPdfSpec` (a name-the-file function and a terms
object), written when the owner has a PDF to import. See `primarysource/can/__init__.py`.

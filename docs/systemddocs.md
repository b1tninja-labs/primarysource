# systemddocs: systemd manual pages for booting, images and service confinement

Twenty-five pages of `man/` of systemd v262.2 (`63511d7283d7`, 2026-11-04): `systemd-stub(7)`, `systemd-boot(7)`,
`ukify(1)`, `os-release(5)`, `kernel-install(8)`, `bootctl(1)`, `loader.conf(5)`, `systemd-measure(1)`,
`systemd-pcrlock(8)`, `kernel-command-line(7)`, `machine-id(5)`, `systemd-sysext(8)`, `repart.d(5)`, `systemd-repart(8)`,
`systemd-firstboot(1)`, `systemd-gpt-auto-generator(8)`, `bootup(7)`; and, added 2026-12-26 for the projects that
confine a service (`mxweb`, `idpkit`), `systemd.exec(5)`, `systemd.service(5)`, `systemd.unit(5)`,
`systemd.socket(5)`, `systemd.resource-control(5)`, `systemd.kill(5)`, `systemd-analyze(1)`, `systemd-creds(1)`. The list is `PAGES` in `catalogue.py`; add a name
and its digest to widen it.

Import: `primarysource systemddocs import` (one request, a 17 MB tarball read as a stream, nothing unpacked). Serve:
`primarysource mcp --collection systemddocs`. Tools: `systemddocs_read`, `_outline`, `_search`, `_cite`, `_docs`,
`_status`.

Pin: manifest digest `5b8acd4e307f1aa32637e1fc50c02b56506fe06d54ae898e8659d9c4705626f0`. Licence **LGPL-2.1-or-later**
(an SPDX line in each page; `LICENSE.LGPL2.1`). Placement **layer**. Measured: 25 documents, 288 sections, 1927 blocks, 0
warnings.

The pages are DocBook 4.5 `refentry` files, read by `pkgdocs/readers/docbook.py`: the `DOCTYPE` is cut out before
parsing so nothing is fetched or expanded; entities taken from a shared file read as `[name]` and are listed in the
document's warnings; `xi:include` reads `[include] <href>`; a `varlistentry` is one block (`--opt, -o: text`).

Refs: `systemddocs:systemd-stub.7§Description` (bare `systemd-stub` also works). Section ids are the ordinal path after
NAME (1) and SYNOPSIS (2). The rendered man page of a newer release may differ from this pin.

## First use

With nothing imported, the first command or tool that reads data fetches the pinned edition itself (the 17 MB tarball,
read as a stream), unless the network setting is `offline` or the process is read-only. `status` never fetches. The
fetch is `pkgdocs`'s own: https only, the named hosts, one request a second, the manifest digest above checked against
the bytes read.

## An index from an older release

An edition imported before the index schema changed answers every search with `the index ... has schema version 1;
this primarysource reads version 2` (seen 2026-12-25 on the edition imported 2026-12-05). `primarysource systemddocs
import` writes the edition again with a current index; `status` does not open the index and so does not show it.

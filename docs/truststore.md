# `truststore`: system and library trust stores

Added 2026-12-12 for tlskit's optional platform backends (load the system certificate authorities on Windows, Linux,
macOS and the BSDs). The Win32, CNG and Schannel pages are Microsoft Learn's and are in `msdocs` (`docs/msdocs.md` §7).

```
primarysource truststore import                  # seven trees, one request a second
primarysource truststore import --tree apple
primarysource truststore search "explicitly distrusted"
primarysource truststore read "truststore:SecTrustSettings§SecTrustSettingsCopyCertificates"
primarysource mcp --collection truststore        # truststore_read, _search, _outline, _cite, _docs, _status
```

## 1. Trees

Each is a few files at a pinned commit (`primarysource/truststore/sources.py`), fetched one by one, or for Debian
unpacked in memory from the release tarball, and pinned by the manifest digest of the files (`catalogue.py`).

| tree | from | edition | licence (read in the file or the repository) | what it answers |
|---|---|---|---|---|
| `apple` | github.com/apple-oss-distributions/Security, `trust/headers/` | Security-61901.120.67 | APSL-2.0 (each header's notice) | `SecTrustCopyAnchorCertificates`, `SecTrustSettingsCopyCertificates`, the trust domains and `kSecTrustSettingsResultDeny` |
| `p11-kit` | github.com/p11-glue/p11-kit, `doc/manual/` | 0.26.6 | BSD-3-Clause (`COPYING`) | the trust policy module's anchor and blocklist paths; `trust(1)` |
| `debian` | deb.debian.org pool, `ca-certificates_20250419.tar.xz` | 20250419 | GPL-2.0-or-later (`debian/copyright`) | `update-ca-certificates(8)`, `README.Debian` |
| `freebsd` | github.com/freebsd/freebsd-src | release/15.2.0 | BSD-2-Clause (`certctl.8`); the CA store README states none | `certctl(8)`, the trusted and untrusted directories |
| `netbsd` | github.com/NetBSD/src | trunk 2026-12-12 | BSD-2-Clause | `certctl(8)` |
| `openbsd` | github.com/openbsd/src | master 2026-12-12 | ISC | `tls_load_file(3)`: `tls_default_ca_cert_file` |
| `openssl` | github.com/openssl/openssl, `doc/` | 4.1.1 | Apache-2.0 | default file and directory, trust and reject settings, the Windows ROOT store provider |

Debian's pool drops a version once it is replaced; the `debian` pin then needs moving to the new one.

Placement is volume: fetched by the user, never committed or shipped. Tests use invented text.

## 2. Readers

`cheader` (a column-0 comment and the declarations under it) and `mdoc` are new. `roff` is `man(7)`, lifted
unchanged with its tests from `claude/man-info-corpus-deae11` (e7aaa26); `docbook` is lifted unchanged with its tests
from `cursor/library-subjects` (ae1ea9e). Both files are byte-for-byte those, so the branches merge without a second
copy. p11-kit's `trust-module` is a DocBook `chapter`, which `catalogue.py` reads as a `refentry`.

## 3. Not imported, and why (read 2026-12-12)

| Source | Why not |
|---|---|
| developer.apple.com and support.apple.com pages | Apple's Website Terms of Use (<https://www.apple.com/legal/internet-services/terms/site.html>) forbid any robot, spider or other automatic device, "or any similar or equivalent manual process", to access or copy them. The open-source headers are used instead |
| `apple-oss-distributions/security_certificates` (Apple's root list, with its `removed` and `distrusted` material) | the repository states no licence |
| Fedora `update-ca-trust(8)` | src.fedoraproject.org's `robots.txt` disallows ClaudeBot and asks for a 5 s crawl delay; gitlab.com's (CentOS Stream's copy) disallows raw files. p11-kit's trust module documents the mechanism underneath, not Fedora's paths or command |
| Debian's copy on salsa.debian.org | `robots.txt` disallows raw files and archives; the release tarball from the Debian archive is used |

## 4. What has no authoritative source here

- **One file or directory that is "the Linux trust store".** Each distribution and each TLS library has its own.
  Only Debian's (and OpenSSL's defaults) is documented by a source above; nothing covers SUSE, Arch or Alpine.
- **Partial distrust** (a root trusted only for certificates issued before a date, as Mozilla's store has it): none of
  these documents says how a PEM bundle would carry it. `trust(1)` says none of its extract formats can store a
  blocklist entry that has no full certificate.
- **OpenBSD** documents where libtls takes its default roots from; no tool or distrust list was found.
- **Apple's evaluation rules** (how `trustd` applies its constraints and the system blocklist): the public headers give
  the contract of the trust settings API, not the built-in store's behaviour.

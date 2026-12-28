"""The `truststore` collection: how operating systems and libraries keep, extend and distrust root certificates.

One tree per publisher, each a few files at a pinned commit (`sources.py`; `docs/truststore.md` has the licence
evidence and what was left out). Win32 pages are not here: they are Microsoft Learn's and live in `msdocs`.

The collection's placement is **volume** (the strictest of its trees): fetched by the user, never baked into an
image. Each document records its own licence in its metadata.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # noqa: S405 - only serialises a tree the hardened reader built
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import replace

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers.cheader import read_cheader
from primarysource.pkgdocs.readers.docbook import read_docbook
from primarysource.pkgdocs.readers.mdoc import read_mdoc
from primarysource.pkgdocs.readers.pod import read_pod
from primarysource.pkgdocs.readers.roff import read_roff
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec
from primarysource.readers import xml
from primarysource.truststore import sources

_DOCTYPE = re.compile(rb"<!DOCTYPE\b(?:[^>\[]|\[.*?\])*>", re.DOTALL)
# p11-kit's own build entities, defined outside the file: kept as their names in brackets, as `docbook` does.
_ENTITY = re.compile(rb"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)([A-Za-z_][\w.-]*);")

LICENCE = Licence(
    spdx="LicenseRef-per-document",
    redistribute="volume",
    attribution=(
        "per document: Apple Security headers (c) Apple Inc. (APSL-2.0); p11-kit (BSD-3-Clause); "
        "Debian ca-certificates (GPL-2.0-or-later); FreeBSD (BSD-2-Clause); NetBSD (BSD-2-Clause); "
        "OpenBSD (ISC, and the OpenSSL licence on SSL_CTX_load_verify_locations); OpenSSL (Apache-2.0); "
        "openSUSE ca-certificates (GPL-2.0-or-later); Arch ca-certificates (GPL-2.0-or-later); "
        "Fedora Quick Docs (CC-BY-SA-3.0)"
    ),
    evidence="the licence header of each file, or the repository's COPYING, LICENSE.txt or debian/copyright",
)

_LICENCES = {
    "apple": "APSL-2.0",
    "p11-kit": "BSD-3-Clause",
    "debian": "GPL-2.0-or-later",
    "freebsd": "BSD-2-Clause",
    "netbsd": "BSD-2-Clause",
    "openbsd": "ISC",
    "openssl": "Apache-2.0",
    "opensuse": "GPL-2.0-or-later",
    "arch": "GPL-2.0-or-later",
    "fedora": "CC-BY-SA-3.0",
}
# a page whose own notice differs from its tree's: OpenBSD's copy of an OpenSSL page keeps the OpenSSL licence
_PATH_LICENCES = {"lib/libssl/man/SSL_CTX_load_verify_locations.3": "OpenSSL"}


def _plain(data: bytes, doc_id: str, title: str) -> Doc:
    """A text file as one section, a block per paragraph."""
    text = data.decode("utf-8", "strict").replace("\r\n", "\n")
    blocks = tuple(block.strip("\n") for block in text.split("\n\n") if block.strip())
    return Doc(doc_id, title, Unit.BLOCK, (Sec("1", title, 1, "text", blocks),))


def _chapter(data: bytes, doc_id: str) -> Doc:
    """A DocBook `chapter` (p11-kit's manual) read as a `refentry`: each `section` becomes a `refsect1` or
    `refsect2`, and the chapter's own paragraphs a first section. The DOCTYPE is cut out before parsing."""
    text = _ENTITY.sub(rb"[\1]", _DOCTYPE.sub(b"", data, count=1))
    root = xml.parse(text, sources.MAX_FILE, ignore_processing_instructions=True)
    title = " ".join((root.findtext("title") or doc_id).split())
    entry = ET.Element("refentry")
    intro = ET.SubElement(entry, "refsect1")
    ET.SubElement(intro, "title").text = "Overview"
    for child in root:
        if child.tag == "section":
            child.tag = "refsect1"
            for inner in child.findall("section"):
                inner.tag = "refsect2"
            entry.append(child)
        elif child.tag != "title":
            intro.append(child)
    doc = read_docbook(ET.tostring(entry), doc_id)
    return Doc(doc_id, title, doc.unit, doc.sections, doc.meta, doc.warnings)


def _document(tree: str, path: str, data: bytes) -> Doc:
    name = path.rsplit("/", 1)[-1]
    if name.endswith(".h"):
        return read_cheader(data, name.removesuffix(".h"))
    if name == "p11-kit-trust.xml":
        return _chapter(data, "trust-module")
    if name.endswith(".xml"):
        return read_docbook(data, name.removesuffix(".xml"))
    if name.endswith((".pod", ".pod.in")):
        stem = name.removesuffix(".in").removesuffix(".pod")
        return read_pod(data, stem)
    if tree == "debian" and name.endswith(".8"):
        return read_roff(data, name.removesuffix(".8"))
    if tree == "arch":
        return read_roff(data, "arch-update-ca-trust")
    if tree == "fedora":
        return _plain(data, "fedora-shared-system-certificates", "Using Shared System Certificates (Fedora)")
    if tree == "opensuse":
        if name.endswith(".8"):  # a man(7) page; Debian's has the same name
            return read_roff(data, f"opensuse-{name.removesuffix('.8')}")
        return _plain(data, "readme-opensuse", f"{path} ({tree})")
    if name.endswith((".8", ".3")):
        stem = name.rsplit(".", 1)[0]
        return read_mdoc(data, f"{tree}-{stem}")
    stem = "caroot-readme" if tree == "freebsd" else "readme-debian"
    return _plain(data, stem, f"{path} ({tree})")


def _build(tree: str) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        for path in sorted(files):
            doc = _document(tree, path, files[path])
            docs.append(doc.with_meta(path=path, licence=_PATH_LICENCES.get(path, _LICENCES[tree])))
        if not docs:
            raise LibError(f"no {tree} file was read", "the source layout may have changed")
        return Build(tuple(docs), {}, Counter())

    return build


_TITLES = {
    "apple": "Apple Security: certificate trust headers (SecTrust, SecTrustSettings, SecCertificate, SecPolicy)",
    "p11-kit": "p11-kit: the trust policy module and the trust command",
    "debian": "Debian ca-certificates: update-ca-certificates and README.Debian",
    "freebsd": "FreeBSD: certctl(8) and the CA root store README",
    "netbsd": "NetBSD: certctl(8)",
    "openbsd": "OpenBSD: CA file and directory loading in libtls, libssl and libcrypto",
    "opensuse": "openSUSE and SUSE: update-ca-certificates and its README",
    "arch": "Arch Linux: update-ca-trust(8)",
    "fedora": "Fedora: using the shared system certificates (update-ca-trust)",
    "openssl": "OpenSSL: default certificate locations, trust settings and the Windows ROOT store provider",
}

# tree -> (commit or, for Debian, which has none, the start of the digest; label; date; digest of the selected files)
_PINS: dict[str, tuple[str, str, str, str | None]] = {
    "apple": (
        sources.APPLE_COMMIT,
        "Security-61901.120.67",
        "2026-06-15",
        "dd04c1181ce077041964209435ed2151879c1753fd6ea467d3fca153c914bcc2",
    ),
    "p11-kit": (
        sources.P11KIT_COMMIT,
        "0.26.6",
        "2026-11-12",
        "3e5f135248507ae5ed925ce3e0ad250cae3a404a174c02b99ff2dc4c291256eb",
    ),
    "debian": (
        "da52958c6cdd0a525c0912475e26b36bae841a26",
        sources.DEBIAN_VERSION,
        "2025-04-19",
        "da52958c6cdd0a525c0912475e26b36bae841a269e0130912cd029281fea04ec",
    ),
    "freebsd": (
        sources.FREEBSD_COMMIT,
        "release/15.2.0",
        "2026-12-11",
        "5db3ea42be85ccd652e13323e003adea0f205bb7f25198b8dfde86337646f377",
    ),
    "netbsd": (
        sources.NETBSD_COMMIT,
        "trunk-2026-12-12",
        "2026-12-12",
        "99e59696b696ab588da572db62e6dabe3cb1d0ea64c24f14f81d7b07ee6f0121",
    ),
    "openbsd": (
        sources.OPENBSD_COMMIT,
        "master-2026-12-12",
        "2026-12-12",
        "4f6d8503a8a86076ba2a6751c9a030e3310fb17431e791887a3218a92c342890",
    ),
    "opensuse": (
        sources.OPENSUSE_COMMIT,
        "master-241e0ff",
        "2026-07-27",
        "70bd48b31c95e059f29a416f7e35b527c2a62366f2802fd72bbd2affecaaeabc",
    ),
    "arch": (
        "621c416f41d7e5849bf77e0b0f9feeb5ec1f4cb6",
        "ca-certificates-utils-20240618-1",
        "2024-06-18",
        "621c416f41d7e5849bf77e0b0f9feeb5ec1f4cb6c1c8c450050805a802fe3f9b",
    ),
    "fedora": (
        sources.FEDORA_COMMIT,
        "quick-docs-0e570ae",
        "2026-06-22",
        "72dd5c67d71575c990b468c61a15490c63d73b61c5b174e1a067ea4858f0fbbc",
    ),
    "openssl": (
        sources.OPENSSL_COMMIT,
        "openssl-4.1.1",
        "2026-12-01",
        "10964034c80a0aefa9d9de0148a1a39bdd76a5f7d25073c58f38c6deeedaaeb0",
    ),
}


def _tree(name: str) -> TreeSpec:
    commit, label, date, digest = _PINS[name]
    pin = Pin(commit, label, date, digest, (Source(sources.urls(name)[0]),))
    return TreeSpec(
        name=name,
        title=_TITLES[name],
        pins=(pin,),
        include=lambda path: True,
        build=_build(name),
        fetch_tar=lambda opener, throttle: sources.fetch_tar(name, opener, throttle),
    )


def _include(tree: str) -> Callable[[str], bool]:
    if tree == "debian":
        wanted: tuple[str, ...] = sources.DEBIAN_FILES
    else:
        wanted = tuple(sources.OTHER[tree]) if tree in sources.OTHER else sources.FILES[tree][2]
    return lambda path: path in wanted


SPEC = Spec(
    name="truststore",
    title="System trust stores",
    licence=LICENCE,
    trees=tuple(replace(t, include=_include(t.name)) for t in (_tree(n) for n in sources.TREES)),
    instructions=(
        "How trust stores work outside Windows, from the publishers' own source files, imported by the user: Apple's "
        "Security headers (SecTrustCopyAnchorCertificates in SecTrust, SecTrustSettingsCopyCertificates and the "
        "trust and deny results in SecTrustSettings), p11-kit's trust module and `trust` command, Debian's "
        "update-ca-certificates and the openSUSE, Arch and Fedora equivalents, certctl on FreeBSD and NetBSD, "
        "OpenBSD's libraries, and OpenSSL's default locations, trust settings and Windows store provider. Win32 and "
        "Schannel pages are in the msdocs collection. Loop: "
        "truststore_search('<words>') -> truststore_outline('<doc>') -> truststore_read('<ref>'). Every result names "
        "the edition read. Licences differ by document. If nothing is imported the error says how."
    ),
    example_refs=(
        "truststore:SecTrustSettings§SecTrustSettingsResult",
        "truststore:trust-module§Paths loaded by the Module",
        "truststore:freebsd-certctl§DESCRIPTION",
    ),
)

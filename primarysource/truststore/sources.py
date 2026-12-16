"""The files of each truststore tree, by address, and fetching them into the archive the shared importer reads.

None of these repositories is fetched whole: a tree is a handful of files at a commit (or, for Debian, out of the
release tarball in the Debian archive). They are fetched one by one, or unpacked from the tarball in memory, packed
as an uncompressed tar and handed to `Library.import_edition(archive=...)`, so the pin is what it is everywhere:
the manifest digest of the selected files. Addresses and each site's `robots.txt` were read on 2026-12-12.
"""

from __future__ import annotations

import lzma

from primarysource.errors import LibError
from primarysource.pkgdocs import fetch

_RAW = "https://raw.githubusercontent.com/"
MAX_FILE = 2_000_000
MAX_TARBALL = 4_000_000
MAX_UNPACKED = 40_000_000
TOP = "files"

APPLE_COMMIT = "97c3a4296c1ea06b0fe1877a7e616aa84450b5b2"
P11KIT_COMMIT = "f9813f90a51761dc75b5dcd8d9766466b8904f5c"
FREEBSD_COMMIT = "188a89823921121b43c933fdee8060a1775d8dab"
NETBSD_COMMIT = "80bd16a1b449afc5d51feb8c69048992a8319cca"
OPENBSD_COMMIT = "0e4e76f4286b2de326e4dc72a32013bfe8d76064"
OPENSSL_COMMIT = "e6d19b7ea82019f3b12f1dc6c291e4d7bda36e39"
OPENSUSE_COMMIT = "241e0ffff707c452bfe3b95fad91823796a8d4a1"
FEDORA_COMMIT = "0e570aec31d623989e8da6465a108f355cb3a193"
DEBIAN_VERSION = "20250419"
DEBIAN_URL = f"https://deb.debian.org/debian/pool/main/c/ca-certificates/ca-certificates_{DEBIAN_VERSION}.tar.xz"

# tree -> (repository, commit, paths). A path is also the file's name in the packed tar.
FILES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "apple": (
        "apple-oss-distributions/Security",
        APPLE_COMMIT,
        (
            "trust/headers/SecTrust.h",
            "trust/headers/SecTrustSettings.h",
            "trust/headers/SecCertificate.h",
            "trust/headers/SecPolicy.h",
        ),
    ),
    "p11-kit": (
        "p11-glue/p11-kit",
        P11KIT_COMMIT,
        ("doc/manual/p11-kit-trust.xml", "doc/manual/trust.xml"),
    ),
    "freebsd": (
        "freebsd/freebsd-src",
        FREEBSD_COMMIT,
        ("usr.sbin/certctl/certctl.8", "secure/caroot/README"),
    ),
    "netbsd": ("NetBSD/src", NETBSD_COMMIT, ("usr.sbin/certctl/certctl.8",)),
    "openbsd": (
        "openbsd/src",
        OPENBSD_COMMIT,
        (
            "lib/libtls/man/tls_load_file.3",
            "lib/libcrypto/man/X509_STORE_load_locations.3",
            "lib/libcrypto/man/X509_add1_trust_object.3",
            "lib/libssl/man/SSL_CTX_load_verify_locations.3",
        ),
    ),
    "opensuse": ("openSUSE/ca-certificates", OPENSUSE_COMMIT, ("README", "update-ca-certificates.8")),
    "openssl": (
        "openssl/openssl",
        OPENSSL_COMMIT,
        (
            "doc/man1/openssl-verification-options.pod",
            "doc/man1/openssl-x509.pod.in",
            "doc/man3/SSL_CTX_load_verify_locations.pod",
            "doc/man3/X509_get_default_cert_file.pod",
            "doc/man7/OSSL_STORE-winstore.pod",
            "doc/man7/openssl-env.pod",
        ),
    ),
}
DEBIAN_FILES = ("debian/README.Debian", "sbin/update-ca-certificates.8")
# Trees that are single files on hosts of their own: tree -> {path: address}. Arch's manual page is served as the
# latest version only, so its pin is the digest of the page, and a new package version fails it until it is moved.
OTHER: dict[str, dict[str, str]] = {
    "arch": {"update-ca-trust.8": "https://man.archlinux.org/man/update-ca-trust.8.raw"},
    "fedora": {
        "using-shared-system-certificates.adoc": "https://forge.fedoraproject.org/Docs/quick-docs/raw/commit/"
        f"{FEDORA_COMMIT}/modules/ROOT/pages/using-shared-system-certificates.adoc"
    },
}
TREES = (*FILES, "debian", *OTHER)


def urls(tree: str) -> list[str]:
    """The addresses a fetch of `tree` asks for."""
    if tree == "debian":
        return [DEBIAN_URL]
    if tree in OTHER:
        return list(OTHER[tree].values())
    repo, commit, paths = FILES[tree]
    return [f"{_RAW}{repo}/{commit}/{path}" for path in paths]


def unpack_debian(data: bytes) -> bytes:
    """The tar inside the `.tar.xz`, bounded."""
    decompressor = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    try:
        tar = decompressor.decompress(data, MAX_UNPACKED + 1)
    except lzma.LZMAError as exc:
        raise LibError(f"the Debian tarball does not decompress ({exc})", "fetch it again") from exc
    if len(tar) > MAX_UNPACKED or not decompressor.eof:
        raise LibError("the Debian tarball is larger than expected or truncated", "this is not the expected file")
    return tar


def fetch_tar(tree: str, opener: fetch.Opener | None = None, throttle: fetch.Throttle | None = None) -> bytes:
    """The tar of `tree`'s files, fetched one request a second."""
    wait = throttle or fetch.DEFAULT_THROTTLE
    addresses = urls(tree)
    source = fetch.Source(addresses[0])
    opener = opener or fetch._default_opener(source)  # noqa: SLF001 - the same redirect-restricted opener the tars use
    if tree == "debian":
        return unpack_debian(fetch.get_file(addresses[0], opener, wait, MAX_TARBALL))
    paths = tuple(OTHER[tree]) if tree in OTHER else FILES[tree][2]
    files = {path: fetch.get_file(url, opener, wait, MAX_FILE) for path, url in zip(paths, addresses, strict=True)}
    return fetch.pack(files, TOP)

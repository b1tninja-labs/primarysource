"""The pages this collection reads. A fixed list, never a crawl; metadata only, never text.

Each entry says what kind of document it is, because they are not alike: a `specification` is Yubico's own
description of a device-level protocol, a `reference` is a guide that does not call itself a specification, an
`sdk-manual` is documentation of Yubico's SDK that happens to show APDUs, and `source` is code. A result from
any of them names its kind. The URLs were located on 2026-12-21 from search digests and have not been read
whole (the two OpenPGP pages: given by the owner on 2026-12-23, not opened).
Six more SDK guide pages (Bio multi-protocol, Yubico OTP, get device info, PIV verify,
reset and set management key) were also named by the owner on 2026-12-23 and have not been opened; their titles
here are ours, from the addresses. `sync` reports a page that does not open.
Five more SDK pages, four PIV APDUs and the U2F command list, were approved by the owner on 2026-12-25, to settle
gaps a client of this library recorded.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from primarysource.errors import LibError

DOC = r"[a-z0-9]+(?:-[a-z0-9]+)*"
SECTION = r"[^#¶:§\s][^#¶:§]*"
DOC_ID = re.compile(DOC)
HOSTS = ("developers.yubico.com", "docs.yubico.com", "raw.githubusercontent.com")
DEV = "https://developers.yubico.com/"
SDK = "https://docs.yubico.com/yesdk/users-manual/"
KINDS = ("specification", "reference", "sdk-manual", "source")


@dataclass(frozen=True, slots=True)
class Page:
    id: str
    title: str
    url: str
    kind: str
    interface: str
    fmt: str = "html"
    """`html`, or `text` for source code, which is read as one fenced block."""

    @property
    def host(self) -> str:
        return self.url.split("/")[2]


PAGES: tuple[Page, ...] = (
    Page("ykoath", "YKOATH Protocol Specification", DEV + "OATH/YKOATH_Protocol.html", "specification", "oath"),
    Page(
        "oath-commands", "OATH commands and APDUs", SDK + "application-oath/oath-commands.html", "sdk-manual", "oath"
    ),
    Page(
        "piv-extensions",
        "Yubico extensions to PIV",
        DEV + "PIV/Introduction/Yubico_extensions.html",
        "specification",
        "piv",
    ),
    Page("piv-attestation", "PIV Attestation", DEV + "PIV/Introduction/PIV_attestation.html", "reference", "piv"),
    Page("piv-commands", "PIV commands", SDK + "application-piv/commands.html", "sdk-manual", "piv"),
    Page("pgp-attestation", "OpenPGP attestation", DEV + "PGP/Attestation.html", "reference", "openpgp"),
    Page(
        "openpgp-enhancements",
        "YubiKey 5.2.3 Enhancements to OpenPGP 3.4",
        DEV + "PGP/YubiKey_5.2.3_Enhancements_to_OpenPGP_3.4.html",
        "reference",
        "openpgp",
    ),
    Page(
        "config-reference",
        "YubiKey 5 Series Configuration Reference Guide",
        DEV + "yubikey-manager/Config_Reference.html",
        "reference",
        "management",
    ),
    Page(
        "set-device-info",
        "Set device info",
        SDK + "application-u2f/apdu/set-device-info.html",
        "sdk-manual",
        "management",
    ),
    Page(
        "bio-mpe",
        "YubiKey Bio Multi-protocol Edition",
        SDK + "sdk-programming-guide/bio-mpe.html",
        "sdk-manual",
        "bio",
    ),
    Page("yubico-otp", "Yubico OTP", SDK + "application-otp/yubico-otp.html", "sdk-manual", "otp"),
    Page(
        "get-device-info",
        "Get device info",
        SDK + "application-otp/commands-get-device-info.html",
        "sdk-manual",
        "management",
    ),
    Page("piv-verify", "PIV verify APDU", SDK + "application-piv/apdu/verify.html", "sdk-manual", "piv"),
    Page("piv-reset", "PIV reset APDU", SDK + "application-piv/apdu/reset-piv.html", "sdk-manual", "piv"),
    Page(
        "piv-set-mgmt-key",
        "PIV set management key APDU",
        SDK + "application-piv/apdu/set-mgmt-key.html",
        "sdk-manual",
        "piv",
    ),
    Page(
        "piv-auth-mgmt",
        "PIV authenticate management key APDU",
        SDK + "application-piv/apdu/auth-mgmt.html",
        "sdk-manual",
        "piv",
    ),
    Page("piv-metadata", "PIV get metadata APDU", SDK + "application-piv/apdu/metadata.html", "sdk-manual", "piv"),
    Page("piv-version", "PIV get version APDU", SDK + "application-piv/apdu/version.html", "sdk-manual", "piv"),
    Page("piv-attest", "PIV attest APDU", SDK + "application-piv/apdu/attest.html", "sdk-manual", "piv"),
    Page(
        "u2f-commands",
        "U2F commands and APDUs",
        SDK + "application-u2f/u2f-commands.html",
        "sdk-manual",
        "management",
    ),
    Page("otp-commands", "OTP commands and APDUs", SDK + "application-otp/otp-commands.html", "sdk-manual", "otp"),
    Page(
        "otp-read-status", "OTP read status", SDK + "application-otp/commands-read-status.html", "sdk-manual", "otp"
    ),
    Page(
        "otp-configure-slot",
        "OTP configure slot",
        SDK + "application-otp/commands-configure-slot.html",
        "sdk-manual",
        "otp",
    ),
    Page(
        "ykdef",
        "ykdef.h of yubikey-personalization (archived repository)",
        "https://raw.githubusercontent.com/Yubico/yubikey-personalization/master/ykcore/ykdef.h",
        "source",
        "otp",
        "text",
    ),
)

TERMS = (
    "Yubico grants no licence to copy or redistribute these pages (the Technical Manual says all rights "
    "reserved; the website terms of 2020-05-13 show no grant). The corpus stays on the reader's disk. "
    "Read the terms before syncing."
)


def page(doc_id: str) -> Page:
    for candidate in PAGES:
        if candidate.id == doc_id:
            return candidate
    raise LibError(f"no Yubico page {doc_id!r} in the catalogue", "yubico_docs lists the ids")


def check() -> None:
    """The catalogue is code, so a mistake in it is a packaging bug: ids unique and well formed, hosts allowed."""
    seen: set[str] = set()
    for item in PAGES:
        if not DOC_ID.fullmatch(item.id) or item.id in seen:
            raise ValueError(f"bad or duplicate page id {item.id!r}")
        seen.add(item.id)
        if item.kind not in KINDS or item.fmt not in ("html", "text") or item.host not in HOSTS:
            raise ValueError(f"page {item.id!r}: kind, format or host not allowed")
        if not item.url.startswith("https://"):
            raise ValueError(f"page {item.id!r}: not https")

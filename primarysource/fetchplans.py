"""What `primarysource fetch` runs for each collection, and why some are left out of `--all`.

One row per collection: the arguments of its own command (read from that command's argument parser, not from the
docs), and a kind (`fetchall` explains the four). A licence reading here is the one the collection's own docs record;
this table decides nothing about a licence. Open rows are what the docs say lets the owner copy the text, or what
another session recorded as needing nothing from the owner (`virtio`, `hvspec`).
"""

from __future__ import annotations

from primarysource.fetchall import GATED, HOLD, OPEN, OWNER, Plan

PLANS: tuple[Plan, ...] = (
    # --- open: a licence that lets the owner copy the text -------------------------------------------------------
    Plan(
        "rfc", OPEN, (("init", "--content", "all", "--no-embed"),), "about 10,000 documents; resumes where it stopped"
    ),
    Plan("gitdocs", OPEN, (("import",),), "GPL-2.0, 1.9 MB", once=True),
    Plan("debpolicy", OPEN, (("import",),), "GPL-2.0+, two trees", once=True),
    Plan("rpmdocs", OPEN, (("import",),), "GPL-2.0+, 1.2 MB", once=True),
    Plan("pms", OPEN, (("import",),), "CC BY-SA, 288 KB", once=True),
    Plan("pep", OPEN, (("import",),), "CC0 or public domain, 7 MB", once=True),
    Plan("kconfig", OPEN, (("import",),), "GPL-2.0, 57 KB", once=True),
    Plan("linuxhv", OPEN, (("import",),), "GPL-2.0; also fetches on first use", once=True),
    Plan("man", OPEN, (("import",),), "Linux man-pages, per-page licences, 2.8 MB", once=True),
    Plan("plan9", OPEN, (("import",),), "MIT; 68 MB downloaded for 3 MB of text", once=True),
    Plan("dotnet", OPEN, (("import",),), "MIT, six small files", once=True),
    Plan("truststore", OPEN, (("import",),), "seven trees under their own open licences", once=True),
    Plan("tianocore", OPEN, (("import",),), "BSD-2-Clause-Patent; 16 archives", once=True),
    Plan("c2sp", OPEN, (("import",),), "CC BY 4.0, 31 files", once=True),
    Plan("cfr", OPEN, (("import",),), "US government work, 20 MB", once=True),
    Plan("cavp", OPEN, (("fetch",),), "NIST works, credit line", once=True),
    Plan("usbids", OPEN, (("import",),), "GPL-2+ or BSD-3-Clause, 730 KB"),
    Plan("iana", OPEN, (("import", "--all"),), "CC0, one request per registry"),
    Plan("draft", OPEN, (("import", "--tracked"),), "IETF Trust TLP for drafts after 2015-03-25", once=True),
    Plan("ecma", OPEN, (("fetch",), ("sync",)), "copying allowed with the notice kept; about 2.5 minutes"),
    Plan("w3c", OPEN, (("sync",),), "Recommendations only (318); `sync --all` is 1,700 specs, about 50 minutes"),
    Plan("virtio", OPEN, (("fetch",),), "OASIS notice, QEMU GPL, virtio-fs CC BY-SA; also fetches on first use"),
    Plan("hvspec", OPEN, (("fetch",),), "also fetches on first use; the docs say no gate is needed"),
    Plan(
        "bbf", OPEN, (("import-models",),), "BSD-3 models, 10.7 MB; the TR-069 report PDF is not fetched", once=True
    ),
    Plan(
        "elf", OPEN, (("fetch",),), "8 sources are gated: --accept-terms adds them; 1 s between requests", gate=True
    ),
    Plan("dwarf", OPEN, (("fetch",),), "2 sources are gated; 60 s between requests, about 9 minutes", gate=True),
    Plan("card", OPEN, (("fetch",),), "1 source (GlobalPlatform) is gated", gate=True),
    Plan("msos", OPEN, (("sync",), ("import",)), "links through go.microsoft.com/fwlink are gated", gate=True),
    # --- gated: every source needs the owner's acceptance --------------------------------------------------------
    Plan("tcg", GATED, (("fetch",),), "single-copy licence, no redistribution; about 58 documents", gate=True),
    # --- hold: named on purpose ---------------------------------------------------------------------------------
    Plan("itur", HOLD, (("fetch",),), "ITU terms: personal, non-commercial use; about 20 MB"),
    Plan("itu", HOLD, (("sync", "--all"),), "ITU website terms: personal, non-commercial use; 29 editions"),
    Plan("usb", HOLD, (("fetch",),), "licence to evaluate, not to redistribute; 102 documents"),
    Plan("bluetooth", HOLD, (("fetch",),), "evaluation licence; about 874 MB and 85 minutes"),
    Plan(
        "msdocs", HOLD, (("fetch",),), "Learn terms: personal use; the hypervisor families already fetch on first use"
    ),
    Plan("fido", HOLD, (("fetch",),), "FIDO terms forbid commercial use; 59 documents, about 10 minutes"),
    Plan("uefi", HOLD, (("sync",),), "read-only specifications that grant no licence to distribute"),
    Plan("cimschema", HOLD, (("fetch",),), "no licence reading recorded; about 1,650 requests"),
    Plan(
        "sysvabi",
        HOLD,
        (("import",),),
        "the gABI is all rights reserved; i386 and most x86-64 state no licence",
        once=True,
    ),
    Plan("openspecs", HOLD, (("fetch",), ("sync",)), "no licence reading; about 185,000 pages, about 51 hours"),
    Plan("nist", HOLD, (("oscal",), ("fetch",)), "NIST works, but authorship is not recorded yet; needs pdftotext"),
    Plan("info", HOLD, (("import",),), "GFDL, but six tarballs, about 342 MB", once=True),
    Plan("cve", HOLD, (("sync",),), "CVE terms of use; about 650 MB, 1.3 GB on disk; needs git"),
    Plan("zim", HOLD, (("sync", "--group", "languages-core", "web-testing", "infra"),), "about 123 MB; needs libzim"),
    Plan("iec", HOLD, (("sync", "--free"),), "needs an IEC account and orders on it; no licence reading"),
    # --- owner: nothing to download -----------------------------------------------------------------------------
    Plan("posix", OWNER, (), "import the Open Group archive you downloaded: primarysource posix import <susv5.tgz>"),
    Plan("ieee802", OWNER, (), "needs an IEEE Xplore account and a browser; see docs/ieee.md"),
    Plan("iso", OWNER, (), "import the PDFs you bought: primarysource iso import"),
    Plan("gm", OWNER, (), "import your PDFs: primarysource gm import --accept-terms"),
    Plan("can", OWNER, (), "import your PDF: primarysource can import --accept-terms"),
    Plan("t10", OWNER, (), "import your PDFs: primarysource t10 import --accept-terms; drafts are members-only"),
    Plan("c706", OWNER, (), "import your PDF: primarysource c706 import --accept-terms; fetch needs --url and --yes"),
    Plan(
        "t13", OWNER, (), "import your PDFs: primarysource t13 import --accept-terms; t13.org downloads need a login"
    ),
    Plan(
        "nvme",
        OWNER,
        (),
        "import your PDFs: primarysource nvme import --accept-terms; fetch the archived revisions with --yes",
    ),
    Plan("ahci", OWNER, (), "import your PDF: primarysource ahci import --accept-terms; fetch ahci-1.3.1 with --yes"),
    Plan("sae", OWNER, (), "import your PDFs: primarysource sae import --accept-terms"),
    Plan("dmtf", OWNER, (), "import your PDFs: primarysource dmtf import <folder> --accept-terms"),
    Plan("chm", OWNER, (), "import your .chm files: primarysource chm import"),
    Plan("oid", OWNER, (), "derived from the itu collection's X.660"),
)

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
    Plan(
        "qemuspecs",
        OPEN,
        (("fetch",),),
        "GPL; git, two requests, a few hundred KB; also fetches on first use",
        once=True,
    ),
    Plan(
        "multiboot",
        OPEN,
        (("import",),),
        "copying-permission notice; git, two requests, ~60 KB; needs aiogit; also fetches on first use",
        once=True,
    ),
    Plan("man", OPEN, (("import",),), "Linux man-pages, per-page licences, 2.8 MB", once=True),
    Plan("plan9", OPEN, (("import",),), "MIT; 68 MB downloaded for 3 MB of text", once=True),
    Plan("dotnet", OPEN, (("import",),), "MIT, six small files", once=True),
    Plan("truststore", OPEN, (("import",),), "seven trees under their own open licences", once=True),
    Plan("tianocore", OPEN, (("import",),), "BSD-2-Clause-Patent; 16 archives", once=True),
    Plan("c2sp", OPEN, (("import",),), "CC BY 4.0, 31 files", once=True),
    Plan("cfr", OPEN, (("import",),), "US government work, 20 MB", once=True),
    Plan("cavp", OPEN, (("fetch",),), "NIST works, credit line", once=True),
    Plan("usbids", OPEN, (("import",),), "GPL-2+ or BSD-3-Clause, 730 KB"),
    Plan("pciids", OPEN, (("import",),), "GPL-2+ or BSD-3-Clause, 1.7 MB (380 KB gzipped)"),
    Plan(
        "ethertypes",
        OPEN,
        (("import",),),
        "IANA ieee-802-numbers.txt open; IEEE eth.txt (1.9 MB) is gated; robots.txt read first, paced",
        gate=True,
    ),
    Plan("iana", OPEN, (("import", "--all"),), "CC0, one request per registry"),
    Plan(
        "draft",
        OPEN,
        (("import", "--tracked"),),
        "IETF Trust TLP for drafts after 2015-03-25; keeps stored revisions",
    ),
    Plan("ecma", OPEN, (("fetch",), ("sync",)), "copying allowed with the notice kept; about 2.5 minutes"),
    Plan("w3c", OPEN, (("sync",),), "Recommendations only (318); `sync --all` is 1,700 specs, about 50 minutes"),
    Plan("virtio", OPEN, (("fetch",),), "OASIS notice, QEMU GPL, virtio-fs CC BY-SA; also fetches on first use"),
    Plan("hvspec", OPEN, (("fetch",),), "also fetches on first use; the docs say no gate is needed"),
    Plan(
        "bbf", OPEN, (("import-models",),), "BSD-3 models, 10.7 MB; the TR-069 report PDF is not fetched", once=True
    ),
    Plan("dwarf", OPEN, (("fetch",),), "2 sources are gated; 60 s between requests, about 9 minutes", gate=True),
    Plan(
        "nicdocs",
        OPEN,
        (("fetch",),),
        "5 PDFs, about 24 MB, all behind the terms gate; reads robots.txt, 5 s apart",
        gate=True,
    ),
    Plan(
        "e1000docs",
        OPEN,
        (("fetch",),),
        "2 PDFs, about 7 MB, both behind the terms gate; reads robots.txt, 5 s apart",
        gate=True,
    ),
    Plan(
        "nicsrc",
        OPEN,
        (("fetch",),),
        "6 kernel C files at the v7.3 commit and 2 docs.kernel.org guides, about 270 KB, GPL-2.0, no gate; "
        "reads robots.txt, 3 s apart",
    ),
    Plan(
        "amd",
        OPEN,
        (("fetch",),),
        "15 files, about 110 MB (the PPR zip is read 7 times), all behind the terms gate",
        gate=True,
    ),
    Plan("intel", OPEN, (("fetch",),), "3 documents, about 27 MB, all behind the terms gate", gate=True),
    Plan(
        "redfish",
        OPEN,
        (("fetch",), ("schema", "fetch")),
        "2 PDFs (8 MB) and 2 ZIPs (DSP8010 74 MB, DSP8011 3 MB) from www.dmtf.org; no gate, no first-use fetch",
    ),
    Plan(
        "pmci",
        OPEN,
        (("fetch",),),
        "29 documents (MCTP, PLDM, SPDM, NC-SI), 16 MB, from dmtf.org; no gate, no first-use fetch",
    ),
    Plan(
        "dmtfmgmt",
        OPEN,
        (("fetch",),),
        "15 documents (OVF, WS-Management, CIM-RS, CADF, CIMI ...), 18 MB, from dmtf.org; no gate",
    ),
    Plan("smbios", OPEN, (("fetch",),), "1 document (DSP0134), 1.3 MB, from dmtf.org; no gate, no first-use fetch"),
    Plan(
        "arm",
        OPEN,
        (("fetch",), ("mrs", "fetch")),
        "13 ABI PDFs (3 MB, CC BY-SA 4.0) from github.com and one 5.8 MB BSD archive from developer.arm.com; "
        "the 8 Arm manuals are import-only: arm fetch --file DOC_ID=PATH",
    ),
    Plan(
        "x86platform",
        OPEN,
        (("fetch",),),
        "7 device references and the BIOS Boot Specification (about 3 MB) from university mirrors "
        "and 5 Intel documents from cdrdv2.intel.com, whose robots.txt disallows it; all behind the terms gate; "
        "the TI datasheet and Plug and Play BIOS are import-only: x86platform fetch --file DOC_ID=PATH",
        gate=True,
    ),
    Plan("riscv", OPEN, (("fetch",),), "9 PDFs (14 MB, CC-BY-4.0) from github.com release assets; no gate"),
    Plan("msos", OPEN, (("sync",), ("import",)), "links through go.microsoft.com/fwlink are gated", gate=True),
    Plan("compfmt", OPEN, (("import",),), "public domain (xz) and copy-with-notice (LZ4); two requests", once=True),
    Plan("distdocs", OPEN, (("import",),), "GPL-2.0; two trees", once=True),
    Plan("dtspec", OPEN, (("import",),), "Apache-2.0; under 150 KB", once=True),
    Plan("ghidrahelp", OPEN, (("import",),), "Apache-2.0; about 20 KB of text", once=True),
    Plan("kerneldocs", OPEN, (("import",), ("import", "--commit", "v6.12")), "GPL-2.0; two versions", once=True),
    Plan("m17", OPEN, (("import",),), "GFDL-1.3+, code samples GPL-2.0+; 0.1 MB", once=True),
    Plan("hackrf", OPEN, (("import",),), "GPL-2.0; HackRF RST manual, about 0.1 MB", once=True),
    Plan("sigmf", OPEN, (("import",),), "CC-BY-SA-4.0; SigMF sources", once=True),
    Plan("rtlsdr", OPEN, (("import",),), "GPL-2.0+; rtl-sdr man pages and headers", once=True),
    Plan("gnuradio", OPEN, (("import",),), "GPL-3.0+; GNU Radio man pages and GRC YAML", once=True),
    Plan("bladerf", OPEN, (("import",),), "MIT metadata; bladeRF Markdown", once=True),
    Plan("uhd", OPEN, (("import",),), "GPL-3.0; UHD host/docs", once=True),
    Plan("libiio", OPEN, (("import",),), "LGPL-2.1+; libiio RST", once=True),
    Plan("limesuiteng", OPEN, (("import",),), "Apache-2.0; Lime Suite NG RST", once=True),
    Plan("soapysdr", OPEN, (("import",),), "BSL-1.0; SoapySDR README and headers", once=True),
    Plan("mcpspec", OPEN, (("import",),), "Apache-2.0 and MIT; 2.2 MB", once=True),
    Plan("pkcs11", OPEN, (("fetch",),), "OASIS notice allows copying; 2 documents"),
    Plan("openid", OPEN, (("fetch",),), "OIDF notice allows reproduction for implementing; 40 pages, 6.4 MB"),
    Plan(
        "saml",
        OPEN,
        (("fetch",),),
        "OASIS notice allows copying, SAML2int is CC-BY-SA-4.0; 38 PDFs and 2 pages, 13 MB",
    ),
    Plan(
        "mailbcp",
        OPEN,
        (("fetch",),),
        "OGL-3.0; M3AAWG states no terms, local reading only; 1 PDF and 1 page, 0.5 MB",
    ),
    Plan("secureboot", OPEN, (("import",),), "BSD-2-Clause(-Patent) and LGPL-2.1; 3.2 MB, 82 requests", once=True),
    Plan("supplychain", OPEN, (("import",),), "Apache-2.0, CC-BY-3.0, Community-Spec-1.0; about 1.7 MB", once=True),
    Plan("systemddocs", OPEN, (("import",),), "LGPL-2.1+; 17 MB tarball", once=True),
    Plan("uapi", OPEN, (("import",),), "CC-BY-4.0; about 1 MB", once=True),
    # --- gated: every source needs the owner's acceptance --------------------------------------------------------
    Plan("tcg", GATED, (("fetch",),), "single-copy licence, no redistribution; about 58 documents", gate=True),
    Plan("openssh", GATED, (("import",),), "PROTOCOL files state no licence; 206 KB", once=True, gate=True),
    Plan("pcsc", GATED, (("fetch",),), "no licence or terms stated; 17 documents", gate=True),
    Plan("globalplatform", GATED, (("fetch",),), "GlobalPlatform License Agreement; 1 document", gate=True),
    Plan("unicode", GATED, (("fetch",),), "personal or internal use only; 1 document", gate=True),
    # --- hold: named on purpose ---------------------------------------------------------------------------------
    Plan(
        "elf",
        HOLD,
        (("fetch",),),
        "gABI all rights reserved, others state no licence; 8 more sources are gated (--accept-terms)",
        gate=True,
    ),
    Plan("card", HOLD, (("fetch",),), "PC/SC grants no licence; GlobalPlatform is gated (--accept-terms)", gate=True),
    Plan("linuxdoc", HOLD, (("import",),), "GPL-2.0, but about 225 MB; also fetches on first use", once=True),
    Plan(
        "archfmt", HOLD, (("import", "--allow-unpinned"),), "no digests recorded: trusts what it fetches", once=True
    ),
    Plan("itur", HOLD, (("fetch",),), "ITU terms: personal, non-commercial use; about 20 MB"),
    Plan(
        "linuxsrc",
        HOLD,
        (("fetch",),),
        "56 files, about 1.1 MB, over git from the GitHub mirror (no web page); held until the owner runs it",
    ),
    Plan(
        "qemusrc",
        HOLD,
        (("fetch",),),
        "39 files, about 430 KB, over git from the GitHub mirror of QEMU (no web page); held until the owner runs it",
    ),
    Plan(
        "edk2src",
        HOLD,
        (("fetch",),),
        "31 headers, 1.4 MB, over git from EDK II on GitHub (no web page); held until the owner runs it",
    ),
    Plan(
        "libyal",
        HOLD,
        (("import",),),
        "GFDL-1.3+; 13 trees, about 1 MB; held until the owner approves the download list in docs/libyal.md",
        once=True,
    ),
    Plan("itu", HOLD, (("sync", "--all"),), "ITU website terms: personal, non-commercial use; 29 editions"),
    Plan("usb", HOLD, (("fetch",),), "licence to evaluate, not to redistribute; 102 documents"),
    Plan("bluetooth", HOLD, (("fetch",),), "evaluation licence; about 874 MB and 85 minutes"),
    Plan(
        "msdocs",
        HOLD,
        (("fetch",),),
        "Learn terms: personal use; Authenticode is gated (--accept-terms)",
        gate=True,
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
    Plan("yubico", HOLD, (("sync",),), "Yubico grants no licence to redistribute; 57 pages, one request a second"),
    Plan("gnupg", HOLD, (("sync",),), "no licence reading; 4 documents and the pages two indexes link to"),
    # --- owner: nothing to download -----------------------------------------------------------------------------
    Plan("posix", OWNER, (), "import the Open Group archive you downloaded: primarysource posix import <susv5.tgz>"),
    Plan("ieee802", OWNER, (), "needs an IEEE Xplore account and a browser; see docs/ieee.md"),
    Plan("iso", OWNER, (), "import the PDFs you bought: primarysource iso import"),
    Plan("gm", OWNER, (), "import your PDFs: primarysource gm import --accept-terms"),
    Plan("can", OWNER, (), "import your PDF: primarysource can import --accept-terms"),
    Plan(
        "t10",
        OWNER,
        (),
        "import your PDFs: primarysource t10 import --accept-terms; final drafts are members-only",
    ),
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
    Plan(
        "mips",
        OWNER,
        (),
        "import the PDFs you have: primarysource mips fetch --file DOC_ID=PATH (no official copy is fetchable)",
    ),
    Plan("chm", OWNER, (), "import your .chm files: primarysource chm import"),
    Plan(
        "cdrom", OWNER, (), "put the El Torito and P128x PDFs and their text in its sources folder, then cdrom import"
    ),
    Plan(
        "sdkheaders",
        OWNER,
        (),
        "import your SDK headers: primarysource sdkheaders import <Include folder> --accept-terms",
    ),
    Plan("oid", OWNER, (), "derived from the itu collection's X.660"),
)

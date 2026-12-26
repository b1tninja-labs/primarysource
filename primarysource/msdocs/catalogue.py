"""What the msdocs collection holds: a fixed list of Microsoft documents, and what was searched for and not found.

The list is not read from a site: each entry is a page or file a person chose, with its address, so a fetch asks
for exactly those addresses. The text is never in this repository; `primarysource msdocs fetch` stores it in the
collection's home. Addresses, dates and terms were read on 2026-12-04 (`docs/msdocs.md`).
"""

from __future__ import annotations

from dataclasses import dataclass

from primarysource import terms
from primarysource.msdocs import (
    enroll_pages,
    hyperv_pages,
    pdbrs_pages,
    platform_pages,
    symstore_pages,
    tbs_pages,
    wmi_pages,
)

LEARN = "learn"
DOCX = "docx"
GITHUB = "github"
"""A markdown file of a GitHub repository, asked for at a fixed commit."""
HOSTS = ("learn.microsoft.com", "download.microsoft.com", "raw.githubusercontent.com")
LEARN_BASE = "https://learn.microsoft.com/en-us/"

LEARN_TERMS = (
    "Microsoft Learn Terms of Use (https://learn.microsoft.com/en-us/legal/termsofuse, ms.date 2025-05-12): the "
    "Services are for personal and non-commercial use; copying, distributing or posting them needs Microsoft's "
    "written consent. This collection keeps a private copy in the user's own home for local search and never "
    "redistributes it."
)
DOCX_TERMS = (
    "Its own LICENSE AGREEMENT (read in the file): provided to aid development of certificate-signing tools; "
    "reproduction and derivative works need permission; Microsoft grants a royalty-free patent license on "
    "reasonable and non-discriminatory terms for software tools that generate digital signatures and for EFI "
    "firmware that verifies them, in PE/COFF images only. Local index only; never committed or redistributed."
)
TERMS = terms.Terms("msdocs", "Microsoft")
"""The gate for fetching what a licence in the file itself restricts: the Authenticode document (its LICENSE AGREEMENT
needs permission for reproduction), by the owner's assertion `PRIMARYSOURCE_MSDOCS_ACCEPT_TERMS=1`. Learn pages and
the MIT-licensed `pdb-rs` pages need none (`docs/msdocs.md` §3 and §10)."""

PDBRS_TERMS = (
    "MIT License, Copyright (c) Microsoft Corporation (https://github.com/microsoft/pdb-rs, LICENSE, read "
    "2026-12-13). The repository calls its documents non-authoritative. Kept in the user's own home."
)


@dataclass(frozen=True, slots=True)
class Entry:
    """One document: `id` is the ref's document part; `url` is the address asked for (Learn may redirect to
    `?view=...`; the page's canonicalUrl is recorded when it has one)."""

    id: str
    title: str
    url: str
    kind: str
    family: str
    status: str
    """`current` (the live Learn page as retrieved), `historical` (a dated document that points elsewhere) or
    `non-authoritative` (its own authors say it is not a specification)."""
    note: str = ""

    @property
    def restricted(self) -> bool:
        """Whether fetching it needs the owner's `PRIMARYSOURCE_MSDOCS_ACCEPT_TERMS`: a document whose own licence
        asks for permission (the Authenticode document)."""
        return self.kind == DOCX

    @property
    def terms(self) -> str:
        return {DOCX: DOCX_TERMS, GITHUB: PDBRS_TERMS}.get(self.kind, LEARN_TERMS)


def _learn(doc: str, title: str, path: str, family: str, note: str = "") -> Entry:
    return Entry(doc, title, LEARN_BASE + path, LEARN, family, "current", note)


ENTRIES: tuple[Entry, ...] = (
    _learn("pe-format", "PE Format - Win32 apps", "windows/win32/debug/pe-format", "pe"),
    Entry(
        "authenticode-pe",
        "Windows Authenticode Portable Executable Signature Format",
        "https://download.microsoft.com/download/9/c/5/9c5b2167-8017-4bae-9fde-d599bac8184a/Authenticode_PE.docx",
        DOCX,
        "pe",
        "historical",
        "Version 1.0 of March 21, 2008 (history: July 29, 2008, two URLs changed). Names SHA1 and MD5 only; its own "
        "text sends readers to the PE format page for the latest information. Figure 1 is a picture and is not kept.",
    ),
    _learn("arm64ec", "Arm64EC for Windows 11 apps on Arm", "windows/arm/arm64ec", "arm"),
    _learn(
        "arm64ec-build", "Get started with Arm64EC apps for Windows 11 on Arm", "windows/arm/arm64ec-build", "arm"
    ),
    _learn("arm64ec-abi", "Understanding Arm64EC ABI and assembly code", "windows/arm/arm64ec-abi", "arm"),
    _learn("arm64x-pe", "Arm64X PE Files", "windows/arm/arm64x-pe", "arm", "includes the Arm64X pure forwarder idea"),
    _learn(
        "arm64x-build",
        "Build Arm64X Files",
        "windows/arm/arm64x-build",
        "arm",
        "has the 'Building an Arm64X pure forwarder DLL' section",
    ),
    _learn(
        "arm-x86-emulation",
        "How emulation works on Arm",
        "windows/arm/apps-on-arm-x86-emulation",
        "arm",
        "x86 on Arm; does not describe CHPE",
    ),
    _learn(
        "arm64ec-abi-conventions",
        "Overview of ARM64EC ABI conventions",
        "cpp/build/arm64ec-windows-abi-conventions",
        "arm-abi",
    ),
    _learn(
        "arm64-abi-conventions",
        "Overview of ARM64 ABI conventions",
        "cpp/build/arm64-windows-abi-conventions",
        "arm-abi",
        "the Windows on Arm ABI conventions",
    ),
    _learn(
        "arm-migration-issues",
        "Common Microsoft C++ ARM Migration Issues",
        "cpp/build/common-visual-cpp-arm-migration-issues",
        "arm-abi",
        "the nearest Microsoft page to 'common Arm64EC porting issues': it is not Arm64EC-specific",
    ),
    _learn(
        "load-config-32",
        "IMAGE_LOAD_CONFIG_DIRECTORY32 structure",
        "windows/win32/api/winnt/ns-winnt-image_load_config_directory32",
        "load-config",
    ),
    _learn(
        "load-config-64",
        "IMAGE_LOAD_CONFIG_DIRECTORY64 structure",
        "windows/win32/api/winnt/ns-winnt-image_load_config_directory64",
        "load-config",
    ),
    _learn(
        "hyperv-generation",
        "Should I create a generation 1 or 2 virtual machine in Hyper-V?",
        "windows-server/virtualization/hyper-v/plan/should-i-create-a-generation-1-or-2-virtual-machine-in-hyper-v",
        "hyperv",
        "the Generation 1 (BIOS, legacy network adapter) versus Generation 2 (UEFI, synthetic adapter) comparison",
    ),
    _learn(
        "hyperv-create-vm",
        "Create a virtual machine in Hyper-V",
        "windows-server/virtualization/hyper-v/get-started/create-a-virtual-machine-in-hyper-v",
        "hyperv",
    ),
    _learn(
        "hyperv-set-vmfirmware",
        "Set-VMFirmware (Hyper-V)",
        "powershell/module/hyper-v/set-vmfirmware",
        "hyperv",
        "boot order, including the network adapter as a boot device on a Generation 2 VM",
    ),
    _learn(
        "hyperv-add-vmnetworkadapter",
        "Add-VMNetworkAdapter (Hyper-V)",
        "powershell/module/hyper-v/add-vmnetworkadapter",
        "hyperv",
        "-IsLegacy adds the legacy network adapter a Generation 1 VM uses for PXE",
    ),
    _learn(
        "hyperv-set-vmbios",
        "Set-VMBios (Hyper-V)",
        "powershell/module/hyper-v/set-vmbios",
        "hyperv",
        "-StartupOrder on a Generation 1 VM, where Set-VMFirmware does not apply",
    ),
    _learn(
        "hyperv-integration-service",
        "Make your own integration services",
        "windows-server/virtualization/hyper-v/make-integration-service",
        "hyperv-guest",
        "Hyper-V sockets (AF_HYPERV): registering a service GUID on the host and connecting from host and guest. "
        "The address under virtualization/hyper-v-on-windows/user-guide/ redirects here",
    ),
    _learn(
        "hyperv-architecture",
        "Hyper-v Architecture",
        "windows-server/virtualization/hyper-v/architecture",
        "hyperv",
        "root and child partitions, VMBus, VSP and VSC, and a glossary that names the VM worker process (VMWP)",
    ),
    _learn(
        "hyperv-integration-services",
        "Manage Hyper-V Integration Services",
        "windows-server/virtualization/hyper-v/manage/manage-hyper-v-integration-services",
        "hyperv-guest",
        "turning the integration services (including data exchange) on and off in the host and the guest",
    ),
    _learn(
        "hyperv-enhanced-session",
        "Share devices with Hyper-V Windows virtual machines (Enhanced Session Mode)",
        "windows-server/virtualization/hyper-v/enhanced-session-mode",
        "hyperv-guest",
        "VMConnect over Remote Desktop; the user-guide/ address the notes used redirects here",
    ),
    _learn(
        "exfat-specification",
        "exFAT File System Specification",
        "windows/win32/fileio/exfat-specification",
        "exfat",
    ),
    _learn(
        "pktmon",
        "Packet Monitor (Pktmon)",
        "windows-server/networking/technologies/pktmon/pktmon",
        "pktmon",
    ),
    _learn("pktmon-command", "pktmon", "windows-server/administration/windows-commands/pktmon", "pktmon"),
    _learn("pktmon-start", "pktmon start", "windows-server/administration/windows-commands/pktmon-start", "pktmon"),
    _learn(
        "pktmon-filter-add",
        "pktmon filter add",
        "windows-server/administration/windows-commands/pktmon-filter-add",
        "pktmon",
    ),
    _learn(
        "pktmon-etl2pcap",
        "pktmon etl2pcap",
        "windows-server/administration/windows-commands/pktmon-etl2pcap",
        "pktmon",
        "converts a capture to pcapng for Wireshark",
    ),
)


_MI_KINDS = (
    ("nf", "function", wmi_pages.FUNCTIONS),
    ("ns", "structure", wmi_pages.STRUCTURES),
    ("ne", "enumeration", wmi_pages.ENUMERATIONS),
    ("nc", "callback", wmi_pages.CALLBACKS),
)


def _mi_api() -> tuple[Entry, ...]:
    """The MI API pages of `wmi_pages`; the id is `<kind>-<name>`, e.g. `nf-mi_session_getinstance`."""
    found = [
        _learn(
            f"{kind}-{name}",
            f"{name} {label} (mi.h)",
            f"windows/win32/api/mi/{kind}-mi-{name}",
            "mi-api",
        )
        for kind, label, names in _MI_KINDS
        for name in names
    ]
    return (
        _learn("mi-header", "Mi.h header", "windows/win32/api/mi/", "mi-api", "the index of every mi.h page"),
        _learn(
            "mi-overview",
            "Windows Management Infrastructure (MI) - Win32 apps",
            "windows/win32/api/_wmi_v2/",
            "mi-api",
            "the reference overview: every function, structure and enumeration with a one-line description",
        ),
        *found,
    )


_KINDS = {"nf": "function", "ns": "structure", "ne": "enumeration"}


def _platform() -> tuple[Entry, ...]:
    """The certificate store, CNG, Schannel and trust pages of `platform_pages`. A reference page's id is its
    Learn address tail without the repeated header: `nf-ncrypt-ncryptsignhash`."""
    api = [
        _learn(
            f"{kind}-{header}-{name.lower()}",
            f"{name} {_KINDS[kind]} ({header}.h)",
            f"windows/win32/api/{header}/{kind}-{header}-{name.lower()}",
            family,
        )
        for family, header, kind, names in platform_pages.API
        for name in names
    ]
    pages = [
        _learn(doc, title, path, family)
        for family, rows in (
            ("schannel", platform_pages.SCHANNEL_PAGES),
            ("cng", platform_pages.CNG_PAGES),
            ("trust", platform_pages.TRUST_PAGES),
        )
        for doc, title, path in rows
    ]
    on_demand = Entry(
        "automatic-root-certificates-update",
        "Automatic Root Certificates Update Configuration",
        LEARN_BASE + "previous-versions/windows/it-pro/windows-server-2008-R2-and-2008/cc733922(v=ws.10)",
        LEARN,
        "trust",
        "historical",
        "Windows Server 2008 R2: the page that says a root missing from the local list is looked for on Windows "
        "Update when a certificate that needs it is presented. `policy-csp-admx-icm` says it now.",
    )
    requirements = Entry(
        "trusted-root-program-requirements",
        "Program Requirements - Microsoft Trusted Root Program",
        LEARN_BASE + "security/trusted-root/program-requirements",
        LEARN,
        "trust",
        "historical",
        "The page says it is superseded: the requirements are now kept at "
        "https://github.com/TrustedRootProgram/Program-Requirements.",
    )
    return (*api, *pages, on_demand, requirements)


def _tbs() -> tuple[Entry, ...]:
    """The TPM Base Services (tbs.h) reference and overview pages of `tbs_pages`; ids as for `_platform`."""
    api = [
        _learn(
            f"{kind}-tbs-{name.lower()}",
            f"{name} {_KINDS[kind]} (tbs.h)",
            f"windows/win32/api/tbs/{kind}-tbs-{name.lower()}",
            "tbs",
        )
        for kind, names in tbs_pages.API
        for name in names
    ]
    pages = [_learn(doc, title, path, "tbs") for doc, title, path in tbs_pages.PAGES]
    return (*api, *pages)


_MI_GUIDE = "previous-versions/windows/desktop/wmi_v2/"
_MI_GUIDE_PAGES = (
    ("mi-guide", "Windows Management Infrastructure (MI)", "windows-management-infrastructure"),
    ("mi-guide-why", "Why Use MI", "why-use-mi-"),
    ("mi-guide-whats-new", "What's New in MI", "what-s-new-in-mi"),
    ("mi-guide-clients", "MI Providers and Clients", "mi-providers-and-clients-node-page"),
    ("mi-guide-best-practices", "Best Practices for MI Provider and Client Development", "wmi-best-practices"),
    (
        "mi-guide-dev-environment",
        "How to Configure the MI Development Environment",
        "how-to--configure-the-mi-development-environment",
    ),
    ("mi-guide-native-client", "How to Implement a Native MI Client", "how-to-implement-a-native-mi-client"),
    (
        "mi-guide-native-enumerate",
        "How to Enumerate All Instances of a Class (C/C++)",
        "how-to--enumerate-all-instances-of-a-class",
    ),
    (
        "mi-guide-native-get",
        "How to Get a Specific Instance of a Class (C/C++)",
        "how-to--get-a-specific-instance-of-a-class--c-c---",
    ),
    (
        "mi-guide-native-query",
        "How to Query for Specific Instances of a Class (C/C++)",
        "how-to--query-for-specific-instances-of-a-class--c-c---",
    ),
    ("mi-guide-managed-client", "How to Implement a Managed MI Client", "how-to-implement-a-managed-mi-client"),
    (
        "mi-guide-managed-enumerate",
        "How to Enumerate All Instances of a Class (C#)",
        "how-to-enumerate-all-instances-of-a-class",
    ),
    (
        "mi-guide-managed-get",
        "How to Get a Specific Instance of a Class (C#)",
        "how-to-get-a-specific-instance-of-a-class",
    ),
    (
        "mi-guide-managed-query",
        "How to Query for Specific Instances of a Class (C#)",
        "how-to-query-for-specific-instances-of-a-class",
    ),
)
_HYPERV_V2 = "windows/win32/hyperv_v2/"
_HYPERV_V2_PAGES = (
    ("hyperv-v2-portal", "Hyper-V WMI provider (V2)", "windows-virtualization-portal"),
    ("msvm-computersystem", "Msvm_ComputerSystem class", "msvm-computersystem"),
    ("msvm-virtualsystemsettingdata", "Msvm_VirtualSystemSettingData class", "msvm-virtualsystemsettingdata"),
    (
        "msvm-virtualsystemmanagementservice",
        "Msvm_VirtualSystemManagementService class",
        "msvm-virtualsystemmanagementservice",
    ),
    ("msvm-securityservice", "Msvm_SecurityService class", "msvm-securityservice"),
    (
        "msvm-securityservice-setkeyprotector",
        "SetKeyProtector method of the Msvm_SecurityService class",
        "msvm-securityservice-setkeyprotector",
    ),
    (
        "msvm-securityservice-getkeyprotector",
        "GetKeyProtector method of the Msvm_SecurityService class",
        "msvm-securityservice-getkeyprotector",
    ),
    (
        "msvm-securityservice-modifysecuritysettings",
        "ModifySecuritySettings method of the Msvm_SecurityService class",
        "msvm-securityservice-modifysecuritysettings",
    ),
    ("msvm-securitysettingdata", "Msvm_SecuritySettingData class", "msvm-securitysettingdata"),
    (
        "msvm-emulatedethernetportsettingdata",
        "Msvm_EmulatedEthernetPortSettingData class",
        "msvm-emulatedethernetportsettingdata",
    ),
    (
        "msvm-syntheticethernetportsettingdata",
        "Msvm_SyntheticEthernetPortSettingData class",
        "msvm-syntheticethernetportsettingdata",
    ),
    (
        "msvm-ethernetportallocationsettingdata",
        "Msvm_EthernetPortAllocationSettingData class",
        "msvm-ethernetportallocationsettingdata",
    ),
    ("msvm-virtualethernetswitch", "Msvm_VirtualEthernetSwitch class", "msvm-virtualethernetswitch"),
    ("msvm-externalethernetport", "Msvm_ExternalEthernetPort class", "msvm-externalethernetport"),
    ("msvm-bootsourcesettingdata", "Msvm_BootSourceSettingData class", "msvm-bootsourcesettingdata"),
    ("msvm-memorysettingdata", "Msvm_MemorySettingData class", "msvm-memorysettingdata"),
    ("msvm-processorsettingdata", "Msvm_ProcessorSettingData class", "msvm-processorsettingdata"),
    ("msvm-imagemanagementservice", "Msvm_ImageManagementService class", "msvm-imagemanagementservice"),
    ("msvm-concretejob", "Msvm_ConcreteJob class", "msvm-concretejob"),
    ("msvm-guestcommunicationservice", "Msvm_GuestCommunicationService class", "msvm-guestcommunicationservice"),
    (
        "addkvpitems-msvm-virtualsystemmanagementservice",
        "AddKvpItems method of the Msvm_VirtualSystemManagementService class",
        "addkvpitems-msvm-virtualsystemmanagementservice",
    ),
    ("hyperv-v2-querying-networking", "Querying networking objects", "querying-networking-objects"),
)

ENTRIES = (
    *ENTRIES,
    *_mi_api(),
    *_platform(),
    *_tbs(),
    *(_learn(doc, title, _MI_GUIDE + tail, "mi-guide") for doc, title, tail in _MI_GUIDE_PAGES),
    *(_learn(doc, title, _HYPERV_V2 + tail, "hyperv-wmi") for doc, title, tail in _HYPERV_V2_PAGES),
)


@dataclass(frozen=True, slots=True)
class Missing:
    """A topic searched for on 2026-12-04 and not found as a Microsoft document, with what was found instead."""

    topic: str
    finding: str


def _pdbrs() -> tuple[Entry, ...]:
    """The `pdbrs_pages` documents. `pdb/msf` is `pdb-msf`, `codeview/types/lf_pointer` is `codeview-lf_pointer`,
    and a page at the top of `docs/` is `pdbrs-<name>`."""
    base = f"https://raw.githubusercontent.com/microsoft/pdb-rs/{pdbrs_pages.COMMIT}/docs/"
    found = []
    for path, title in pdbrs_pages.PAGES:
        parts = path.split("/")
        area, stem = (parts[0], parts[-1]) if len(parts) > 1 else ("pdbrs", parts[0])
        doc = area if stem == area else f"{area}-{stem}"
        family = "codeview" if area == "codeview" else "pdb"
        note = "from microsoft/pdb-rs, which calls its documents non-authoritative"
        found.append(Entry(doc, title, f"{base}{path}.md", GITHUB, family, "non-authoritative", note))
    return tuple(found)


ENTRIES += _pdbrs()


def _enroll() -> tuple[Entry, ...]:
    """The enrollment pages of `enroll_pages`; an interface's id is the Learn address tail (`nn-certenroll-...`)."""
    interfaces = [
        _learn(
            f"nn-{header}-{name.lower()}",
            f"{name} interface ({header}.h)",
            f"windows/win32/api/{header}/nn-{header}-{name.lower()}",
            "enroll",
        )
        for header, names in enroll_pages.INTERFACES
        for name in names
    ]
    pages = [_learn(doc, title, path, "enroll") for doc, title, path in enroll_pages.PAGES]
    return (*pages, *interfaces)


ENTRIES += _enroll()


def _hyperv() -> tuple[Entry, ...]:
    """The Hypervisor TLFS pages (`tlfs-<path>`, the landing page `tlfs`), the Windows Hypervisor Platform and
    instruction emulator pages (`whp-<tail>`) of `hyperv_pages`. The Hyper-V sockets page is
    `hyperv-integration-service` of the `hyperv-guest` family, catalogued first: one address is one entry."""
    tlfs = [
        _learn(
            "tlfs" if path == "tlfs" else "tlfs-" + path.replace("/", "-"),
            f"Hypervisor Specification: {path}",
            hyperv_pages.TLFS_BASE + path,
            "tlfs",
        )
        for path in hyperv_pages.TLFS
    ]
    whp = [
        _learn(
            "whp-" + path.rsplit("/", 1)[-1],
            f"Windows Hypervisor Platform API: {path.rsplit('/', 1)[-1]}",
            hyperv_pages.API_BASE + path,
            "whp",
        )
        for path in hyperv_pages.WHP
    ]
    return (*tlfs, *whp)


ENTRIES += _hyperv()


def _symstore() -> tuple[Entry, ...]:
    """The symbol store, symbol server and symbol path pages of `symstore_pages`, and the public symbol server's
    licence terms (family `symstore`; the id is the address tail)."""
    pages = [_learn(doc, title, symstore_pages.DEBUGGER + doc, "symstore") for doc, title in symstore_pages.PAGES]
    doc, title, path = symstore_pages.LICENCE
    return (*pages, _learn(doc, title, path, "symstore"))


ENTRIES += _symstore()


NOT_FOUND: tuple[Missing, ...] = (
    Missing(
        "CHPE / x86-on-Arm hybrid binary layout",
        "not found as a document: no Microsoft page describes it. Microsoft's copy of the WDK header ntimage.h "
        "(https://github.com/microsoft/wdkmetadata, generation/WDK/IdlHeaders/km/ntimage.h; copyright Microsoft, all "
        "rights reserved) declares IMAGE_CHPE_METADATA_X86 and IMAGE_CHPE_RANGE_ENTRY. Not fetched.",
    ),
    Missing(
        "IMAGE_ARM64EC_METADATA, pointed to by the load configuration",
        "not found as a document: load-config-64 names the pointer field CHPEMetadataPointer only. The same "
        "ntimage.h declares IMAGE_ARM64EC_METADATA, IMAGE_ARM64EC_REDIRECTION_ENTRY and "
        "IMAGE_ARM64EC_CODE_RANGE_ENTRY_POINT "
        "(field names, no description). Not fetched; winnt.h of SDK 10.0.26100.0 does not declare them.",
    ),
    Missing(
        "Dynamic value relocation table (DVRT) records, including the Arm64X relocations",
        "not found as a document: load-config-64 names the DynamicValueRelocTable fields only. The declarations are "
        "in the SDK's winnt.h (table and entry structures) and in ntimage.h (IMAGE_DYNAMIC_RELOCATION_ARM64X and the "
        "Arm64X fixup records); no Microsoft text found says how the loader applies them. Not fetched.",
    ),
    Missing(
        "Common Arm64EC porting issues (a page of that name)",
        "not found under that name; the closest are arm64ec-abi, arm64ec-abi-conventions and arm-migration-issues.",
    ),
    Missing(
        "Hyper-V PXE or network boot (a page of that name)",
        "not found: Learn searches for Hyper-V PXE and network boot on 2026-12-05 returned no such page. The "
        "relevant facts are in hyperv-generation (Generation 1 legacy adapter, Generation 2 network boot), "
        "hyperv-set-vmfirmware (boot order) and hyperv-add-vmnetworkadapter (-IsLegacy).",
    ),
    Missing(
        "Hyper-V sockets and enhanced session pages under virtualization/hyper-v-on-windows/user-guide/",
        "not at that address: on 2026-12-16 .../user-guide/make-integration-service and .../user-guide/"
        "enhanced-session-mode redirect to windows-server/virtualization/hyper-v/, which is what hyperv-integration-"
        "service and hyperv-enhanced-session use. The develop/ section address (virtualization/hyper-v-on-windows/"
        "develop/) returned 404.",
    ),
    Missing(
        "New-VMSwitch and New-NetFirewallRule reference pages",
        "not added: the rdpkit and pxekit notes do not cite them (pxekit marks both as unconfirmed, not fetched), "
        "so no page was chosen for them.",
    ),
    Missing(
        "pingme.txt in a symbol store",
        "not found: no page of the symstore family (searched 2026-12-20 over every page listed in docs/msdocs.md) "
        "mentions pingme.txt. The store layout pages name index2.txt (two-tier), 000Admin (convertstore.exe's lock "
        "folder), file.ptr and refs.ptr; the file's role is not documented here.",
    ),
    Missing(
        "The rule for compressed symbol file names (ending in an underscore) in a store",
        "not found as a naming rule: symstore-command-line-options describes /compress [CAB|ZIP] and "
        "advanced-symsrv-use says a compressed file is kept compressed in mid-level stores and expanded in the "
        "bottom-most store. Underscore names appear only as examples in configuring-the-registry (UriTiers: "
        "widget.dl_ beside widget.dll and file.ptr; UriFilter: foo.pd_ for HTTP and UNC compressed requests); "
        "no page states the rule for forming them.",
    ),
    Missing(
        "The 32-hex-digit PDB signature plus age directory name, spelled out",
        "not found as one statement: symstore says lookups use signature and age for a .pdb and time stamp and size "
        "for an image, and symbol-storage-format shows .dbg and .pdb directory examples only; the GUID form of the "
        "PDB directory is not described in words.",
    ),
    Missing(
        "Pages named symbol-server-and-symbol-stores, symsrv-ini, using-symstore (Learn address guesses)",
        "404 on 2026-12-20 under windows-hardware/drivers/debugger/; the pages that exist are "
        "symbol-stores-and-symbol-servers and advanced-symsrv-use.",
    ),
)


DISAGREES: dict[str, str | dict[str, str]] = {
    # document: what it says that files on disk do not bear out (checked 2026-12-19, docs/msdocs.md §9). A page with
    # several sections maps section id to text, so a read warns only about the sections it returns.
    "pe-format": {
        "load-configuration-layout": "offset 0 is called Characteristics; files hold Size there",
        "machine-types": "Arm64EC and Arm64X images hold machine 0x8664 and 0xAA64 (0xA641 is in import libraries)",
        "import-header": "ARM64EC import members carry three strings, not two",
        "import-name-type": "name type 4 is used by ARM64EC import members and is not listed",
        "archive-member-headers": "Arm64EC libraries have a third member, /<ECSYMBOLS>/, before the longnames member",
        "debug-type": "types 12, 13 and 14 are in use but not listed",
        "extended-dll-characteristics": "value 0x80 is in use but not described",
        "the-pdata-section": "ARM64 .pdata entries are 8 bytes, a format the page does not give",
    },
    "codeview-symbols": {
        "symbols-summary": "S_GDATA32 and S_LDATA32 are given as 0x1007 and 0x1008; files hold 0x110C and 0x110D",
        "symbol-record-framing": "record padding is zero bytes, not F1 F2 F3",
    },
    "codeview-s_end": "scopes opened by S_INLINESITE (0x114D) end with 0x114E, not S_END",
    "codeview-s_procs": (
        "p_end is the stream offset of the closing record (counting the 4-byte signature), not relative "
        "to the procedure record"
    ),
    "codeview-s_local": (
        "flags is declared uint32_t; in files it is 16 bits and the name follows at once; "
        "DEFRANGE_REGISTER carries an 8-byte address range (offset, section, length) before its gaps"
    ),
    "codeview-s_inlinesite": "S_INLINESITE (0x114D) carries binary annotations too, not only S_INLINESITE2",
    "codeview-s_frameproc": "bit 12 of flags is set in most records, though bits 9 to 31 are said to be zero",
    "codeview-s_compile": "reserved bits 17 and 19 of the flags are set by some compilers",
    "codeview-types": "the summary lists LF_ARRAY as 0x1502; it is 0x1503, as the LF_ARRAY page says",
    "codeview-lf_arglist": "an argument list can have many referrers, not exactly one",
    "codeview-lf_fieldlist": (
        "F1 to F3 padding bytes sit between and after the members; the page does not mention them"
    ),
    "codeview-lf_udt_src_line": "in compiler PDBs file_name is an IPI LF_STRING_ID index, not a /names offset",
    "codeview-lf_buildinfo": "a 16-bit count comes before the item ids; the declared structure leaves it out",
    "codeview-primitive_types": (
        "bit 3 is set in used indexes (0x08, 0x7A, 0x7B), though it is said to be always zero"
    ),
    "codeview-number": "the example 04 80 fe ff ff ff is labelled LF_LONG but 0x8004 is LF_ULONG",
    "pdb-msf": "the worked example puts big_stream_pages_map at 0x3C; it is at 0x34, as the structure says",
    "pdb-dbi_stream": "every PDB sampled holds version 19990903; none holds the 20091201 the page calls current",
    "pdb-dbi_modules": "old_module_index is 0 in every module, not the module's index the page asks for",
    "pdb-globals": (
        "the global symbol index also holds S_PROCREF (0x1125) and thread records, which the list leaves "
        "out; the public symbol address map is sorted by (segment, offset), not by name; the page says "
        "both"
    ),
    "pdb-tpi_stream": (
        "other than UDT names, records hash as CRC-32 (initial state 0, no final complement) over the "
        "whole record; LF_UDT_SRC_LINE and LF_UDT_MOD_SRC_LINE hash their 4-byte UDT index with the name "
        "hash; the page is silent"
    ),
    "pdb-pdbi_stream": (
        "present_mask_size counts 32-bit words, ceil(hash_size/32), so it is not at least num_hashes*4"
    ),
    "pdb-names_stream": "strings_size need not be a multiple of 4",
}


def find(doc: str) -> Entry | None:
    return next((e for e in ENTRIES if e.id == doc), None)

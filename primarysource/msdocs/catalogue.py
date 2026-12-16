"""What the msdocs collection holds: a fixed list of Microsoft documents, and what was searched for and not found.

The list is not read from a site: each entry is a page or file a person chose, with its address, so a fetch asks
for exactly those addresses. The text is never in this repository; `primarysource msdocs fetch` stores it in the
collection's home. Addresses, dates and terms were read on 2026-12-04 (`docs/msdocs.md`).
"""

from __future__ import annotations

from dataclasses import dataclass

from primarysource.msdocs import platform_pages, wmi_pages

LEARN = "learn"
DOCX = "docx"
HOSTS = ("learn.microsoft.com", "download.microsoft.com")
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
    """`current` (the live Learn page as retrieved) or `historical` (a dated document that points elsewhere)."""
    note: str = ""

    @property
    def terms(self) -> str:
        return DOCX_TERMS if self.kind == DOCX else LEARN_TERMS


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


_KINDS = {"nf": "function", "ns": "structure"}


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
        "Update when a certificate that needs it is presented. No current page found says it in those terms.",
    )
    return (*api, *pages, on_demand)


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
    ("hyperv-v2-querying-networking", "Querying networking objects", "querying-networking-objects"),
)

ENTRIES = (
    *ENTRIES,
    *_mi_api(),
    *_platform(),
    *(_learn(doc, title, _MI_GUIDE + tail, "mi-guide") for doc, title, tail in _MI_GUIDE_PAGES),
    *(_learn(doc, title, _HYPERV_V2 + tail, "hyperv-wmi") for doc, title, tail in _HYPERV_V2_PAGES),
)


@dataclass(frozen=True, slots=True)
class Missing:
    """A topic searched for on 2026-12-04 and not found as a Microsoft document, with what was found instead."""

    topic: str
    finding: str


NOT_FOUND: tuple[Missing, ...] = (
    Missing(
        "CHPE / x86-on-Arm hybrid binary layout (CHPE metadata, code ranges, redirection metadata)",
        "not found: no Microsoft page documents it. 'How emulation works on Arm' (arm-x86-emulation) does not name "
        "CHPE. The structure appears only in third-party headers (LLVM, LIEF) and in winnt.h, which is part of the "
        "Windows SDK, not a document.",
    ),
    Missing(
        "IMAGE_ARM64EC_METADATA / CHPE metadata pointed to by the load configuration",
        "not found: load-config-64 lists the field CHPEMetadataPointer (and DynamicValueRelocTable, "
        "EnclaveConfigurationPointer, VolatileMetadataPointer) in the structure, with no definition of what they "
        "point to; load-config-32 and the PE format page's load configuration section do not name them.",
    ),
    Missing(
        "Dynamic value relocation table (DVRT) record layouts, including the Arm64X relocation records",
        "not found: load-config-64 names DynamicValueRelocTable, DynamicValueRelocTableOffset and "
        "DynamicValueRelocTableSection as fields; no Microsoft page defines the records. arm64x-pe describes an "
        "Arm64X file as two sets of code and entry points in one file, not how the second view is applied.",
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
        "PDB / MSF file format",
        "not found as a document. The official material is the microsoft-pdb repository on GitHub "
        "(https://github.com/microsoft/microsoft-pdb): source code, archived, MIT licence (its LICENSE file), "
        "whose README says the format 'has not been officially documented'. "
        "Not fetched: it is C++ source, not a document.",
    ),
    Missing(
        "CodeView debug information (symbol and type records)",
        "partly: the PE format page covers the debug directory and debug types (.debug section). The record formats "
        "are in microsoft-pdb's cvinfo.h (source, MIT), not fetched. No Learn page describes them.",
    ),
)


def find(doc: str) -> Entry | None:
    return next((e for e in ENTRIES if e.id == doc), None)

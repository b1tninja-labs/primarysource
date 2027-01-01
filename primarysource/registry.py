"""The collection registry: how the core finds a library without importing it.

A collection (`nist`, `itu`, `ieee`, ...) is one corpus with its own database, tool-name prefix, declared unit
and ref grammar (PLAN.md §5.8). The core never imports a collection by name. It reads two sources of
`name -> "module:attribute"` targets and imports a target only when that collection is asked for:

- `BUILTIN`: the collections that ship in this package as subpackages, each behind its own extra;
- the `primarysource.collections` entry-point group: a separately installed package that registers itself the
  same way, for a collection with its own licence or release cadence.

Either way the target is a module attribute holding a `Collection`. A collection whose extra is not installed
fails with a `LibError` that names the install command, never with a bare `ImportError`.
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Any

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.refs import RefParser

ENTRY_POINT_GROUP = "primarysource.collections"

# name -> "module:attribute" or "module:attribute [extra]", the entry-point spelling. A collection is added here
# when it moves in (PLAN.md §6). Without "[extra]" the extra is the collection's name; two collections that share
# one extra both name it (`[ieee]` is also an umbrella, but only ieee802 needs it).
BUILTIN: dict[str, str] = {
    "rfc": "primarysource.rfc.collection:COLLECTION [rfc]",
    "nist": "primarysource.nist.collection:COLLECTION",
    "usb": "primarysource.usb.collection:COLLECTION",
    "itu": "primarysource.itu.collection:COLLECTION",
    "posix": "primarysource.ieee:POSIX [posix]",
    "ieee802": "primarysource.ieee:IEEE802 [ieee]",
    "iana": "primarysource.iana:COLLECTION [iana]",
    "cavp": "primarysource.cavp:COLLECTION",
    "usbids": "primarysource.usbids:COLLECTION",
    "ethertypes": "primarysource.ethertypes:COLLECTION",
    "pciids": "primarysource.pciids:COLLECTION",
    "draft": "primarysource.draft.collection:COLLECTION [draft]",
    "c2sp": "primarysource.c2sp:C2SP",
    "bbf": "primarysource.bbf:BBF [bbf]",
    "ecma": "primarysource.ecma:ECMA [ecma]",
    "openspecs": "primarysource.openspecs:OPENSPECS",
    "gitdocs": "primarysource.gitdocs:COLLECTION",
    "debpolicy": "primarysource.debpolicy:COLLECTION",
    "rpmdocs": "primarysource.rpmdocs:COLLECTION",
    "pms": "primarysource.pms:COLLECTION",
    "pep": "primarysource.pep:COLLECTION",
    "m17": "primarysource.m17:COLLECTION",
    "hackrf": "primarysource.hackrf:COLLECTION",
    "sigmf": "primarysource.sigmf:COLLECTION",
    "rtlsdr": "primarysource.rtlsdr:COLLECTION",
    "gnuradio": "primarysource.gnuradio:COLLECTION",
    "bladerf": "primarysource.bladerf:COLLECTION",
    "uhd": "primarysource.uhd:COLLECTION",
    "libiio": "primarysource.libiio:COLLECTION",
    "limesuiteng": "primarysource.limesuiteng:COLLECTION",
    "soapysdr": "primarysource.soapysdr:COLLECTION",
    "kconfig": "primarysource.kconfig:COLLECTION",
    "linuxhv": "primarysource.linuxhv:COLLECTION",
    "linuxdoc": "primarysource.linuxdoc:COLLECTION",
    "qemuspecs": "primarysource.qemuspecs:COLLECTION",
    "multiboot": "primarysource.multiboot:COLLECTION",
    "mcpspec": "primarysource.mcpspec:COLLECTION",
    "ghidrahelp": "primarysource.ghidrahelp:COLLECTION",
    "linuxsrc": "primarysource.linuxsrc:COLLECTION [linuxsrc]",
    "qemusrc": "primarysource.qemusrc:COLLECTION [qemusrc]",
    "edk2src": "primarysource.edk2src:COLLECTION [edk2src]",
    "iso": "primarysource.iso:ISO [iso]",
    "iec": "primarysource.iec:IEC",
    "gm": "primarysource.gm:COLLECTION [gm]",
    "bluetooth": "primarysource.bluetooth:COLLECTION [bluetooth]",
    "can": "primarysource.can:CAN [can]",
    "t10": "primarysource.t10:COLLECTION [t10]",
    "c706": "primarysource.c706:COLLECTION [c706]",
    "t13": "primarysource.t13:COLLECTION [t13]",
    "nvme": "primarysource.nvme:COLLECTION [nvme]",
    "ahci": "primarysource.ahci:COLLECTION [ahci]",
    "sae": "primarysource.sae:SAE [sae]",
    "uefi": "primarysource.uefi:UEFI",
    "tianocore": "primarysource.tianocore:COLLECTION",
    "msos": "primarysource.msos:MSOS [msos]",
    "oid": "primarysource.oid:OID",
    "zim": "primarysource.zim.collection:COLLECTION [zim]",
    "cve": "primarysource.cve.collection:COLLECTION",
    "chm": "primarysource.chm:COLLECTION",
    "fido": "primarysource.fido:COLLECTION",
    "w3c": "primarysource.w3c:COLLECTION",
    "msdocs": "primarysource.msdocs:COLLECTION",
    "dmtf": "primarysource.dmtf:DMTF [dmtf]",
    "cimschema": "primarysource.cimschema:COLLECTION",
    "sysvabi": "primarysource.sysvabi:COLLECTION",
    "supplychain": "primarysource.supplychain:COLLECTION",
    "openssh": "primarysource.openssh:COLLECTION",
    "secureboot": "primarysource.secureboot:COLLECTION",
    "libyal": "primarysource.libyal:COLLECTION",
    "truststore": "primarysource.truststore:COLLECTION",
    "plan9": "primarysource.plan9:COLLECTION",
    "dotnet": "primarysource.dotnet:COLLECTION",
    "elf": "primarysource.elf:COLLECTION [elf]",
    "dwarf": "primarysource.dwarf:COLLECTION [dwarf]",
    "nicsrc": "primarysource.nicsrc:COLLECTION [nicsrc]",
    "tcg": "primarysource.tcg:COLLECTION [tcg]",
    "card": "primarysource.card:COLLECTION [card]",
    "hvspec": "primarysource.hvspec:COLLECTION [hvspec]",
    "nicdocs": "primarysource.nicdocs:COLLECTION [nicdocs]",
    "e1000docs": "primarysource.e1000docs:COLLECTION [e1000docs]",
    "amd": "primarysource.amd:COLLECTION [amd]",
    "intel": "primarysource.intel:COLLECTION [intel]",
    "smbios": "primarysource.smbios:COLLECTION [smbios]",
    "arm": "primarysource.arm:COLLECTION [arm]",
    "mips": "primarysource.mips:COLLECTION [mips]",
    "riscv": "primarysource.riscv:COLLECTION [riscv]",
    "x86platform": "primarysource.x86platform:COLLECTION [x86platform]",
    "redfish": "primarysource.redfish:COLLECTION [redfish]",
    "pmci": "primarysource.pmci:COLLECTION [pmci]",
    "dmtfmgmt": "primarysource.dmtfmgmt:COLLECTION [dmtfmgmt]",
    "pcsc": "primarysource.pcsc:COLLECTION [pcsc]",
    "pkcs11": "primarysource.pkcs11:COLLECTION [pkcs11]",
    "globalplatform": "primarysource.globalplatform:COLLECTION [globalplatform]",
    "openid": "primarysource.openid:COLLECTION [openid]",
    "saml": "primarysource.saml:COLLECTION [saml]",
    "mailbcp": "primarysource.mailbcp:COLLECTION [mailbcp]",
    "man": "primarysource.man:COLLECTION",
    "info": "primarysource.info:COLLECTION",
    "virtio": "primarysource.virtio:COLLECTION",
    "cfr": "primarysource.cfr:COLLECTION",
    "itur": "primarysource.itur:COLLECTION [itur]",
    "unicode": "primarysource.unicode:COLLECTION [unicode]",
    "sdkheaders": "primarysource.sdkheaders:COLLECTION",
    "distdocs": "primarysource.distdocs:COLLECTION",
    "systemddocs": "primarysource.systemddocs:COLLECTION",
    "uapi": "primarysource.uapi:COLLECTION",
    "kerneldocs": "primarysource.kerneldocs:COLLECTION",
    "cdrom": "primarysource.cdrom:COLLECTION",
    "compfmt": "primarysource.compfmt:COLLECTION",
    "archfmt": "primarysource.archfmt:COLLECTION",
    "dtspec": "primarysource.dtspec:COLLECTION",
    "yubico": "primarysource.yubico:YUBICO",
    "gnupg": "primarysource.gnupg:GNUPG [gnupg]",
}

_NAME = re.compile(r"[a-z][a-z0-9]*")
_SPEC = re.compile(r"\s*(?P<target>[\w.]+:[\w.]+)\s*(?:\[\s*(?P<extra>[\w-]+)\s*\])?\s*")


def _split(spec: str) -> tuple[str, str | None]:
    """`module:attribute [extra]` -> (`module:attribute`, `extra` or None)."""
    match = _SPEC.fullmatch(spec)
    if match is None:
        raise LibError(f"malformed collection target {spec!r}", "expected 'module:attribute [extra]'")
    return match["target"], match["extra"]


@dataclass(frozen=True, slots=True)
class Collection:
    """What the core needs to know to serve a collection. Builders (index, readers, tools) are added as the core
    grows; this is the part every collection has today.

    `server` and `cli` are "module:attribute" targets, imported only when used, so a collection can be listed and
    described without its extra installed: `server` names the `MCPServer` object, `cli` a `main(argv)` function
    that runs the collection's own commands."""

    name: str
    title: str
    prefix: str
    unit: Unit
    grammar: RefParser
    server: str = ""
    cli: str = ""
    identify: str = ""
    """A "module:function" taking an `identify.Probe` and returning `identify.Candidate`s: how this collection
    recognises its own documents in a supplied file. Empty when it has none."""

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(self.name):
            raise ValueError(f"collection name {self.name!r} must be lowercase letters and digits")
        if self.prefix not in ("", f"{self.name}_"):
            raise ValueError(f"tool prefix for {self.name!r} must be {self.name + '_'!r} or empty")


@dataclass(frozen=True, slots=True)
class _Target:
    spec: str
    install: str
    # the hint when the collection's MCP server is what is missing: its own extra plus primarysource[mcp]
    server_install: str = ""


def _targets() -> dict[str, _Target]:
    """Every registered collection, without importing any of them. A built-in wins over a plugin of the same
    name, so an installed package cannot shadow one shipped here."""
    found: dict[str, _Target] = {}
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        dist = ep.dist.name if ep.dist is not None else ep.name
        target, extra = _split(ep.value)
        package = f"{dist}[{extra}]" if extra else dist
        found[ep.name] = _Target(target, f'pip install "{package}"', f'pip install "{package}" "primarysource[mcp]"')
    for name, spec in BUILTIN.items():
        target, extra = _split(spec)
        found[name] = _Target(
            target,
            f'pip install "primarysource[{extra or name}]"',
            f'pip install "primarysource[{extra or name},mcp]"',
        )
    return found


def targets() -> Mapping[str, _Target]:
    """Every registered collection, for passing to `load` when several are loaded at once. Each call reads the
    entry points of every installed distribution (about 0.1 s where there are a few hundred), so a loop that
    loads collections calls this once, not `load(name)` alone once per name."""
    return _targets()


def available() -> tuple[str, ...]:
    """Names of every registered collection, sorted. Nothing is imported."""
    return tuple(sorted(_targets()))


def load(name: str, targets: Mapping[str, _Target] | None = None) -> Collection:
    """Import and return one collection, or raise a `LibError` that says what to do."""
    known = _targets() if targets is None else targets
    target = known.get(name)
    if target is None:
        names = ", ".join(sorted(known)) or "none"
        raise LibError(f"no collection named {name!r} (registered: {names})", "primarysource collections")
    module_name, _, attribute = target.spec.partition(":")
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        raise LibError(
            f"collection {name!r} needs {exc.name!r}, which is not installed", action=target.install
        ) from exc
    collection = getattr(module, attribute, None)
    if not isinstance(collection, Collection) or collection.name != name:
        raise LibError(f"{target.spec} does not hold the {name!r} collection", "")
    return collection


def attribute(collection: Collection, spec: str, what: str) -> Any:
    """Import a collection's `server` or `cli` target, mapping a missing dependency to the install hint."""
    if not spec:
        raise LibError(f"collection {collection.name!r} has no {what}", "")
    module_name, _, name = spec.partition(":")
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        target = _targets().get(collection.name)
        if target is None:
            action = f'pip install "primarysource[{collection.name}]"'
        else:
            action = target.server_install if what == "server" and target.server_install else target.install
        raise LibError(
            f"the {collection.name!r} {what} needs {exc.name!r}, which is not installed", action=action
        ) from exc
    return getattr(module, name)

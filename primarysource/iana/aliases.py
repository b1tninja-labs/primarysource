"""Typed aliases: a short name for the registry people actually mean, so a caller need not know IANA's file and
registry ids. `dhcp-option` is `bootp-dhcp-parameters§options` and matches the `value` column; `port` is the whole
`service-names-port-numbers` registry and matches its `number` column (so a port finds its tcp, udp and sctp rows).

An alias is accepted wherever a ref is (`iana_read`, `iana_lookup`, the CLI): `dhcp-option`, `dhcp-option#93`,
`dhcp-option¶5`. Ids and columns were read from the real files on 2026-12-05; IANA renumbers registry ids
(`dhcpv6-parameters-2`) now and then, so `tests/test_iana_aliases.py` checks each alias against the catalogue and
`iana_list` shows what each one resolves to.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Alias:
    name: str
    file: str
    registry: str
    """The registry id inside `file`."""
    columns: tuple[str, ...] = ("value", "hex")
    """The columns a number is matched against (a range in one counts)."""
    hex_columns: tuple[str, ...] = ()
    """Columns whose digits are hexadecimal even without a `0x` prefix (an Ethertype's `0800`)."""
    note: str = ""


ALIASES: dict[str, Alias] = {
    a.name: a
    for a in (
        Alias("dhcp-option", "bootp-dhcp-parameters", "options", note="DHCPv4 option codes"),
        Alias(
            "pxe-arch",
            "dhcpv6-parameters",
            "processor-architecture",
            note="client system architecture types (DHCP options 93 and 61 carry them)",
        ),
        Alias("dhcpv6-option", "dhcpv6-parameters", "dhcpv6-parameters-2", note="DHCPv6 option codes"),
        Alias(
            "ethertype",
            "ieee-802-numbers",
            "ieee-802-numbers-1",
            columns=("type_decimal", "type_hex"),
            hex_columns=("type_hex",),
            note="Ethertypes, by decimal or hex",
        ),
        Alias(
            "port",
            "service-names-port-numbers",
            "service-names-port-numbers",
            columns=("number",),
            note="service names and port numbers, every transport",
        ),
        Alias(
            "dns-rr-type", "dns-parameters", "dns-parameters-4", note="resource record types, by number or mnemonic"
        ),
        Alias("http-status", "http-status-codes", "http-status-codes-1", note="HTTP status codes"),
        Alias("http-method", "http-methods", "methods", note="HTTP methods, by name"),
        Alias(
            "protocol-number",
            "protocol-numbers",
            "protocol-numbers-1",
            note="IP protocol numbers, by number or name",
        ),
        Alias("tftp-opcode", "tftp-parameters", "tftp-opcodes", note="TFTP opcodes (curated from RFCs)"),
        Alias("tftp-mode", "tftp-parameters", "tftp-modes", note="TFTP transfer modes (curated from RFCs)"),
        Alias("tftp-error", "tftp-parameters", "tftp-error-codes", note="TFTP error codes (curated from RFCs)"),
        Alias("tftp-option", "tftp-parameters", "tftp-options", note="TFTP option names (curated from RFCs)"),
    )
}


def names() -> str:
    return ", ".join(ALIASES)

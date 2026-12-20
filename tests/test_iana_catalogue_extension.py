"""The mail, SSH, IPv6, MRT and IDNA registries added to the iana catalogue: addresses only, no registry text."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from iana_fixture import FakeIana, widgets

from primarysource.iana import catalogue
from primarysource.iana.importer import import_registries

ADDED = {
    "ssh-parameters": "sshkit",
    "sasl-mechanisms": "mxkit",
    "imap-capabilities": "imapkit",
    "imap-response-codes": "imapkit",
    "imap-list-extended": "imapkit",
    "imap-mailbox-name-attributes": "imapkit",
    "pop3-extension-mechanism": "pop3kit",
    "smtp": "smtpkit",
    "ipv6-parameters": "h3tunnel",
    "mrt": "bgpspy",
    "idna-tables-12.0.0": "idnawire",
    "precis-tables-6.3.0": "turnkit",
}


def test_every_added_registry_has_a_well_formed_unique_iana_address_in_the_assignments_family() -> None:
    names = [e.name for e in catalogue.ENTRIES]
    assert len(names) == len(set(names)) == 41 + len(ADDED)
    urls = [e.url for e in catalogue.ENTRIES]
    assert len(urls) == len(set(urls))
    for name, user in ADDED.items():
        found = catalogue.entry(name)
        assert found is not None, name
        assert found.url == f"https://www.iana.org/assignments/{name}/{name}.xml" == catalogue.url_for(name)
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", found.read) and found.title
        assert user in found.likely_users


def test_a_registry_that_iana_renamed_is_catalogued_under_its_current_name() -> None:
    """`mail-parameters` answers 301 to `smtp`, and the importer follows no redirect."""
    assert catalogue.entry("mail-parameters") is None and catalogue.entry("smtp") is not None


@pytest.mark.parametrize("name", sorted(ADDED))
def test_an_added_registry_imports_through_a_fake_transport(name: str, tmp_path: Path) -> None:
    fake = FakeIana({name: widgets(name)})
    report = import_registries([name], base=tmp_path, transport=fake)
    assert report.outcomes[0].status == "fetched"
    assert [url for url, _ in fake.requests] == [catalogue.entry(name).url]  # type: ignore[union-attr]


def test_import_accepts_a_registry_outside_the_catalogue(tmp_path: Path) -> None:
    name = "not-catalogued"
    assert catalogue.entry(name) is None
    report = import_registries([name], base=tmp_path, transport=FakeIana({name: widgets(name)}))
    assert report.outcomes[0].name == name

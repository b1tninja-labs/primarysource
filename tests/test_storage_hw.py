"""The t13, nvme and ahci collections: naming, registration and source addresses. Invented text only."""

from __future__ import annotations

import pytest

from primarysource import registry
from primarysource.ahci import SPEC as AHCI
from primarysource.fetch import check_url
from primarysource.localpdf import LocalPdfSpec
from primarysource.nvme import SPEC as NVME
from primarysource.t13 import SPEC as T13

SPECS = [T13, NVME, AHCI]


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.name)
def test_the_collection_is_registered(spec: LocalPdfSpec) -> None:
    assert spec.name in registry.BUILTIN


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.name)
def test_every_source_is_a_name_its_own_collection_imports_and_an_address_the_fetcher_accepts(
    spec: LocalPdfSpec,
) -> None:
    keys = [s.key for s in spec.sources]
    assert keys and len(set(keys)) == len(keys)
    for source in spec.sources:
        assert spec.name_file(source.file_name, "0" * 64) is not None, source.file_name
        assert source.url is not None
        check_url(source.url, source.hosts)  # https, port 443, on the named host
        assert source.terms_note


def test_t13_names_drafts_and_approved_standards_apart() -> None:
    draft = T13.name_file("acs-4-di529r8.pdf", "0" * 64)
    approved = T13.name_file("INCITS 482-2012.pdf", "0" * 64)
    assert draft is not None and "draft" in draft.label and draft.doc == "acs-4-di529r8"
    assert approved is not None and approved.doc == "acs-2" and "draft" not in approved.label
    assert T13.name_file("INCITS 999-2012.pdf", "0" * 64) is None
    assert T13.name_file("random.pdf", "0" * 64) is None


def test_nvme_and_ahci_name_a_revision_and_refuse_other_files() -> None:
    nvme = NVME.name_file("nvme-base-1.4c.pdf", "0" * 64)
    ahci = AHCI.name_file("ahci-1.3.1.pdf", "0" * 64)
    assert nvme is not None and nvme.doc == "nvme-base-1.4c"
    assert ahci is not None and ahci.doc == "ahci-1.3.1"
    assert NVME.name_file("nvme-2.0.pdf", "0" * 64) is None
    assert AHCI.name_file("sata.pdf", "0" * 64) is None

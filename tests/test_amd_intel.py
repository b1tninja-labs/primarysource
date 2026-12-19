"""amd and intel: the shipped source lists are well formed, from the publishers' hosts only, and registered.

Checked for shape only, never fetched; the archive reader is tested on an invented archive.
"""

from __future__ import annotations

import io
import zipfile
from urllib.parse import urlsplit

import pytest

from primarysource import registry
from primarysource.amd import paths as amd_paths
from primarysource.errors import LibError
from primarysource.intel import paths as intel_paths
from primarysource.refdocs import load_sources, pdf_from_zip


def test_the_amd_source_list_names_the_apm_the_ppr_and_the_zen5_guide_from_the_docs_portal_only() -> None:
    listed = load_sources(amd_paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert {"apm-1-5", "apm-2", "apm-3", "ppr-1ah-00h-v1", "zen5-optimization", "iommu", "sev-snp-abi"} <= set(by_id)
    for source in listed.sources:
        assert urlsplit(source.urls[0]).hostname == "docs.amd.com", source.doc_id
        assert source.publisher == "Advanced Micro Devices, Inc." and source.licence, source.doc_id
        assert source.restricted, source.doc_id  # AMD's notice grants nothing: the owner accepts it first
    # the PPR volumes and the optimisation guide the portal packs as ZIP archives
    assert {s.doc_id for s in listed.sources if s.in_zip} == {f"ppr-1ah-00h-v{n}" for n in range(1, 8)} | {
        "zen5-optimization"
    }


def test_the_intel_source_list_is_gated_and_names_the_sdm_and_the_topology_paper() -> None:
    listed = load_sources(intel_paths.sources_file())
    assert {"sdm", "topology-enumeration", "cpuid-passthrough"} == {s.doc_id for s in listed.sources}
    for source in listed.sources:
        assert source.restricted, source.doc_id  # Intel's terms bar bots: the owner accepts them first
        assert urlsplit(source.urls[0]).hostname == "cdrdv2.intel.com"
    assert set(listed.hosts) == {"cdrdv2.intel.com", "cdrdv2-public.intel.com"}  # the redirect target


@pytest.mark.parametrize("name", ["amd", "intel"])
def test_the_collections_are_registered_with_their_prefixes(name: str) -> None:
    collection = registry.load(name)
    assert (collection.prefix, collection.server, collection.cli) == (
        f"{name}_",
        f"primarysource.{name}.server:mcp",
        f"primarysource.{name}.cli:main",
    )


def _archive(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, body in members.items():
            z.writestr(name, body)
    return buffer.getvalue()


def test_a_zip_gives_up_its_pdf_in_memory_and_the_largest_when_there_are_several() -> None:
    assert pdf_from_zip(_archive({"a.pdf": b"%PDF-1.7 x", "notes.txt": b"n"}), "u")[0] == b"%PDF-1.7 x"
    both = _archive({"vol1.pdf": b"%PDF-1", "vol2.PDF": b"%PDF-1 longer"})
    assert pdf_from_zip(both, "u")[0] == b"%PDF-1 longer"
    body, note = pdf_from_zip(both, "u", "VOL1")
    assert body == b"%PDF-1" and "vol2.PDF" in note  # the note names every PDF the archive holds


def test_a_zip_without_a_pdf_or_a_file_that_is_no_zip_is_refused_with_a_hint() -> None:
    with pytest.raises(LibError):
        pdf_from_zip(_archive({"notes.txt": b"n"}), "u")
    with pytest.raises(LibError):
        pdf_from_zip(b"%PDF-1.7 not an archive", "u")
    with pytest.raises(LibError):
        pdf_from_zip(_archive({"a.pdf": b"%PDF-1"}), "u", "b")  # nothing matches the member asked for

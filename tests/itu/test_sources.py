"""The registry must be self-consistent, because everything downstream cites from it."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.itu import cli, corpus, index, mcp, sources


def test_exactly_one_in_force_edition_per_recommendation() -> None:
    seen: dict[str, int] = {}
    for edition in sources.IN_FORCE:
        seen[edition.key.split("#")[0]] = seen.get(edition.key.split("#")[0], 0) + 1
    assert all(count == 1 for count in seen.values()), seen


def test_keys_are_unique_across_all_editions() -> None:
    keys = [edition.key for edition in (*sources.IN_FORCE, *sources.SUPERSEDED)]
    assert len(keys) == len(set(keys))


def test_registered_urls_are_https_and_carry_the_artifact_id() -> None:
    for edition in (*sources.IN_FORCE, *sources.SUPERSEDED):
        assert edition.pdf_url.startswith("https://www.itu.int/")
        assert edition.artifact in edition.pdf_url


def test_pinned_digests_are_shaped_like_digests_or_marked_absent() -> None:
    for edition in (*sources.IN_FORCE, *sources.SUPERSEDED):
        if edition.sha256:
            assert len(edition.sha256) == 64, edition.key
            assert all(char in "0123456789abcdef" for char in edition.sha256)
        else:
            assert "not captured" in edition.note or "Digest" in edition.note, (
                f"{edition.key}: an unpinned edition has to say so"
            )


def test_in_force_editions_are_pinned_and_sized() -> None:
    """A claim of "in force" without a measured digest is just a guess with a URL."""
    for edition in sources.IN_FORCE:
        assert edition.sha256, edition.key
        assert edition.octets > 100_000, edition.key


def test_resolve_refuses_to_guess() -> None:
    assert sources.resolve("X.690").edition == "02/2021"
    assert sources.resolve("X.690#2008-11").status == "superseded"
    with pytest.raises(KeyError):
        sources.resolve("X.999")
    with pytest.raises(KeyError):
        sources.current("X.506")


def test_errata_are_registered_and_the_unfetchable_ones_say_so() -> None:
    errata = [item for item in sources.AMENDMENTS if "Erratum" in item.label]
    assert errata, "ITU publishes errata; an empty registry would misreport that"
    for item in sources.AMENDMENTS:
        if item.artifact is None:
            assert item.note, f"{item.key}: no download id and no note saying why"


def test_every_amendment_with_a_download_id_is_pinned() -> None:
    """The erratum id was read off ITU's own page after two guessed ids returned HTTP 500; keep it pinned."""
    fetchable = [item for item in sources.AMENDMENTS if item.artifact]
    assert any(item.key == "X.690#2021-02!erratum-1" for item in fetchable)
    for item in fetchable:
        assert item.pdf_url is not None and item.pdf_url.startswith("https://www.itu.int/")
        assert len(item.sha256) == 64 and item.octets > 0, item.key
        assert "!!ERSN1" not in (item.artifact or "") and "!!DOC" not in (item.artifact or "")


def test_resolve_document_finds_an_erratum_and_still_refuses_to_guess() -> None:
    assert sources.resolve_document("X.690#2021-02!erratum-1").key == "X.690#2021-02!erratum-1"
    assert sources.resolve_document("X.690").key == "X.690#2021-02"
    with pytest.raises(KeyError):
        sources.resolve_document("X.690!nonsense")


def test_x500_family_is_registered_and_the_restricted_one_is_not() -> None:
    """X.509 is what certledger cites. X.506 is TIES-only on ITU's page, so it is recorded with its reason."""
    assert sources.current("X.509").edition == "10/2019"
    assert sources.resolve("X.509#2019-10").artifact == "T-REC-X.509-201910-I!!PDF-E"
    registered = {edition.rec for edition in sources.IN_FORCE}
    assert {
        "X.500",
        "X.501",
        "X.508",
        "X.509",
        "X.510",
        "X.511",
        "X.518",
        "X.519",
        "X.520",
        "X.521",
        "X.525",
    } <= registered
    assert set(sources.NOT_REGISTERED).isdisjoint(registered)
    assert all(reason for reason in sources.NOT_REGISTERED.values())


def test_every_amendment_belongs_to_a_registered_recommendation() -> None:
    registered = {edition.rec for edition in (*sources.IN_FORCE, *sources.SUPERSEDED)}
    keys = [item.key for item in sources.AMENDMENTS]
    assert len(keys) == len(set(keys))
    for item in sources.AMENDMENTS:
        assert item.rec in registered, item.key
        assert item.key.startswith(item.rec + "#"), item.key


def test_prepublished_amendments_are_not_pinned() -> None:
    """A prepublished text can change before final publication; a digest of it would be a digest of a draft."""
    for item in sources.AMENDMENTS:
        if "prepublished" in item.status:
            assert item.artifact is None and not item.sha256, item.key


def test_rdp_connection_stack_is_registered_and_pinned() -> None:
    """T.125 (MCS) and X.224 (transport) are what RDP's connection sequence is written against."""
    mcs = sources.resolve("T.125")
    assert (mcs.key, mcs.edition, mcs.artifact) == ("T.125#1998-02", "02/1998", "T-REC-T.125-199802-I!!PDF-E")
    transport = sources.resolve("X.224#1995-11")
    assert transport.artifact == "T-REC-X.224-199511-I!!PDF-E"
    assert sources.current("X.224") is transport
    for edition in (mcs, transport):
        assert edition.status == "in force" and len(edition.sha256) == 64 and edition.octets > 100_000
    amendment = sources.resolve_document("X.224#1995-11!amd1")
    assert isinstance(amendment, sources.Amendment)
    assert amendment.artifact == "T-REC-X.224-199708-I!Amd1!PDF-E" and len(amendment.sha256) == 64


ASN1_FAMILY = tuple(f"X.{number}#2021-02" for number in (680, 681, 682, 683, 690, 691, 692, 693, 694, 695, 696, 697))


def test_the_asn1_family_is_registered_in_force_and_pinned() -> None:
    """ia.catalog_asn1: X.680-X.697, the twelve recommendations of that range that exist in the registry."""
    family = [edition for edition in sources.IN_FORCE if "X.680" <= edition.rec <= "X.697"]
    assert sorted(edition.key for edition in family) == list(ASN1_FAMILY)
    for edition in family:
        assert edition.status == "in force" and sources.current(edition.rec) is edition
        assert len(edition.sha256) == 64 and edition.octets > 100_000, edition.key
        number = edition.rec.removeprefix("X.")
        assert edition.artifact == f"T-REC-X.{number}-202102-I!!PDF-E"


def test_a_plain_sync_fetches_and_indexes_the_whole_asn1_family(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    fetched: list[str] = []
    built: list[str] = []
    monkeypatch.setattr(corpus, "fetch", lambda edition: fetched.append(edition.key))

    def build(edition: sources.Edition) -> int:
        built.append(edition.key)
        return 1

    monkeypatch.setattr(index, "build", build)
    monkeypatch.setattr(index, "unstructured", lambda _edition: "")
    assert cli.main(["sync"]) == 0
    assert set(ASN1_FAMILY) <= set(fetched) and fetched == built
    assert "X.697#2021-02" in capsys.readouterr().out


def test_browse_lists_every_series_a_to_z_and_marks_the_registered_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """ia.series_index: every letter of the registry's series table, once, with H, T and X marked."""
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    letters = list(sources.SERIES)
    assert letters == sorted(letters) and letters[0] == "A" and letters[-1] == "Z"
    listed = [line for line in mcp.itu_browse().splitlines() if line[1:3] == "  "]
    assert [line[0] for line in listed] == letters
    assert [line[0] for line in listed if line.endswith("[registered]")] == ["H", "T", "X"]
    for line in listed:
        assert sources.SERIES[line[0]] in line
    assert cli.main(["browse"]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert [line[0] for line in printed if line[1:6] == "  *  "] == ["H", "T", "X"]
    assert [line[0] for line in printed if line[1:3] == "  "] == letters

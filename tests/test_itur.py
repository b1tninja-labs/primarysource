"""The `itur` collection: its shipped source list, and a fetch of an invented PDF through the shared loader."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from pdffixture import make_pdf

from primarysource import refdocs, registry
from primarysource.itur import paths
from primarysource.itur.spec import SPEC
from primarysource.pdfcorpus import tools
from primarysource.pdfcorpus.corpus import load_corpus


def test_the_shipped_list_is_itu_int_only_and_names_the_version_of_each_document() -> None:
    listed = refdocs.load_sources(paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert {"sm.1138", "sm.853", "sm.328", "sm.329", "sm.1541", "v.431", "m.1677", "m.1544", "m.2410"} == set(by_id)
    assert listed.hosts == ("www.itu.int",)
    for source in listed.sources:
        assert source.format == "pdf" and source.licence.startswith("(c) ITU")
        revision = source.number.rsplit("-", 1)[1]
        assert f"-{revision}" in source.version
        if source.doc_id != "m.2410":  # a Recommendation's address carries the revision and the month
            assert f"-{revision}-{source.date.replace('-', '')}-I" in source.url
    assert "itur" in registry.available()


def test_a_fetched_document_is_pinned_searched_and_cited(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = make_pdf(
        [
            ["1 Quokka bandwidth", "The quokka emission occupies a narrow channel."],
            ["2 Numbat designators", "A numbat is written with three symbols."],
        ],
        [("1 Quokka bandwidth", 0, 0), ("2 Numbat designators", 1, 0)],
    )
    listed = refdocs.load_sources(paths.sources_file())
    chosen = refdocs.select(listed.sources, ["sm.1138"])
    fetcher = refdocs.new_fetcher(listed.hosts, "itur", lambda url, limit: pdf, 0)
    monkeypatch.setenv("PRIMARYSOURCE_ITUR_CORPUS", str(tmp_path / "corpus"))
    spec = dataclasses.replace(SPEC, default_dir=lambda: tmp_path / "corpus")
    report = refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path)
    assert [o.status for o in report.outcomes] == ["imported"], report.outcomes
    corpus = load_corpus(spec)
    assert "sm.1138" in tools.search(corpus, "numbat")
    cited = tools.cite(corpus, "sm.1138", "p2")  # a table: its numbered rows are not headings
    assert "SM.1138-3" in cited
    assert [s.id for s in corpus.documents[0].sections] == ["p1", "p2"]

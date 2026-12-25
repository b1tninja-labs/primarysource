"""The `distdocs` collection: both builds over invented manual pages and the pins' shape."""

from __future__ import annotations

from primarysource.distdocs import catalogue as distdocs
from primarysource.pkgdocs.runtime import TreeSpec


def _tree(name: str) -> TreeSpec:
    return next(t for t in distdocs.SPEC.trees if t.name == name)


def test_distdocs_ids_pages_by_name_and_section_and_titles_them_from_the_name_line() -> None:
    apk = _tree("apk")
    scd = b"APK-THING(5)\n\n# NAME\n\napk-thing - A thing\n\n# DESCRIPTION\n\nWords.\n"
    built = apk.build({"apk-thing.5.scd": scd, "Makefile": b"x"}, distdocs.APK_PIN)
    assert [d.id for d in built.docs] == ["apk-thing.5"] and built.docs[0].title == "apk-thing(5) - A thing"
    assert built.aliases == {"apk-thing": "apk-thing.5"} and dict(built.skipped) == {"not a manual page source": 1}
    assert built.docs[0].meta["licence"].startswith("GPL-2.0-only")
    pacman = _tree("pacman")
    assert pacman.include("pacman.conf.5.asciidoc") and not pacman.include("index.asciidoc")
    adoc = b"pacman.conf(5)\n==============\n\nNAME\n----\npacman.conf - config\n\nOPTIONS\n-------\nWords.\n"
    built = pacman.build({"pacman.conf.5.asciidoc": adoc}, distdocs.PACMAN_PIN)
    assert built.docs[0].id == "pacman.conf.5" and built.aliases == {"pacman.conf": "pacman.conf.5"}
    assert built.docs[0].meta["licence"].startswith("GPL-2.0-or-later")


def test_distdocs_records_a_gpl_layer_licence_naming_both_projects_evidence() -> None:
    licence = distdocs.SPEC.licence
    assert licence.redistribute == "layer" and "GPL-2.0-only" in licence.spdx and "GPL-2.0-or-later" in licence.spdx
    assert distdocs.APK_COMMIT[:12] in licence.evidence and distdocs.PACMAN_COMMIT[:12] in licence.evidence


def test_the_pacman_source_is_an_https_archive_of_the_pinned_commit_on_the_forge_that_owns_it() -> None:
    for pin in (distdocs.APK_PIN, distdocs.PACMAN_PIN):
        assert all(s.url.startswith("https://") and pin.commit in s.url for s in pin.sources)
    assert distdocs.PACMAN_PIN.sources[0].url.startswith("https://gitlab.archlinux.org/pacman/pacman/")

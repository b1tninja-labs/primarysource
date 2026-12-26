"""The `systemddocs` collection: the page list and the build over an invented DocBook refentry."""

from __future__ import annotations

from primarysource.systemddocs import catalogue as systemddocs

REFENTRY = """<?xml version='1.0'?>
<!--  SPDX-License-Identifier: LGPL-2.1-or-later  -->
<!DOCTYPE refentry PUBLIC "-//OASIS//DTD DocBook XML V4.5//EN" "http://example.invalid/docbookx.dtd">
<refentry id="ukify">
  <refentryinfo><title>ukify</title></refentryinfo>
  <refmeta><refentrytitle>ukify</refentrytitle><manvolnum>7</manvolnum></refmeta>
  <refnamediv><refname>ukify</refname><refpurpose>An invented tool</refpurpose></refnamediv>
  <refsect1 id="desc"><title>Description</title><para>Invented words about the tool.</para></refsect1>
</refentry>
"""


def test_systemddocs_ids_a_page_by_name_and_its_manual_section_and_keeps_only_listed_pages() -> None:
    tree = systemddocs.SPEC.trees[0]
    assert tree.include("systemd-stub.xml") and tree.include("ukify.xml") and not tree.include("systemctl.xml")
    built = tree.build({"ukify.xml": REFENTRY.encode(), "bad.xml": b"<book/>"}, systemddocs.PIN)
    assert [d.id for d in built.docs] == ["ukify.7"] and built.aliases == {"ukify": "ukify.7"}
    assert built.docs[0].title == "ukify(7) - An invented tool"
    assert built.docs[0].meta["licence"] == "LGPL-2.1-or-later" and dict(built.skipped) == {
        "not a readable refentry": 1
    }
    assert built.docs[0].meta["path"] == "man/ukify.xml"


def test_systemddocs_lists_the_boot_and_the_service_pages_and_records_an_lgpl_layer_licence() -> None:
    assert len(systemddocs.PAGES) == 25 and len(set(systemddocs.PAGES)) == 25
    # what a service's confinement is read from
    assert {"systemd.exec", "systemd.service", "systemd.unit", "systemd.resource-control"} <= set(systemddocs.PAGES)
    licence = systemddocs.SPEC.licence
    assert licence.spdx == "LGPL-2.1-or-later" and licence.redistribute == "layer"
    assert "LICENSE.LGPL2.1" in licence.evidence

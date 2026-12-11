"""cimschema: invented class files in a fake directory listing; no DMTF text is in the tree."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from primarysource import cli, registry
from primarysource.cimschema import COLLECTION, importer, library, store, xmlclass
from primarysource.errors import LibError
from primarysource.fetch import Fetcher

VERSION = "9.9.9"


def _quals(**values: str) -> str:
    return "".join(f'<QUALIFIER NAME="{n}" TYPE="string"><VALUE>{v}</VALUE></QUALIFIER>' for n, v in values.items())


def _class(name: str, superclass: str, body: str, description: str) -> bytes:
    parent = f' SUPERCLASS="{superclass}"' if superclass else ""
    return (
        '<?xml version="1.0" ?><CIM CIMVERSION="2.7" DTDVERSION="2.4"><DECLARATION><DECLGROUP><VALUE.OBJECT>'
        f'<CLASS NAME="{name}"{parent}>{_quals(Description=description)}{body}</CLASS>'
        "</VALUE.OBJECT></DECLGROUP></DECLARATION></CIM>"
    ).encode()


def _array(name: str, values: tuple[str, ...]) -> str:
    inner = "".join(f"<VALUE>{v}</VALUE>" for v in values)
    return f'<QUALIFIER NAME="{name}" TYPE="string"><VALUE.ARRAY>{inner}</VALUE.ARRAY></QUALIFIER>'


def _colour(propagated: str) -> str:
    return (
        f'<PROPERTY NAME="Colour" TYPE="uint16" PROPAGATED="{propagated}">'
        f"{_quals(Description='The shade of the widget.')}"
        f"{_array('Values', ('teal', 'plum'))}{_array('ValueMap', ('1', '2'))}</PROPERTY>"
    )


METHOD = (
    '<METHOD NAME="Spin" TYPE="uint32" PROPAGATED="false">'
    '<PARAMETER.REFERENCE NAME="Job" REFERENCECLASS="INV_Job"/>'
    '<PARAMETER.ARRAY NAME="Speeds" TYPE="uint8"/></METHOD>'
)
FILES = {
    "INV_Thing": _class("INV_Thing", "", _colour("false"), "A thing that exists."),
    "INV_Widget": _class("INV_Widget", "INV_Thing", _colour("true") + METHOD, "A widget that spins."),
}


class Site:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.asked.append(url)
        if url == f"{importer.BASE}{VERSION}/":
            return "".join(f'<a href="{n}.xml">{n}.xml</a>' for n in [*FILES, "class_index"]).encode()
        return FILES[url.rsplit("/", 1)[1].removesuffix(".xml")]


def _fetcher(site: Site) -> Fetcher:
    return Fetcher(importer.HOSTS, site, min_interval=0, collection="cimschema")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    outcomes = importer.fetch(tmp_path / "home", VERSION, _fetcher(Site()))
    assert [(o.name, o.status) for o in outcomes] == [("INV_Thing", "imported"), ("INV_Widget", "imported")]
    return tmp_path / "home"


def test_a_class_reads_with_its_ancestors_and_own_and_inherited_members(home: Path) -> None:
    text = library.read("cimschema:inv_widget", home=home)
    assert text.startswith("class INV_Widget : INV_Thing\n\nancestors: INV_Thing\n\nA widget that spins.")
    assert "methods:\n  Spin: uint32" in text and "inherited properties:\n  Colour: uint16" in text
    assert "cite: DMTF CIM Schema 9.9.9, class INV_Widget (copyright DMTF)" in text and "sha256:" in text


def test_an_inherited_member_names_the_class_that_declares_it(home: Path) -> None:
    text = library.read("cimschema:INV_Widget§colour", home=home)
    assert text.startswith("property INV_Widget.Colour: uint16  (inherited from INV_Thing)")
    assert "  1 = teal\n  2 = plum" in text
    method = library.read("cimschema:INV_Widget§Spin", home=home)
    assert "parameter Job: INV_Job ref" in method and "parameter Speeds: uint8[]" in method


def test_search_docs_and_cite(home: Path) -> None:
    assert "cimschema:INV_Widget  " in library.search("spins", home=home)  # beside its method Spin
    assert "cimschema:INV_Thing§Colour" in library.search("shade", home=home)
    assert "cimschema:INV_Widget  : INV_Thing" in library.docs("widg", home=home)
    assert "¶1" in library.cite("cimschema:INV_Thing§Colour¶1", home=home)


def test_errors_name_what_to_do(home: Path, tmp_path: Path) -> None:
    with pytest.raises(LibError, match="has no class"):
        library.read("cimschema:Msvm_ComputerSystem", home=home)
    with pytest.raises(LibError, match="no property or method"):
        library.read("cimschema:INV_Thing§Nope", home=home)
    with pytest.raises(LibError) as err:
        library.read("cimschema:INV_Thing", home=tmp_path / "empty")
    assert "primarysource cimschema fetch" in err.value.as_text()


def test_a_second_fetch_asks_only_for_the_listing(home: Path) -> None:
    site = Site()
    assert {o.status for o in importer.fetch(home, VERSION, _fetcher(site))} == {"unchanged"}
    assert len(site.asked) == 1


def test_changed_bytes_are_refused_until_repinned(home: Path) -> None:
    record = store.read_record(home)
    record["versions"][VERSION]["INV_Widget"]["sha256"] = "0" * 64
    store.write_record(home, record)
    with pytest.raises(LibError, match="does not match its recorded sha256"):
        importer.fetch(home, VERSION, _fetcher(Site()), ["INV_Widget"], force=True)
    (done,) = importer.fetch(home, VERSION, _fetcher(Site()), ["INV_Widget"], force=True, repin=True)
    assert done.status == "imported"


def test_a_version_that_is_not_a_version_and_a_file_that_is_not_a_class_are_refused(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="not a schema version"):
        importer.fetch(tmp_path, "../x", _fetcher(Site()))
    with pytest.raises(LibError, match="no CIM-XML CLASS"):
        xmlclass.parse(b"<CIM/>")


def test_the_collection_is_registered_and_serves_five_tools(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert "cimschema" in registry.available() and registry.load("cimschema") is COLLECTION
    monkeypatch.setenv("PRIMARYSOURCE_CIMSCHEMA_HOME", str(home))
    assert cli.main(["cimschema", "read", "INV_Thing"]) == 0
    assert capsys.readouterr().out.startswith("class INV_Thing")
    pytest.importorskip("mcp")
    from primarysource.cimschema.server import server

    assert [t.name for t in asyncio.run(server.list_tools())] == [
        "cimschema_read",
        "cimschema_search",
        "cimschema_outline",
        "cimschema_cite",
        "cimschema_docs",
    ]

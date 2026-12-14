"""`val.rerun_harness`: the offline guard, the baseline, and the repository's comparison scripts over invented
corpora."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pdffixture
import pytest

from primarysource import validate
from primarysource.errors import LibError
from primarysource.pdfcorpus.index import write_index
from primarysource.pdfcorpus.models import Document

NET = "import socket\nsocket.create_connection(('192.0.2.1', 80), timeout=1)\nprint('1/1')\n"
LOOKUP = "import socket\nsocket.getaddrinfo('example.test', 443)\nprint('1/1')\n"
LOOPBACK = (
    "import socket\nserver = socket.create_server(('127.0.0.1', 0))\n"
    "socket.create_connection(server.getsockname()).close()\nprint('1/1')\n"
)


def script(tmp_path: Path, name: str, source: str) -> validate.Script:
    root = tmp_path / "scripts"
    root.mkdir(exist_ok=True)
    (root / name).write_text(source, encoding="utf-8")
    return next(s for s in validate.discover(name.partition("_")[0], root) if s.name == name)


@pytest.mark.parametrize("source", [NET, LOOKUP], ids=["connect", "lookup"])
def test_a_script_that_reaches_for_another_host_fails(tmp_path: Path, source: str) -> None:
    outcome = validate.run_script(script(tmp_path, "demo_net.py", source))
    assert outcome.status == validate.FAILED and "runs offline" in outcome.output


def test_a_script_may_use_loopback(tmp_path: Path) -> None:
    assert validate.run_script(script(tmp_path, "demo_local.py", LOOPBACK)).status == validate.OK


def test_a_saved_baseline_is_compared_and_a_lower_ratio_exits_1(tmp_path: Path) -> None:
    root = tmp_path / "scripts"
    baseline = tmp_path / "home" / "demo.json"
    script(tmp_path, "demo_a.py", "print('found 9/10')\n")
    lines: list[str] = []

    def run(save: bool = False) -> int:
        lines.clear()
        return validate.validate("demo", directory=root, emit=lines.append, baseline=baseline, save_baseline=save)

    assert run() == 0 and not baseline.exists()
    assert run(save=True) == 0
    assert json.loads(baseline.read_text(encoding="utf-8")) == {"demo_a.py": [[9, 10]]}
    assert run() == 0 and "(unchanged)" in lines[0]
    script(tmp_path, "demo_a.py", "print('found 18/20')\n")  # a corpus that grew, the same share found
    assert run() == 0 and "(was 9/10)" in lines[0]
    script(tmp_path, "demo_a.py", "print('found 8/10')\n")
    assert run() == 1 and "(was 9/10, WORSE)" in lines[0] and lines[-1].endswith("1 worse than the baseline")
    script(tmp_path, "demo_a.py", "print('nothing to count')\n")
    assert run() == 1
    baseline.write_text("[1]", encoding="utf-8")
    with pytest.raises(LibError, match="not a baseline"):
        run()


def corpus(root: Path, text: str, sections_doc: str = "d-1") -> Path:
    root.mkdir(parents=True)
    (root / f"{sections_doc}.txt").write_text(text, encoding="utf-8")
    document = Document(
        sections_doc, "X 1", "T", "2024-07", "final", "https://example.test/a.pdf", "0", f"{sections_doc}.txt", ()
    )
    write_index(root / "index.json", [document])
    return root


def real(name: str) -> validate.Script:
    return next(s for s in validate.discover(name.partition("_")[0]) if s.name == name)


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No script in this file may read the owner's library."""
    for name in ("NISTLIB_CORPUS", "NISTLIB_DATA", "USBLIB_CORPUS", "USBLIB_DATA", "RFCLIB_HOME", "ITULIB_HOME"):
        monkeypatch.delenv(name, raising=False)
    for name in ("NIST", "USB", "RFC", "ITU"):
        monkeypatch.delenv(f"PRIMARYSOURCE_{name}_HOME", raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))


@pytest.mark.parametrize("name", ["nist_compare_outline.py", "usb_compare_outline.py"])
def test_the_outline_comparisons_count_bookmarked_ids_of_the_fetched_pdfs(name: str, tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    collection = name.partition("_")[0]
    assert validate.run_script(real(name)).status == validate.NO_CORPUS
    root = corpus(tmp_path / "home" / collection / "corpus", "1 Scope\nbody\n2 Terms\nbody\n2.1 Gasket\nbody\n")
    data, _ids = pdffixture.standard()
    (root / "d-1.pdf").write_bytes(data)
    outcome = validate.run_script(real(name))
    assert outcome.status == validate.OK, outcome.output
    assert "d-1: 3/6" in outcome.output
    assert outcome.agreement == ((3, 6), (0, 1))


def test_the_oscal_comparison_counts_the_catalogue_controls_the_splitter_finds(tmp_path: Path) -> None:
    name = "nist_compare_oscal.py"
    assert validate.run_script(real(name)).status == validate.NO_CORPUS
    text = "AC-1 POLICY AND PROCEDURES\nControl: body\nAC-2 ACCOUNT MANAGEMENT\nControl: body\n"
    root = corpus(tmp_path / "home" / "nist" / "corpus", text)
    controls = "".join(
        f'<control id="{i}" class="c"><title>{t}</title><prop name="label" value="{i.upper()}"/></control>'
        for i, t in (("ac-1", "Policy and Procedures"), ("ac-2", "Account Management"), ("ac-3", "Gizmo Rules"))
    )
    (root / "d-1-oscal.xml").write_text(
        '<catalog xmlns="http://csrc.nist.gov/ns/oscal/1.0" uuid="00000000-0000-4000-8000-000000000000">'
        "<metadata><title>Invented</title><version>1</version></metadata>"
        f'<group id="ac" class="family"><title>Invented family</title>{controls}</group></catalog>',
        encoding="utf-8",
    )
    outcome = validate.run_script(real(name))
    assert outcome.status == validate.OK, outcome.output
    assert outcome.agreement == ((2, 3), (2, 2))


def test_the_rfcxml_comparison_counts_the_sections_the_text_splitter_finds(tmp_path: Path) -> None:
    name = "rfc_compare_rfcxml.py"
    assert validate.run_script(real(name)).status == validate.NO_CORPUS
    mirror = tmp_path / "home" / "rfc" / "mirror" / "rfc"
    mirror.mkdir(parents=True)
    (mirror / "rfc99999.xml").write_text(
        '<rfc version="3"><front><title>Invented</title></front><middle>'
        '<section pn="section-1"><name>Scope</name><t>Gaskets.</t></section>'
        '<section pn="section-2"><name>Sprockets</name><t>Teeth.</t></section>'
        "</middle></rfc>",
        encoding="utf-8",
    )
    (mirror / "rfc99999.txt").write_text("1.  Scope\n\n   Gaskets.\n\n   Teeth.\n", encoding="utf-8")
    outcome = validate.run_script(real(name))
    assert outcome.status == validate.OK, outcome.output
    assert outcome.agreement == ((1, 2), (0, 1))


def test_the_itu_comparison_says_no_corpus_without_one() -> None:
    assert validate.run_script(real("itu_measure_segmentation.py")).status == validate.NO_CORPUS


def test_the_itu_comparison_totals_listed_headings_found(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    script = runpy.run_path(str(validate.scripts_dir() / "itu_measure_segmentation.py"), run_name="loaded")
    main = script["main"]
    monkeypatch.setattr(main.__globals__["corpus"], "has", lambda _edition: True)
    monkeypatch.setitem(main.__globals__, "measure", lambda edition: (f"{edition.key} measured", 3, 4))
    assert main(["X.690", "X.680"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[-1] == "listed headings found 6/8"
    assert validate.agreement(out) == ((6, 8),)

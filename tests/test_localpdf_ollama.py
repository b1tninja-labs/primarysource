"""The Ollama commands of a local-PDF collection (`can` stands for any): OCR flags, `vectors`, `search --hybrid`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pypdf")
pytest.importorskip("numpy")

from ollamafixture import serve  # noqa: E402
from pdffixture import standard  # noqa: E402

from primarysource import cli  # noqa: E402
from primarysource.localpdf import store  # noqa: E402

PDF, _IDS = standard()
VAR = "PRIMARYSOURCE_CAN_ACCEPT_TERMS"


@pytest.fixture(autouse=True)
def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("primarysource.readers.pdf.shutil.which", lambda _name: None)
    monkeypatch.setenv(VAR, "1")
    home = tmp_path / "can"
    home.mkdir()
    (home / "can20.pdf").write_bytes(PDF)
    monkeypatch.setenv("PRIMARYSOURCE_CAN_HOME", str(home))


def test_an_import_passes_the_ocr_engine_and_model_and_an_engine_implies_ocr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    def fake(spec: object, home: object, folder: object, **kwargs: Any) -> tuple[list[Any], list[Any]]:
        seen.update(kwargs)
        return [], []

    monkeypatch.setattr(store, "import_folder", fake)
    assert cli.main(["can", "import", "--ocr-engine", "ollama", "--ocr-model", "some-vision"]) == 0
    assert seen == {"ocr": True, "ocr_engine": "ollama", "ocr_model": "some-vision"}
    assert cli.main(["can", "import"]) == 0
    assert seen == {"ocr": False, "ocr_engine": "tesseract", "ocr_model": ""}


def test_vectors_build_status_and_a_hybrid_search(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["can", "import"]) == 0
    with serve() as fake:
        monkeypatch.setenv("PRIMARYSOURCE_OLLAMA_URL", fake.url)
        assert cli.main(["can", "vectors", "status"]) == 1  # nothing built yet: the error names the build command
        assert "vectors build" in capsys.readouterr().err
        capsys.readouterr()
        assert cli.main(["can", "vectors", "build", "--model", "fake-embed"]) == 0
        out = capsys.readouterr().out
        assert "embedded" in out and "fake-embed" in out
        assert cli.main(["can", "vectors", "build", "--model", "fake-embed"]) == 0
        assert " 0 embedded" in capsys.readouterr().out  # the second run reuses everything
        assert cli.main(["can", "vectors", "status"]) == 0
        assert "model: fake-embed" in capsys.readouterr().out
        assert cli.main(["can", "search", "gasket", "--hybrid"]) == 0
        hybrid = capsys.readouterr().out
    assert "gasket" in hybrid.lower()
    assert "warning:" not in hybrid
    assert "engine: hybrid fake-embed" in hybrid.splitlines()


def test_a_hybrid_search_says_which_engine_answered(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["can", "import"]) == 0
    with serve() as fake:
        monkeypatch.setenv("PRIMARYSOURCE_OLLAMA_URL", fake.url)
        assert cli.main(["can", "vectors", "build", "--model", "fake-embed"]) == 0
        capsys.readouterr()
        assert cli.main(["can", "search", "gasket", "--hybrid"]) == 0
        lines = capsys.readouterr().out.splitlines()
    assert lines.count("engine: hybrid fake-embed") == 1
    assert not any(line.startswith("warning:") for line in lines)


def test_a_plain_search_has_no_engine_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["can", "import"]) == 0
    capsys.readouterr()
    assert cli.main(["can", "search", "gasket"]) == 0
    assert "engine:" not in capsys.readouterr().out


def test_a_fallback_says_keyword_with_its_warning(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["can", "import"]) == 0
    capsys.readouterr()
    assert cli.main(["can", "search", "gasket", "--hybrid"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "engine: keyword (hybrid unavailable)" in lines
    assert lines.index("engine: keyword (hybrid unavailable)") < next(
        n for n, line in enumerate(lines) if line.startswith("warning: searched by keyword only")
    )


def test_a_hybrid_search_without_vectors_returns_the_keyword_result_with_a_warning(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["can", "import"]) == 0
    capsys.readouterr()
    assert cli.main(["can", "search", "gasket"]) == 0
    plain = capsys.readouterr().out
    assert cli.main(["can", "search", "gasket", "--hybrid"]) == 0
    hybrid = capsys.readouterr().out
    assert hybrid.startswith(plain.split("\n\n")[0])  # the same hits
    assert "warning: searched by keyword only: no vectors" in hybrid


def test_a_model_that_is_not_pulled_fails_the_build_with_the_pull_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["can", "import"]) == 0
    with serve() as fake:
        monkeypatch.setenv("PRIMARYSOURCE_OLLAMA_URL", fake.url)
        capsys.readouterr()
        assert cli.main(["can", "vectors", "build", "--model", "nope"]) == 1
    assert "action: ollama pull nope" in capsys.readouterr().err


def test_the_environment_turns_hybrid_on_for_a_search_that_does_not_ask(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["can", "import"]) == 0
    capsys.readouterr()
    assert cli.main(["can", "search", "gasket"]) == 0
    assert "warning:" not in capsys.readouterr().out
    monkeypatch.setenv("PRIMARYSOURCE_HYBRID", "1")  # what a server operator sets for the MCP tool
    assert cli.main(["can", "search", "gasket"]) == 0
    assert "searched by keyword only: no vectors" in capsys.readouterr().out

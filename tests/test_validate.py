"""`val.rerun_harness`: `primarysource validate <collection>` over invented scripts in a temporary directory."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource import cli, validate
from primarysource.errors import LibError


def _scripts(tmp_path: Path) -> Path:
    root = tmp_path / "scripts"
    root.mkdir()
    (root / "demo_good.py").write_text("print('cases 12  hit@1 10/12  hit@5 12/12  MRR 0.9')\n", encoding="utf-8")
    (root / "demo_bad.py").write_text("raise SystemExit('boom')\n", encoding="utf-8")
    (root / "demo_nocorpus.py").write_text(
        "import sys\nprint('x is not fetched: run `fetch`', file=sys.stderr)\nraise SystemExit(1)\n", encoding="utf-8"
    )
    (root / "demo_writer.py").write_text(
        "from pathlib import Path\nPath('out.json').write_text('{}')\nprint('wrote')\n", encoding="utf-8"
    )
    (root / "other_script.py").write_text("print('1/1')\n", encoding="utf-8")
    return root


def test_discovery_matches_the_collection_prefix_and_marks_writers(tmp_path: Path) -> None:
    found = validate.discover("demo", _scripts(tmp_path))
    assert [s.name for s in found] == ["demo_bad.py", "demo_good.py", "demo_nocorpus.py", "demo_writer.py"]
    assert {s.name for s in found if s.writes} == {"demo_writer.py"}


def test_agreement_reads_result_pairs_from_the_last_line_only() -> None:
    assert validate.agreement("1/2\ncases 3  hit@1 10/12 and 4/0 and 9/3\n") == ((10, 12),)
    assert validate.agreement("") == ()
    assert validate.agreement("2026/11 of 3.5/4 and a/b\n") == ()


def test_a_run_reports_each_status_and_exits_1_on_a_failure(tmp_path: Path) -> None:
    root = _scripts(tmp_path)
    lines: list[str] = []
    code = validate.validate("demo", directory=root, emit=lines.append)
    assert code == 1
    by_name = {line.split()[0]: line for line in lines}
    assert "ok" in by_name["demo_good.py"] and "10/12 12/12" in by_name["demo_good.py"]
    assert "failed" in by_name["demo_bad.py"] and "boom" in by_name["demo_bad.py"]
    assert "no corpus" in by_name["demo_nocorpus.py"]
    assert "skipped" in by_name["demo_writer.py"] and "writes files" in by_name["demo_writer.py"]
    assert lines[-1] == "demo: 1 ok, 1 failed, 1 no corpus, 1 skipped"
    assert not (Path.cwd() / "out.json").exists() and not (root / "out.json").exists()


def test_without_a_failure_the_exit_is_0_and_list_runs_nothing(tmp_path: Path) -> None:
    root = _scripts(tmp_path)
    (root / "demo_bad.py").unlink()
    assert validate.validate("demo", directory=root, emit=lambda _s: None) == 0
    shown: list[str] = []
    assert validate.validate("demo", directory=root, only_list=True, emit=shown.append) == 0
    assert any("would be skipped" in line for line in shown) and not any("agreement" in line for line in shown)


def test_a_collection_with_no_script_is_an_error_with_a_hint(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no validation script") as raised:
        validate.validate("nope", directory=_scripts(tmp_path))
    assert raised.value.hint


def test_a_script_that_never_ends_is_a_failure(tmp_path: Path) -> None:
    root = tmp_path / "scripts"
    root.mkdir()
    (root / "slow_wait.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    (script,) = validate.discover("slow", root)
    assert validate.run_script(script, timeout=0.5).status == validate.FAILED


def test_the_repository_scripts_are_found_and_the_writers_among_them_are_skipped() -> None:
    usb = {s.name: s for s in validate.discover("usb")}
    assert not usb["usb_measure_usb.py"].writes and usb["usb_build_usb_corpus.py"].writes
    assert {s.name for s in validate.discover("itu")} >= {"itu_eval_blind.py", "itu_eval_retrieval.py"}


def test_the_command_is_registered_in_the_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["validate", "usb", "--list"]) == 0
    assert "usb_measure_usb.py" in capsys.readouterr().out
    assert cli.main(["validate", "nosuchcollection"]) == 2
    assert "no validation script" in capsys.readouterr().err

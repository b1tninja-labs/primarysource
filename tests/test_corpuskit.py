"""The test kit itself (PLAN.md §3): a machine with no corpus, and the invented corpora put on it."""

from __future__ import annotations

import os
from pathlib import Path

import corpuskit
import pytest

from primarysource import cli, registry
from primarysource.home import collection_home
from primarysource.settings import NetworkDisabled, require_network


def test_an_isolated_machine_has_no_corpus_setting_of_its_own_and_no_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("PRIMARYSOURCE_ISO_HOME", "RFCLIB_HOME", "NISTLIB_CORPUS", "PRIMARYSOURCE_CAN_ACCEPT_TERMS"):
        monkeypatch.setenv(name, str(tmp_path / "the-owners"))
    home = corpuskit.isolate(monkeypatch, tmp_path)
    left = sorted(key for key in os.environ if key.startswith(corpuskit.SETTINGS))
    assert left == ["PRIMARYSOURCE_HOME", "PRIMARYSOURCE_NETWORK"]
    assert not list(home.iterdir())
    assert cli.__dict__["load_env"]() == ()
    assert Path.home().is_relative_to(tmp_path)
    for name in registry.available():
        assert collection_home(name).is_relative_to(tmp_path), name
    assert collection_home("zim", "zimlore").is_relative_to(tmp_path)
    with pytest.raises(NetworkDisabled):
        require_network("https://example.invalid/", "c2sp")


@pytest.mark.parametrize("name", sorted(corpuskit.INSTALLERS))
def test_each_invented_corpus_is_searchable_from_the_command_line(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("mcp")
    home = corpuskit.isolate(monkeypatch, tmp_path)
    corpuskit.install(monkeypatch, home, name)
    assert os.environ["PRIMARYSOURCE_NETWORK"] == "offline"  # lifted for the install only
    assert list((home / name).iterdir())
    capsys.readouterr()
    assert cli.main(["search", name, "zebra"]) == 0
    assert capsys.readouterr().out.strip()

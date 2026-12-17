"""An empty library with a manifest in reach is filled on first use; with no manifest nothing changes."""
# ruff: noqa: F811

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.zim import service, sync
from primarysource.zim.errors import ZimloreError

from .test_sync import Kiwix, kiwix  # noqa: F401  (the local catalogue and mirror)


def _manifest(home: Path, text: str) -> Path:
    path = home / sync.HOME_MANIFEST
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def online(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.chdir(tmp_path)


def test_first_use_with_a_manifest_fetches_the_library_and_then_answers(
    kiwix: Kiwix,
    home: Path,
    online: None,
) -> None:
    kiwix.publish("alpha", "2026-10-01")
    _manifest(home, 'libraries = ["alpha"]\n')
    rows = service.libraries()
    assert "alpha" in str(rows)
    assert len(kiwix.fetched()) == 2  # the .meta4 and the ZIM


def test_a_second_call_does_not_fetch_again(kiwix: Kiwix, home: Path, online: None) -> None:
    kiwix.publish("alpha", "2026-10-01")
    _manifest(home, 'libraries = ["alpha"]\n')
    service.libraries()
    before = list(kiwix.requests)
    service.libraries()
    assert kiwix.requests == before


def test_offline_does_not_fetch_and_leaves_the_empty_library_error(
    kiwix: Kiwix,
    home: Path,
    online: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kiwix.publish("alpha", "2026-10-01")
    _manifest(home, 'libraries = ["alpha"]\n')
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    with pytest.raises(ZimloreError, match="no ZIM files found") as raised:
        service.libraries()
    assert "zim get" in raised.value.cli_hint
    assert kiwix.requests == []


def test_read_only_does_not_fetch(kiwix: Kiwix, home: Path, online: None, monkeypatch: pytest.MonkeyPatch) -> None:
    kiwix.publish("alpha", "2026-10-01")
    _manifest(home, 'libraries = ["alpha"]\n')
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    with pytest.raises(ZimloreError, match="no ZIM files found"):
        service.libraries()
    assert kiwix.requests == []


def test_no_manifest_leaves_the_error_unchanged_and_fetches_nothing(kiwix: Kiwix, home: Path, online: None) -> None:
    kiwix.publish("alpha", "2026-10-01")
    with pytest.raises(ZimloreError, match="no ZIM files found") as raised:
        service.libraries()
    assert "zim catalog flask" in raised.value.cli_hint
    assert kiwix.requests == []


def test_a_failing_fetch_leaves_the_original_error(kiwix: Kiwix, home: Path, online: None) -> None:
    _manifest(home, 'libraries = ["alpha"]\n')  # the catalogue has no such entry
    with pytest.raises(ZimloreError, match="no ZIM files found"):
        service.libraries()
    assert kiwix.fetched() == []


def test_a_plan_over_the_manifest_budget_is_not_fetched_and_the_hint_says_what_it_would_download(
    kiwix: Kiwix,
    home: Path,
    online: None,
) -> None:
    kiwix.publish("alpha", "2026-10-01")
    _manifest(home, 'libraries = ["alpha"]\nbudget = "1KB"\n')
    with pytest.raises(ZimloreError, match="no ZIM files found") as raised:
        service.libraries()
    assert "would download" in raised.value.cli_hint and "alpha" in raised.value.cli_hint
    assert kiwix.fetched() == []


def test_a_plan_over_two_gib_with_no_budget_is_not_fetched(
    kiwix: Kiwix,
    home: Path,
    online: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kiwix.publish("alpha", "2026-10-01")
    _manifest(home, 'libraries = ["alpha"]\n')
    monkeypatch.setattr(service, "UNASKED_FETCH_BYTES", 10)
    with pytest.raises(ZimloreError, match="no ZIM files found") as raised:
        service.libraries()
    assert "would download" in raised.value.cli_hint
    assert kiwix.fetched() == []

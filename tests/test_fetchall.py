"""`primarysource fetch`: the plan table and the runner, with invented collections and no network."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from primarysource import cli, fetchall, registry, terms
from primarysource.errors import LibError
from primarysource.fetchall import GATED, HOLD, OPEN, OWNER, Plan


def _entries(calls: list[tuple[str, list[str]]], fail: dict[str, Any] | None = None) -> Callable[[str], Any]:
    def entry(name: str) -> Callable[[list[str]], Any]:
        def run(argv: list[str]) -> Any:
            calls.append((name, argv))
            what = (fail or {}).get(name)
            if isinstance(what, Exception):
                raise what
            return what

        return run

    return entry


TABLE = {
    p.name: p
    for p in (
        Plan("alpha", OPEN, (("import",),), once=True),
        Plan("beta", OPEN, (("fetch",), ("sync",))),
        Plan("gamma", GATED, (("fetch",),)),
        Plan("delta", HOLD, (("fetch",),)),
        Plan("epsilon", OWNER, (), "bring your own"),
        Plan("zeta", OPEN, (("fetch",),), gate=True),
    )
}


_MARKS: list[Path] = []


@pytest.fixture(autouse=True)
def _marks(tmp_path: Path) -> None:
    _MARKS[:] = [tmp_path]


def _mark(name: str) -> Path:
    return _MARKS[0] / name / fetchall.INCOMPLETE


@pytest.fixture(autouse=True)
def _table(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetchall, "plans", lambda: TABLE)
    monkeypatch.setattr(registry, "available", lambda: list(TABLE))
    monkeypatch.setattr(terms, "_GRANTED", set())
    for name in TABLE:
        monkeypatch.delenv(f"PRIMARYSOURCE_{name.upper()}_ACCEPT_TERMS", raising=False)


def _main(args: list[str], calls: list[tuple[str, list[str]]], **kwargs: Any) -> int:
    return fetchall.main(
        args,
        entry=_entries(calls, kwargs.get("fail")),
        has_data=kwargs.get("has_data", lambda _: False),
        marker=_mark,
    )


def test_all_runs_the_open_collections_in_order_and_each_of_their_steps(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[tuple[str, list[str]]] = []
    assert _main(["--all"], calls) == 0
    assert calls == [("alpha", ["import"]), ("beta", ["fetch"]), ("beta", ["sync"]), ("zeta", ["fetch"])]
    err = capsys.readouterr().err
    assert "not included in --all (2): gamma, delta" in err


def test_a_gated_collection_is_refused_without_the_flag_and_runs_with_it(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[tuple[str, list[str]]] = []
    assert _main(["gamma"], calls) == 1 and calls == []
    assert "PRIMARYSOURCE_GAMMA_ACCEPT_TERMS=1" in capsys.readouterr().out
    assert _main(["gamma", "--accept-terms"], calls) == 0 and calls == [("gamma", ["fetch"])]
    assert terms.accepted(terms.Terms("gamma", "gamma")) and not terms.accepted(terms.Terms("zeta", "zeta"))


def test_the_flag_accepts_only_the_collections_named_and_all_does_not_take_it() -> None:
    calls: list[tuple[str, list[str]]] = []
    assert _main(["zeta", "gamma", "--accept-terms"], calls) == 0
    assert terms.accepted(terms.Terms("zeta", "z")) and terms.accepted(terms.Terms("gamma", "g"))
    assert not terms.accepted(terms.Terms("beta", "b"))
    with pytest.raises(LibError, match="--all does not take --accept-terms"):
        _main(["--all", "--accept-terms"], calls)


def test_a_collection_that_downloads_anew_each_run_is_skipped_when_it_has_data() -> None:
    calls: list[tuple[str, list[str]]] = []
    assert _main(["alpha", "beta"], calls, has_data=lambda _: True) == 0
    assert [c[0] for c in calls] == ["beta", "beta"]  # alpha is `once`; beta is idempotent and always runs
    calls.clear()
    assert _main(["alpha", "--again"], calls, has_data=lambda _: True) == 0 and calls == [("alpha", ["import"])]


def test_a_fetch_that_did_not_finish_runs_again_though_there_is_data() -> None:
    calls: list[tuple[str, list[str]]] = []
    assert _main(["alpha"], calls, fail={"alpha": 1}) == 1 and _mark("alpha").exists()
    assert _main(["alpha"], calls, has_data=lambda _: True) == 0 and len(calls) == 2
    assert not _mark("alpha").exists()
    assert _main(["alpha"], calls, has_data=lambda _: True) == 0 and len(calls) == 2


def test_ctrl_c_in_a_typer_command_stops_the_run() -> None:
    calls: list[tuple[str, list[str]]] = []

    def entry(name: str) -> Callable[[list[str]], Any]:
        def run(argv: list[str]) -> Any:
            calls.append((name, argv))
            raise SystemExit(130)

        return run

    with pytest.raises(KeyboardInterrupt):
        fetchall.main(["beta", "zeta"], entry=entry, marker=_mark)
    assert [c[0] for c in calls] == ["beta"]


def test_the_terms_variable_is_read_and_a_bad_one_fails_that_collection_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[str, list[str]]] = []
    monkeypatch.setenv("PRIMARYSOURCE_ZETA_ACCEPT_TERMS", "1")
    assert _main(["zeta"], calls) == 0 and "left out" not in capsys.readouterr().out
    monkeypatch.setenv("PRIMARYSOURCE_GAMMA_ACCEPT_TERMS", "maybe")
    assert _main(["gamma", "beta"], calls) == 1
    assert [c[0] for c in calls][-2:] == ["beta", "beta"]


def test_a_failure_is_an_outcome_and_the_next_collection_still_runs(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[tuple[str, list[str]]] = []
    fail = {"alpha": LibError("no network", "try later"), "beta": 2}
    assert _main(["alpha", "beta", "zeta"], calls, fail=fail) == 1
    assert [c[0] for c in calls] == ["alpha", "beta", "zeta"]  # beta's first step failed, its second did not run
    out = capsys.readouterr().out
    assert "failed   alpha  no network (try later)" in out and "failed   beta" in out and "fetched  zeta" in out


def test_an_unnamed_collection_and_nothing_to_do_are_errors_with_a_remedy() -> None:
    with pytest.raises(LibError, match="no fetch plan for nope") as raised:
        _main(["nope"], [])
    assert "--list" in raised.value.hint
    with pytest.raises(LibError, match="nothing to fetch"):
        _main([], [])


def test_dry_run_runs_nothing_and_a_gated_source_collection_says_it_leaves_them_out(
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[tuple[str, list[str]]] = []
    assert _main(["--all", "--dry-run"], calls) == 0 and calls == []
    assert "primarysource beta fetch; primarysource beta sync" in capsys.readouterr().out
    assert _main(["zeta"], calls) == 0
    assert "left out: add --accept-terms" in capsys.readouterr().out


def test_an_owner_collection_is_skipped_with_what_to_do(capsys: pytest.CaptureFixture[str]) -> None:
    assert _main(["epsilon"], []) == 0
    assert "skipped  epsilon  bring your own" in capsys.readouterr().out


def test_the_shipped_table_names_registered_collections_once_each_with_a_known_kind() -> None:
    from primarysource.fetchplans import PLANS

    names = [p.name for p in PLANS]
    assert len(names) == len(set(names))
    assert set(names) == {*registry.BUILTIN}
    assert {p.kind for p in PLANS} <= {OPEN, GATED, HOLD, OWNER}
    for plan in PLANS:
        assert (plan.kind == OWNER) == (not plan.steps), plan.name
        assert plan.kind != GATED or plan.gate, plan.name


def test_the_command_is_reached_from_the_primarysource_command(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake(argv: Sequence[str]) -> int:
        seen.append(list(argv))
        return 0

    monkeypatch.setattr(fetchall, "main", fake)
    assert cli.main(["fetch", "--list"]) == 0 and seen == [["--list"]]

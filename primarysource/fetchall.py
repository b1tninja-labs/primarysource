"""`primarysource fetch`: run the download commands of several collections in turn.

    primarysource fetch --list                      every collection and what `fetch` runs for it
    primarysource fetch --all                       every `open` collection, one after another
    primarysource fetch man virtio tcg --accept-terms
                                                    the named ones; `--accept-terms` accepts the terms of the named
                                                    collections that have a gate, for this run only
    primarysource fetch --all --dry-run             what would run, without running it

Each collection keeps its own command (`primarysource man import`, `primarysource elf fetch`, ...) and its own
checks: this module calls it, with the arguments in `fetchplans.PLANS`, in this process, and goes on to the next when
one fails. A collection whose own command downloads again on every run (`once`) is skipped when it already has data,
unless the last `fetch` of it did not finish (`INCOMPLETE` in its folder); `--again` runs it anyway.

Kinds, which decide what `--all` and a bare name do:

- `open`: the publisher's licence lets the owner copy the text and nothing is asked of the owner. `--all` runs it.
  A collection with a `gate` has some sources that need the owner's acceptance; run without `--accept-terms` its own
  command leaves those out and says so.
- `gated`: every source is behind `primarysource.terms`. Run only when named, and only with `--accept-terms` (or the
  variable set): one flag cannot accept the terms of publishers the owner has not named.
- `hold`: no gate, but the docs record personal-use or no-reproduction terms, no licence reading, an account, or a
  very large or slow fetch. Run only when named; `--all` leaves it out and `--list` says why.
- `owner`: the owner supplies the files, or the collection is derived from another; there is nothing to fetch.

`--accept-terms` is the owner's assertion, as the variable is (`docs/terms-gate.md`); it is not checked.
"""

from __future__ import annotations

import argparse
import contextlib
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from primarysource import autoserve, registry, status, terms
from primarysource.errors import LibError

OPEN, GATED, HOLD, OWNER = "open", "gated", "hold", "owner"
INCOMPLETE = ".fetch-incomplete"
"""A hidden file in a `once` collection's folder while its fetch has not finished; hidden files are not data."""


@dataclass(frozen=True, slots=True)
class Plan:
    """How one collection is fetched: the arguments of its own command (one or more, run in order), and what kind of
    fetch it is. `once`: the command downloads again on every run, so it is skipped when the collection has data.
    `gate`: some sources are behind the terms gate, and `--accept-terms` includes them."""

    name: str
    kind: str
    steps: tuple[tuple[str, ...], ...] = ()
    note: str = ""
    once: bool = False
    gate: bool = False


@dataclass(frozen=True, slots=True)
class Outcome:
    name: str
    state: str  # "fetched", "skipped", "failed", "refused" or "planned"
    detail: str = ""


def plans() -> Mapping[str, Plan]:
    """The table, by collection name."""
    from primarysource.fetchplans import PLANS

    return {p.name: p for p in PLANS}


def select(names: Sequence[str], everything: bool, table: Mapping[str, Plan], known: set[str]) -> list[Plan]:
    """The plans to run, in order: the named ones, then (with `everything`) each `open` plan not named whose
    collection is registered."""
    unknown = [n for n in names if n not in table]
    if unknown:
        raise LibError(
            f"no fetch plan for {', '.join(unknown)}",
            "`primarysource fetch --list` shows what can be fetched",
        )
    chosen = [table[n] for n in dict.fromkeys(names)]
    if everything:
        chosen += [p for p in table.values() if p.kind == OPEN and p.name not in names and p.name in known]
    return chosen


def _entry(name: str) -> Callable[[list[str]], Any]:
    collection = registry.load(name)
    return registry.attribute(collection, collection.cli, "command line")  # type: ignore[no-any-return]


def _has_data(name: str) -> bool:
    try:
        return autoserve.has_data(name)
    except Exception:  # noqa: BLE001 - a collection that cannot say has no data we can rely on
        return False


def _marker(name: str) -> Path:
    return status._resolve_home(name, status.INDEXED.get(name)) / INCOMPLETE


def run_plan(
    plan: Plan,
    accept: bool,
    again: bool = False,
    *,
    entry: Callable[[str], Callable[[list[str]], Any]] = _entry,
    has_data: Callable[[str], bool] = _has_data,
    marker: Callable[[str], Path] = _marker,
) -> Outcome:
    """Run one collection's command(s). A refusal by the terms gate, a `LibError` and a non-zero exit are outcomes,
    not exceptions: the next collection still runs."""
    if plan.kind == OWNER or not plan.steps:
        return Outcome(plan.name, "skipped", plan.note or "the owner supplies the files")
    gate = terms.Terms(plan.name, plan.name)
    try:
        allowed = accept or ((plan.gate or plan.kind == GATED) and terms.accepted(gate))
    except LibError as exc:  # a variable that says neither yes nor no
        return Outcome(plan.name, "failed", exc.message + (f" ({exc.hint})" if exc.hint else ""))
    if plan.kind == GATED and not allowed:
        return Outcome(
            plan.name,
            "refused",
            f"behind the terms gate: add --accept-terms to this command ({plan.note or 'read the publisher terms'}), "
            f"or set {gate.variable}=1",
        )
    unfinished = marker(plan.name) if plan.once else None
    if unfinished is not None and not again and not unfinished.exists() and has_data(plan.name):
        return Outcome(plan.name, "skipped", "already has data; --again fetches it anew")
    if accept and (plan.gate or plan.kind == GATED):
        terms.grant_collection(plan.name)
    if unfinished is not None:
        with contextlib.suppress(OSError):  # without the marker a failed fetch needs `--again`
            unfinished.parent.mkdir(parents=True, exist_ok=True)
            unfinished.touch()
    for step in plan.steps:
        try:
            code = entry(plan.name)(list(step))
        except LibError as exc:
            return Outcome(plan.name, "failed", exc.message + (f" ({exc.hint})" if exc.hint else ""))
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
            if code == 130:  # Ctrl-C, as a typer command reports it: stop the whole run
                raise KeyboardInterrupt from None
        except Exception as exc:  # noqa: BLE001 - one collection's failure must not stop the others
            return Outcome(plan.name, "failed", f"{type(exc).__name__}: {exc}")
        if code not in (0, None):
            return Outcome(plan.name, "failed", f"`{' '.join(step)}` exited {code}")
    if unfinished is not None:
        with contextlib.suppress(OSError):
            unfinished.unlink()
    skipped = " (sources behind the terms gate are left out: add --accept-terms)" if plan.gate and not allowed else ""
    return Outcome(plan.name, "fetched", skipped.strip())


def describe(plan: Plan) -> str:
    commands = "; ".join(f"primarysource {plan.name} {' '.join(step)}" for step in plan.steps) or "-"
    flags = ("once " if plan.once else "") + ("gate " if plan.gate else "")
    return (
        f"{plan.name:<11} {plan.kind:<6} {commands}"
        + (f"   [{flags.strip()}]" if flags else "")
        + (f"   # {plan.note}" if plan.note else "")
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="primarysource fetch",
        description="Fetch several collections: each one's own download command, in turn.",
    )
    parser.add_argument("collections", nargs="*", help="collections to fetch (see --list)")
    parser.add_argument("--all", action="store_true", help="also fetch every open-licence collection")
    parser.add_argument("--list", action="store_true", help="show every plan and its kind, then stop")
    parser.add_argument("--dry-run", action="store_true", help="show what would run, and run nothing")
    parser.add_argument("--again", action="store_true", help="run a collection that already has data anew")
    parser.add_argument(
        "--accept-terms",
        action="store_true",
        help="for the named collections that have a gate: accept the publisher's terms for this run",
    )
    return parser


def main(
    argv: Sequence[str],
    *,
    entry: Callable[[str], Callable[[list[str]], Any]] = _entry,
    has_data: Callable[[str], bool] = _has_data,
    marker: Callable[[str], Path] = _marker,
) -> int:
    args = _parser().parse_args(list(argv))
    table = plans()
    if args.list:
        for plan in table.values():
            print(describe(plan))
        return 0
    if args.all and args.accept_terms:
        raise LibError(
            "--all does not take --accept-terms",
            "name the collections whose terms you accept: primarysource fetch tcg card --accept-terms",
        )
    if not args.collections and not args.all:
        raise LibError("nothing to fetch", "name collections, or use --all; --list shows the choices")
    chosen = select(args.collections, args.all, table, set(registry.available()))
    results: list[Outcome] = []
    for plan in chosen:
        if args.dry_run:
            results.append(Outcome(plan.name, "planned", describe(plan)))
            continue
        print(f"== {plan.name}", flush=True)
        results.append(run_plan(plan, args.accept_terms, args.again, entry=entry, has_data=has_data, marker=marker))
        print(f"-- {plan.name}: {results[-1].state} {results[-1].detail}".rstrip(), flush=True)
    print()
    for result in results:
        print(f"{result.state:<8} {result.name}" + (f"  {result.detail}" if result.detail else ""))
    if args.all:
        held = [p.name for p in table.values() if p.kind in (GATED, HOLD) and p.name not in args.collections]
        print(
            f"\nnot included in --all ({len(held)}): {', '.join(held)}\n"
            "  name one to fetch it; `primarysource fetch --list` shows what each runs",
            file=sys.stderr,
        )
    return 1 if any(r.state in ("failed", "refused") for r in results) else 0

"""`primarysource validate <collection>`: rerun a collection's validation scripts and report agreement
(`val.rerun_harness`).

`docs/validation.md` measured each parser against a second source with scripts, so that a parser change is measured
rather than argued. This runs the scripts of that kind that live in the repository's `scripts/` directory, named
`<collection>_<what>.py`, one subprocess each, and prints one line per script and a total.

A baseline is what an earlier run printed: `--save-baseline` writes it (by default to `validate/<collection>.json`
under the library home, never the checkout), and every later run shows it beside each script and exits 1 when a
ratio is lower than it was, so a parser change is compared before and after.

The run is offline and read-only by construction, not by promise:

- a script whose source writes (`write_text`, `write_bytes`, `open(..., "w")`, `unlink`, `mkdir`, `shutil.copy`,
  `move`, `rmtree`) is listed as `skipped` and never run, because rerunning it would change the checkout or the
  owner's data;
- the others run with a scratch directory as their working directory, `PRIMARYSOURCE_READONLY=1`, and `PYTHONPATH`
  pointing at this checkout. They read the owner's local corpus. In the script's own process a connection to any
  host but this machine raises and name lookups do too (`_OFFLINE`); a program the script starts is not covered,
  so a script that fetches must still be named in `NETWORK_SCRIPTS`, which skips it (none is today).

A script that finds no corpus (it says `not fetched`, `not installed` or `no such file` and exits non-zero) is
`no corpus`, which is an answer about the machine and not a failure. Any other non-zero exit, or a timeout, is
`failed` and makes the command exit 1. The "agreement" printed for a script is every `n/m` pair on the last line of
its output, nothing more: the script's own output stays the authority, and `--verbose` shows all of it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess  # noqa: S404 - runs this repository's own scripts/ files with a fixed argv and no shell
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from primarysource.errors import LibError
from primarysource.home import collection_home

TIMEOUT = 900.0
NETWORK_SCRIPTS: frozenset[str] = frozenset()

_WRITES = re.compile(
    r"\.write_text\(|\.write_bytes\(|\.unlink\(|\.mkdir\(|shutil\.(?:copy\w*|move|rmtree)\(|"
    r"""\bopen\([^)\n]*,\s*(?:mode\s*=\s*)?["'][^"']*[wax+]"""
)
_NO_CORPUS = re.compile(r"not fetched|not installed|no such file|not found|is not a directory", re.IGNORECASE)
_PAIR = re.compile(r"(?<![\w./])(\d+)/(\d+)(?![\w/.])")

# Runs a script with sockets closed to every host but this one (loopback stays: Windows asyncio needs it).
_OFFLINE = """
import os, runpy, socket, sys

LOCAL = (None, "", "localhost", "127.0.0.1", "::1")
REFUSAL = "primarysource validate runs offline: a script may not reach "

def guard(real, host_of):
    def call(*args, **kwargs):
        host = host_of(args)
        if host not in LOCAL:
            raise OSError(REFUSAL + str(host))
        return real(*args, **kwargs)
    return call

def peer(args):
    address = args[-1]
    return address[0] if isinstance(address, tuple) else None

for name in ("connect", "connect_ex", "sendto"):
    setattr(socket.socket, name, guard(getattr(socket.socket, name), peer))
for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex"):
    setattr(socket, name, guard(getattr(socket, name), lambda args: args[0]))

sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(sys.argv[0])
runpy.run_path(sys.argv[0], run_name="__main__")
"""

OK = "ok"
FAILED = "failed"
NO_CORPUS = "no corpus"
SKIPPED = "skipped"


@dataclass(frozen=True)
class Script:
    name: str
    path: Path
    writes: bool
    network: bool


@dataclass(frozen=True)
class Outcome:
    script: Script
    status: str
    agreement: tuple[tuple[int, int], ...]
    last: str
    output: str


def scripts_dir() -> Path:
    """The checkout's `scripts/` directory."""
    return Path(__file__).resolve().parents[1] / "scripts"


def discover(collection: str, directory: Path | None = None) -> list[Script]:
    """The scripts named `<collection>_*.py` in `directory`, sorted; each marked for what it would do if run."""
    root = scripts_dir() if directory is None else directory
    if not root.is_dir():
        raise LibError(
            f"there is no scripts directory at {root}",
            "validate runs the repository's scripts/, so it needs a source checkout, not an installed package",
        )
    found = []
    for path in sorted(root.glob(f"{collection}_*.py")):
        source = path.read_text(encoding="utf-8", errors="replace")
        found.append(Script(path.name, path, bool(_WRITES.search(source)), path.name in NETWORK_SCRIPTS))
    return found


def agreement(output: str) -> tuple[tuple[int, int], ...]:
    """The `n/m` pairs on the last non-empty line, with `m` above zero and `n` not above `m`."""
    lines = [line for line in output.splitlines() if line.strip()]
    if not lines:
        return ()
    return tuple((int(n), int(m)) for n, m in _PAIR.findall(lines[-1]) if int(m) and int(n) <= int(m))


def run_script(script: Script, *, timeout: float = TIMEOUT, python: str | None = None) -> Outcome:
    """Run one script, or say why it was not run."""
    if script.writes or script.network:
        why = "it fetches" if script.network else "its source writes files"
        return Outcome(script, SKIPPED, (), f"not run: {why}", "")
    env = {**os.environ, "PYTHONPATH": str(scripts_dir().parent), "PYTHONIOENCODING": "utf-8"}
    env["PRIMARYSOURCE_READONLY"] = "1"
    with tempfile.TemporaryDirectory() as scratch:
        try:
            done = subprocess.run(  # noqa: S603 - fixed argv, no shell
                [python or sys.executable, "-c", _OFFLINE, str(script.path)],
                capture_output=True,
                timeout=timeout,
                check=False,
                cwd=scratch,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return Outcome(script, FAILED, (), f"timed out after {timeout:.1f}s", "")
        except OSError as exc:
            return Outcome(script, FAILED, (), f"could not be started: {exc}", "")
    out = done.stdout.decode("utf-8", errors="replace")
    err = done.stderr.decode("utf-8", errors="replace")
    text = out + (("\n" + err) if err.strip() else "")
    lines = [line.strip() for line in (out if out.strip() else err).splitlines() if line.strip()]
    last = lines[-1] if lines else "(no output)"
    if done.returncode != 0:
        return Outcome(script, NO_CORPUS if _NO_CORPUS.search(text) else FAILED, (), last, text)
    return Outcome(script, OK, agreement(out), last, text)


def _ratios(pairs: Sequence[tuple[int, int]]) -> str:
    return " ".join(f"{n}/{m}" for n, m in pairs)


def summary_line(outcome: Outcome) -> str:
    pairs = _ratios(outcome.agreement)
    shown = f"agreement {pairs}" if pairs else outcome.last
    return f"{outcome.script.name:36} {outcome.status:10} {shown}"


def default_baseline(collection: str) -> Path:
    return collection_home("validate") / f"{collection}.json"


def load_baseline(path: Path) -> dict[str, tuple[tuple[int, int], ...]]:
    """script name -> the ratios an earlier run printed; empty when there is no baseline."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(name): tuple((int(n), int(m)) for n, m in pairs) for name, pairs in data.items()}
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise LibError(f"{path} is not a baseline: {exc}", "rewrite it with --save-baseline") from exc


def compare(outcome: Outcome, before: tuple[tuple[int, int], ...] | None) -> tuple[str, bool]:
    """What to print after a script's line, and whether it got worse. A ratio is worse when it is lower, or is
    no longer printed; a corpus that grew with the same share found is not."""
    if before is None or outcome.status != OK:
        return "", False
    now = outcome.agreement
    if now == before:
        return "  (unchanged)", False
    worse = len(now) < len(before) or any(n * m0 < n0 * m for (n, m), (n0, m0) in zip(now, before, strict=False))
    return f"  (was {_ratios(before)}{', WORSE' if worse else ''})", worse


def validate(
    collection: str,
    *,
    only_list: bool = False,
    verbose: bool = False,
    timeout: float = TIMEOUT,
    directory: Path | None = None,
    emit: Callable[[str], None] = print,
    baseline: Path | None = None,
    save_baseline: bool = False,
) -> int:
    """Run (or with `only_list`, just list) the collection's scripts. 1 when a script failed or printed a lower
    ratio than the one in the `baseline` file, else 0. `save_baseline` writes this run's ratios there, keeping the
    entries of scripts that did not run."""
    found = discover(collection, directory)
    if not found:
        raise LibError(
            f"no validation script is named {collection}_*.py in scripts/",
            "docs/validation.md says which collections have been measured; a collection without a script has not",
        )
    if only_list:
        for script in found:
            emit(f"{script.name:36} {'writes files: would be skipped' if script.writes else 'would run'}")
        return 0
    before = load_baseline(baseline) if baseline is not None else {}
    outcomes = []
    worse = 0
    for script in found:
        outcome = run_script(script, timeout=timeout)
        outcomes.append(outcome)
        note, lower = compare(outcome, before.get(script.name))
        worse += lower
        emit(summary_line(outcome) + note)
        if verbose and outcome.output.strip():
            emit(outcome.output.rstrip())
    names = (OK, FAILED, NO_CORPUS, SKIPPED)
    counts = {name: sum(1 for o in outcomes if o.status == name) for name in names}
    total = ", ".join(f"{counts[name]} {name}" for name in names)
    emit(f"{collection}: {total}" + (f", {worse} worse than the baseline" if worse else ""))
    if save_baseline and baseline is not None:
        ran = {o.script.name: o.agreement for o in outcomes if o.status == OK and o.agreement}
        baseline.parent.mkdir(parents=True, exist_ok=True)
        baseline.write_text(json.dumps({**before, **ran}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        emit(f"baseline written to {baseline}")
    return 1 if counts[FAILED] or worse else 0


def main(args: Sequence[str]) -> int:
    """Entry for `primarysource validate <collection>`."""
    parser = argparse.ArgumentParser(
        prog="primarysource validate", description="rerun a collection's validation scripts"
    )
    parser.add_argument("collection", help="the collection whose scripts to run, e.g. itu")
    parser.add_argument("--list", action="store_true", help="show the scripts and what would happen, run nothing")
    parser.add_argument("--verbose", action="store_true", help="print each script's full output")
    parser.add_argument("--timeout", type=float, default=TIMEOUT, help="seconds allowed per script")
    parser.add_argument("--baseline", type=Path, help="the baseline file (default: validate/<collection>.json)")
    parser.add_argument("--save-baseline", action="store_true", help="keep this run's ratios to compare with")
    ns = parser.parse_args(list(args))
    return validate(
        ns.collection,
        only_list=ns.list,
        verbose=ns.verbose,
        timeout=ns.timeout,
        baseline=ns.baseline or default_baseline(ns.collection),
        save_baseline=ns.save_baseline,
    )

# Would a projecthub shell help with parsing and indexing headers?

Proposal, 2026-12-20. Nothing was registered, generated, pushed or opened in projecthub, on GitHub or anywhere: this
note is the whole deliverable. What a shell is was read from `D:\code\projecthub` (`docs/agents.md`,
`src/projecthub/shells/`: `generate.py`, `verify.py`, `data/`, `templates/`). `D:\code\projecthub\AGENTS.md` does not
exist; the workspace `D:\code\AGENTS.md` and `docs/agents.md` were read instead.

## What a shell is, as read

A *shell* is a generated project skeleton for an RFC-driven protocol library: tables in `shells/data/` (names,
position, routing, dependencies) and templates (`index.md.tpl`, `test_roadmap_rows.py.tpl`, `test_public_api.py.tpl`)
render a repository with a `ROADMAP.md` obligation matrix, `docs/plan.md` (tier, wave, blocking dependencies), CI and
security workflows, an `AGENTS.md`, and a `.clinerules/10-rfclib.md`. `python -m projecthub shells verify` then runs
five gates on every qualifying project (compile, pytest, ruff lint, ruff format, mypy), pinned to
`requirements-dev.txt`, with a 900 s timeout per gate and an optional `--json` evidence record of every test and
outcome. A project qualifies by having a `ROADMAP.md` and a `pyproject.toml`. `generate` rewrites only files it still
owns. Work state moves to GitHub Project 1.

## What it would do for this corpus

1. **Take the parser out of primarysource into its own small library** (working name `cdecl`: the part of
   `sdkheaders` that knows C, not Windows): `parse.py`, `structure.py`, `values.py`, `packing.py` and the identifier
   splitter, standard library only, bytes in, declarations out, no SQLite and no terms gate. Today they sit under a
   collection that is gated for one vendor's licence, but nothing in them is Windows-specific; the same code could read
   any C header tree (Linux uapi, EDK2): collections for them exist (`linuxsrc`, `tianocore`); whether they hold headers
   this parser suits was not checked. A
   library with no corpus has no reason to sit behind a terms gate.
2. **Turn the limits into a matrix.** `docs/winheaders.md` §4 and §8 list what is not resolved (an `#if` side, a
   macro-built declaration, packing, bound macros, C++). In a shell each is a `ROADMAP.md` row with a test that
   names it, which is what `primarysource/AGENTS.md` already demands (`[ok]` needs a named test that exists) and
   what `shells verify` can then count across projects instead of a prose list.
3. **Give the five gates and the evidence record to code that today has only `pytest`/`ruff`/`mypy` by hand.** The
   `--json` record (commit, gates, every test node) is the proof a hand-over note can cite.
4. **Keep the corpus out of it.** The shell's tests would be invented headers, as now; primarysource keeps the
   store, the index, the gate and the MCP tools and imports the library.

## What it would cost

| Item | Cost |
|---|---|
| Registration | an entry in projecthub's registry and data tables (`names`, `position`: tier, wave and dependencies, each transcribed from `PORTFOLIO.md`, which stays the authority and has to be changed first); a `PORTFOLIO.md` row; a repository; an issue per obligation row for `sync --check`. Each is the owner's decision and an outward-facing change: none was made. |
| Fit | the templates are written for RFC protocol libraries (a `rfclib` rule file, RFC-keyed rows). A C-parser has no RFC. `generate --plan` mentions a "registered non-shell project", so a cheaper route exists: register it as a plain project with a `ROADMAP.md`, a `pyproject.toml` and `docs/plan.md`, and take only `verify`. Not tested here. |
| Move | the primarysource rule is "move code behind the tests that already pin it, and the library then imports it". The tests that pin the parser are in `tests/test_sdkheaders.py`, `test_sdkheaders_structure.py` and `test_sdkheaders_search.py`; they move with it, and primarysource's sdkheaders keeps tests for the store, the index and the gate. About 900 lines of source (`parse`, `structure`, `values`, `packing`) and the tests that exercise them. Two copies for a time would drift, which is what the repository exists to end. |
| Coordination | other sessions edit primarysource; `AGENTS.md` there says the sibling libraries are changed under their own `AGENTS.md`. The move is one session's change, and primarysource's dependency on the new package is a new extra. |
| Running cost | `verify` over the workspace is a pass of every project; one more project adds its gates (here about 10 s of tests). |

## Recommendation

Not yet. The benefit that does not need a shell, a library with a named test per limit, is available inside
primarysource now and is what `docs/winheaders.md` §8 does. A shell pays when a **second consumer** of the parser
exists (a Linux or EDK2 header collection that wants the same declarations) or when the parser grows past what one
collection should carry (an `#if` evaluator, a type-size model). Neither exists. If either arrives, extract then, as a
plain registered project with `verify`, not a generated shell, unless the owner wants the full matrix and plan files.

**What would change this answer:** the owner wants `verify`'s evidence record for header work; another collection
adopts the parser; or a size/offset model is wanted, which is a compiler-sized project and belongs outside a
collection.

"""The terms-acknowledgement gate for collections built from files whose publisher's terms the owner must accept.

A collection that holds a publisher's files (`gm`, `can`, and later `autosar`) imports them into a home folder and
serves text from them. Whether the owner may do that is the owner's reading of the publisher's terms, not
something this package can check. The gate makes the owner say so, once, in a place the program can see:

- the environment variable `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS` (`1`, `true` or `yes`, in any case) asserts that the
  owner has read the publisher's terms for the files in that collection's home and accepts them. Unset, blank,
  `0`, `false`, `no` and `off` mean not accepted; any other value is an error naming the variable, as
  `settings.py` does for the network variable, never a silent "no". One line answers every collection: the global
  `PRIMARYSOURCE_ACCEPT_TERMS` stands in for any collection whose own variable is unset or blank (a `0` on a
  collection's own variable still vetoes the global for that publisher);
- without it `import` and every read command refuse, with a `LibError` naming the variable, the home folder and,
  only when the collection gave one that was verified, the publisher's terms URL;
- with it, an import records the acknowledgement in the collection's `install.json`
  (`terms_acknowledgement`: the variable, and for each document the UTC time it was first recorded);
- serving a document needs both the variable and a recorded acknowledgement for that document, so an index built
  by anything other than the gated import is refused rather than answered.

The gate records an assertion; it does not check anyone's licence. `docs/terms-gate.md` says so, and why the
existing `iso` collection is not behind it. No publisher's terms text is held here.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource.errors import LibError

RECORD_KEY = "terms_acknowledgement"
_GRANTED: set[str] = set()
"""Variables whose terms the owner accepted in this process by answering an MCP elicitation (`ask`); a grant lasts
until the process ends and is never written anywhere."""
ACCEPT = ("1", "true", "yes")
DECLINE = ("0", "false", "no", "off")

GLOBAL_VARIABLE = "PRIMARYSOURCE_ACCEPT_TERMS"
"""The one variable that stands for every collection's gate. Set to a yes it answers the owner's "just do it" once:
every `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS` reads as accepted without its own line, and a per-collection line still
rules, so a `0` there vetoes the global for that one publisher. Unset or blank, the global is ignored and only the
per-collection variables count."""


def _value(env: Mapping[str, str], name: str) -> str:
    return (env.get(name) or "").strip()


def _check(value: str, variable: str) -> bool | None:
    """True for a yes, False for a no, None for an unrecognised value (an error, never a silent no)."""
    if not value:
        return None
    lowered = value.lower()
    if lowered in DECLINE:
        return False
    if lowered in ACCEPT:
        return True
    raise LibError(
        f"{variable}={value!r} is not a yes or a no",
        f"set {variable} to 1 (you have read the publisher's terms and accept them), or leave it unset",
    )


@dataclass(frozen=True, slots=True)
class Terms:
    """What a collection says about the terms of the files it holds. `url` is the publisher's terms page, given
    only when it was read and checked; None otherwise (the error then does not point at a page nobody verified)."""

    collection: str
    publisher: str
    url: str | None = None

    @property
    def variable(self) -> str:
        return f"PRIMARYSOURCE_{self.collection.upper()}_ACCEPT_TERMS"


class TermsRefused(LibError):
    """`refusal`'s error, carrying the `terms` so a server can offer the owner a chance to accept them (`ask`)."""

    def __init__(self, message: str, hint: str, terms: Terms) -> None:
        super().__init__(message, hint)
        self.terms = terms


def grant(terms: Terms) -> None:
    """Accept `terms` for this process only: what the owner's answer to an elicitation does."""
    _GRANTED.add(terms.variable)


ACCEPT_FLAG = "--accept-terms"


def take_flag(args: list[str]) -> tuple[list[str], bool]:
    """`args` without `--accept-terms`, and whether it was there. The flag is the command-line form of the
    variable: it asserts, for this one run, what `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS=1` asserts for good."""
    kept = [a for a in args if a != ACCEPT_FLAG]
    return kept, len(kept) != len(args)


def grant_collection(collection: str) -> None:
    """Accept the terms of `collection` for this process, as `PRIMARYSOURCE_<COLLECTION>_ACCEPT_TERMS=1` would. It
    covers that collection only: an assertion about one publisher's files says nothing about another's."""
    grant(Terms(collection, collection))


def accepted(terms: Terms, environ: Mapping[str, str] | None = None) -> bool:
    """True when the owner's variable says yes, or the owner accepted in this process (`grant`). A value that is
    neither a yes nor a no is a `LibError`.

    The per-collection variable rules first, including a no, which vetoes. When it is unset or blank, the global
    `PRIMARYSOURCE_ACCEPT_TERMS` stands in for it, so one yes in the `.env` answers every gate; the global's own
    unrecognised value is an error too."""
    env = os.environ if environ is None else environ
    if terms.variable in _GRANTED:
        return True
    verdict = _check(_value(env, terms.variable), terms.variable)
    if verdict is not None:
        return verdict
    verdict = _check(_value(env, GLOBAL_VARIABLE), GLOBAL_VARIABLE)
    return verdict if verdict is not None else False


def refusal(terms: Terms, home: Path, what: str) -> TermsRefused:
    """The error for `what` being refused because the variable is not set to a yes."""
    where = f" (the publisher's terms are at {terms.url})" if terms.url else ""
    return TermsRefused(
        f"{what} is refused: {terms.variable} is not set to 1, true or yes. The {terms.collection} collection holds "
        f"{terms.publisher}'s files in {home}, and its owner must first accept the publisher's terms for them",
        f"read {terms.publisher}'s terms for those files{where}; if you accept them, set {terms.variable}=1, or add "
        f"{ACCEPT_FLAG} to this command for one run. The variable and the flag are your assertion, it is not checked "
        "against anything",
        terms,
    )


def require_accepted(terms: Terms, home: Path, what: str, environ: Mapping[str, str] | None = None) -> None:
    """Return if the variable says yes; else raise `refusal`."""
    if not accepted(terms, environ):
        raise refusal(terms, home, what)


def recorded(record: Mapping[str, Any]) -> dict[str, str]:
    """document id -> the UTC time its acknowledgement was first recorded, from an `install.json` record. A
    malformed entry counts as absent."""
    block = record.get(RECORD_KEY)
    documents = block.get("documents") if isinstance(block, dict) else None
    if not isinstance(documents, dict):
        return {}
    return {str(doc): str(when) for doc, when in documents.items() if isinstance(when, str) and when}


def record_acceptance(
    terms: Terms,
    record: dict[str, Any],
    docs: Iterable[str],
    environ: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> None:
    """Record, in `record`, that `docs` were imported with the variable set. Documents already recorded keep their
    first timestamp; the others get now (UTC). Refuses if the variable is not set, so nothing is recorded for an
    owner who did not assert."""
    if not accepted(terms, environ):
        raise LibError(f"{terms.variable} is not set to 1, true or yes", f"set {terms.variable}=1 and import again")
    stamp = (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    documents = recorded(record)
    for doc in docs:
        documents.setdefault(doc, stamp)
    record[RECORD_KEY] = {"variable": terms.variable, "documents": dict(sorted(documents.items()))}


def require_served(
    terms: Terms,
    record: Mapping[str, Any],
    docs: Iterable[str],
    home: Path,
    what: str,
    import_command: str,
    environ: Mapping[str, str] | None = None,
) -> None:
    """Serving `docs` needs the variable and a recorded acknowledgement for each. A document with none was indexed
    outside the gate: the error names it and the import that records one."""
    require_accepted(terms, home, what, environ)
    have = recorded(record)
    missing = sorted(d for d in docs if d not in have)
    if missing:
        raise LibError(
            f"{what} is refused: no terms acknowledgement is recorded for {', '.join(missing)} in {home}",
            f"the index was not built by the gated import; import the document again with {terms.variable} set",
            import_command,
        )


async def ask(ctx: Any, terms: Terms) -> bool:
    """Ask the owner, through the MCP client's elicitation, whether they accept the publisher's terms; `grant` them
    for this process on a yes. Optional by design: a client that does not support elicitation, a decline, a cancel
    or an error all answer False, so the variable stays the way to accept and nothing breaks without a prompt."""
    from pydantic import BaseModel, Field

    if accepted(terms):
        return True  # already accepted, by the variable or the global: nothing to ask

    class Accept(BaseModel):
        accept: bool = Field(
            default=False,
            description=f"Yes: I have read {terms.publisher}'s terms and accept them for this session",
        )

    where = f" (the terms are at {terms.url})" if terms.url else ""
    message = (
        f"The {terms.collection} collection holds {terms.publisher}'s files. Do you accept {terms.publisher}'s "
        f"terms for them{where}? Your answer is an assertion that is not checked, and lasts until the server stops; "
        f"set {terms.variable}=1 to accept for good."
    )
    try:
        result = await ctx.elicit(message, Accept)
    except Exception:  # noqa: BLE001 - a client without elicitation raises many types; none may break the tool
        return False
    if result.action == "accept" and getattr(result.data, "accept", False):
        grant(terms)
        return True
    return False


@dataclass(frozen=True, slots=True)
class FetchGate:
    """A collection whose publisher's terms withhold the right to redistribute its files, and whose own command
    line downloads them: those commands need the owner's variable, and nothing else does (reading what is already
    imported is not gated, so a copy fetched before the gate existed keeps working)."""

    publisher: str
    commands: frozenset[str]


FETCH_GATES: dict[str, FetchGate] = {
    "uefi": FetchGate("the UEFI Forum", frozenset({"fetch", "sync"})),
    "bluetooth": FetchGate("the Bluetooth SIG", frozenset({"catalogue", "fetch"})),
    "itur": FetchGate("the ITU", frozenset({"fetch"})),
    "openspecs": FetchGate("Microsoft", frozenset({"fetch", "sync"})),
}
_NO_REQUEST = frozenset({"-h", "--help", "--dry-run"})


def require_fetch(collection: str, argv: Iterable[str], home: Path, environ: Mapping[str, str] | None = None) -> None:
    """Refuse `primarysource <collection> <argv>` before any request when it downloads files of a gated collection
    and the owner's variable is not set to a yes. Other commands, help and a dry run pass."""
    gate = FETCH_GATES.get(collection)
    words = list(argv)
    if gate is None or not words or words[0] not in gate.commands or _NO_REQUEST & set(words):
        return
    require_accepted(Terms(collection, gate.publisher), home, f"{collection} {words[0]}", environ)

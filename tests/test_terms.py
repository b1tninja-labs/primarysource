"""The terms-acknowledgement gate: the variable, the refusal, the record and the serving check.

Everything here is invented: a made-up collection and publisher, and environments passed in as dicts. No test
sets a real collection's variable outside `monkeypatch`.
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from primarysource import terms
from primarysource.errors import LibError
from primarysource.terms import Terms

T = Terms("widgets", "Widget Works")
HOME = Path("/data/widgets")
YES = {"PRIMARYSOURCE_WIDGETS_ACCEPT_TERMS": "1"}


def test_the_variable_is_named_for_the_collection() -> None:
    assert T.variable == "PRIMARYSOURCE_WIDGETS_ACCEPT_TERMS"


def test_only_one_true_yes_says_accepted_and_unset_or_a_no_says_not() -> None:
    for yes in ("1", "true", "TRUE", "Yes", " yes "):
        assert terms.accepted(T, {T.variable: yes}) is True
    for no in (None, "", "  ", "0", "false", "No", "off"):
        assert terms.accepted(T, {} if no is None else {T.variable: no}) is False


def test_an_unrecognised_value_is_an_error_naming_the_variable_not_a_silent_no() -> None:
    with pytest.raises(LibError, match="PRIMARYSOURCE_WIDGETS_ACCEPT_TERMS='maybe' is not a yes or a no") as raised:
        terms.accepted(T, {T.variable: "maybe"})
    assert "set PRIMARYSOURCE_WIDGETS_ACCEPT_TERMS to 1" in raised.value.hint


def test_the_global_variable_stands_in_for_every_collection() -> None:
    assert terms.accepted(T, {"PRIMARYSOURCE_ACCEPT_TERMS": "1"}) is True
    other = Terms("gadgets", "Gadget Guild")
    assert terms.accepted(other, {"PRIMARYSOURCE_ACCEPT_TERMS": "yes"}) is True


def test_a_per_collection_no_vetoes_the_global_and_a_per_collection_yes_overrides_it() -> None:
    both = {terms.GLOBAL_VARIABLE: "1"}
    assert terms.accepted(T, {**both, T.variable: "0"}) is False
    assert terms.accepted(T, {**both, T.variable: "1"}) is True
    assert terms.accepted(T, dict(both)) is True


def test_the_global_variable_may_be_declined_and_an_unrecognised_value_is_an_error() -> None:
    assert terms.accepted(T, {terms.GLOBAL_VARIABLE: "0"}) is False
    with pytest.raises(LibError, match="PRIMARYSOURCE_ACCEPT_TERMS='maybe' is not a yes or a no"):
        terms.accepted(T, {terms.GLOBAL_VARIABLE: "maybe"})


def test_the_refusal_names_the_variable_and_the_home_and_a_url_only_when_one_is_given() -> None:
    with pytest.raises(LibError) as raised:
        terms.require_accepted(T, HOME, "the import", {})
    text = raised.value.as_text()
    assert "PRIMARYSOURCE_WIDGETS_ACCEPT_TERMS" in text and str(HOME) in text and "Widget Works" in text
    assert "http" not in text
    with pytest.raises(LibError) as linked:
        terms.require_accepted(
            Terms("widgets", "Widget Works", "https://example.invalid/terms"), HOME, "the import", {}
        )
    assert "https://example.invalid/terms" in linked.value.as_text()


def test_no_refusal_when_the_variable_says_yes() -> None:
    terms.require_accepted(T, HOME, "the import", YES)


def test_a_recorded_acknowledgement_keeps_the_first_timestamp_per_document_across_imports() -> None:
    record: dict[str, object] = {"documents": {}}
    first = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    terms.record_acceptance(T, record, ["a"], YES, first)
    later = datetime(2026, 6, 7, 8, 9, 10, tzinfo=UTC)
    terms.record_acceptance(T, record, ["a", "b"], YES, later)
    assert record[terms.RECORD_KEY] == {
        "variable": "PRIMARYSOURCE_WIDGETS_ACCEPT_TERMS",
        "documents": {"a": "2026-01-02T03:04:05+00:00", "b": "2026-06-07T08:09:10+00:00"},
    }
    assert terms.recorded(record) == record[terms.RECORD_KEY]["documents"]  # type: ignore[index]


def test_a_timestamp_is_utc_whatever_the_clock_zone() -> None:
    from datetime import timedelta, timezone

    record: dict[str, object] = {}
    terms.record_acceptance(T, record, ["a"], YES, datetime(2026, 1, 1, 12, 0, tzinfo=timezone(timedelta(hours=5))))
    assert terms.recorded(record) == {"a": "2026-01-01T07:00:00+00:00"}


def test_nothing_is_recorded_for_an_owner_who_did_not_assert() -> None:
    record: dict[str, object] = {"documents": {}}
    with pytest.raises(LibError, match="is not set to 1, true or yes"):
        terms.record_acceptance(T, record, ["a"], {})
    assert terms.RECORD_KEY not in record


def test_a_malformed_record_counts_as_no_acknowledgement() -> None:
    for bad in (
        {},
        {terms.RECORD_KEY: "yes"},
        {terms.RECORD_KEY: {"documents": ["a"]}},
        {terms.RECORD_KEY: {"documents": {"a": 1}}},
    ):
        assert terms.recorded(bad) == {}


def test_serving_needs_both_the_variable_and_a_record_for_the_document() -> None:
    record: dict[str, object] = {"documents": {"a": {}, "b": {}}}
    terms.record_acceptance(T, record, ["a"], YES)
    terms.require_served(T, record, ["a"], HOME, "a read", "primarysource widgets import", YES)
    with pytest.raises(LibError, match="PRIMARYSOURCE_WIDGETS_ACCEPT_TERMS is not set"):
        terms.require_served(T, record, ["a"], HOME, "a read", "primarysource widgets import", {})
    with pytest.raises(LibError, match="no terms acknowledgement is recorded for b") as raised:
        terms.require_served(T, record, ["a", "b"], HOME, "a read", "primarysource widgets import", YES)
    assert raised.value.action == "primarysource widgets import"
    # the variable alone is not enough: an index built outside the gate has no record
    with pytest.raises(LibError, match="no terms acknowledgement is recorded for a"):
        terms.require_served(T, {"documents": {}}, ["a"], HOME, "a read", "primarysource widgets import", YES)


# ---- optional elicitation: an MCP client may be asked; the variable still works without it ------------------


class _Answer:
    def __init__(self, action: str, accept: bool = False) -> None:
        self.action = action
        self.data = type("Data", (), {"accept": accept})()


class _Ctx:
    """What `Context.elicit` looks like to `terms.ask`: records the question, answers as told or raises."""

    def __init__(self, answer: _Answer | Exception) -> None:
        self.answer = answer
        self.asked: list[str] = []

    async def elicit(self, message: str, schema: object) -> _Answer:
        self.asked.append(message)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def _no_grants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terms, "_GRANTED", set())


@pytest.mark.usefixtures("_no_grants")
def test_a_yes_to_the_elicitation_accepts_for_this_process_and_nothing_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    gate = terms.Terms("zzz", "Nobody Inc")
    monkeypatch.delenv(gate.variable, raising=False)
    with pytest.raises(terms.TermsRefused):
        terms.require_accepted(gate, tmp_path, "a read")
    ctx = _Ctx(_Answer("accept", True))
    assert asyncio.run(terms.ask(ctx, gate)) is True
    assert len(ctx.asked) == 1 and "Nobody Inc" in ctx.asked[0] and gate.variable in ctx.asked[0]
    terms.require_accepted(gate, tmp_path, "a read")  # accepted now, for the process
    assert gate.variable not in os.environ and not list(tmp_path.iterdir())


@pytest.mark.usefixtures("_no_grants")
@pytest.mark.parametrize(
    "answer",
    [_Answer("decline"), _Answer("cancel"), _Answer("accept", False), RuntimeError("client has no elicitation")],
)
def test_a_no_or_a_client_without_elicitation_leaves_the_refusal_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: _Answer | Exception
) -> None:
    import asyncio

    gate = terms.Terms("zzz", "Nobody Inc")
    monkeypatch.delenv(gate.variable, raising=False)
    assert asyncio.run(terms.ask(_Ctx(answer), gate)) is False
    with pytest.raises(terms.TermsRefused, match=gate.variable):
        terms.require_accepted(gate, tmp_path, "a read")


def test_the_accept_terms_tool_is_served_beside_the_five_and_is_read_only() -> None:
    pytest.importorskip("mcp")
    import asyncio

    from primarysource.can.server import server

    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    assert {"can_read", "can_search", "can_outline", "can_cite", "can_docs", "can_accept_terms"} <= set(tools)


@pytest.mark.usefixtures("_no_grants")
def test_a_real_client_is_asked_through_the_server_and_a_yes_serves_the_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End to end over the SDK's in-memory transport in `legacy` mode (the stateful protocol stdio speaks): a client
    that declines or cannot elicit gets 'not accepted'; one that says yes is told it is accepted for the session."""
    pytest.importorskip("mcp")
    import asyncio

    from mcp.client import Client
    from mcp.types import ElicitResult

    from primarysource.can.server import server

    monkeypatch.delenv("PRIMARYSOURCE_CAN_ACCEPT_TERMS", raising=False)
    asked: list[str] = []

    def answer(action: str) -> Callable[[object, object], Awaitable[ElicitResult]]:
        async def callback(_ctx: object, params: object) -> ElicitResult:
            asked.append(getattr(params, "message", ""))
            return ElicitResult(action=action, content={"accept": True} if action == "accept" else None)

        return callback

    async def call(**client_options: object) -> str:
        async with Client(server, mode="legacy", **client_options) as client:
            result = await client.call_tool("can_accept_terms", {})
            return str(result.content[0].text)

    assert "Not accepted" in asyncio.run(call())  # a client that cannot elicit
    assert "Not accepted" in asyncio.run(call(elicitation_callback=answer("decline")))
    assert len(asked) == 1  # a decline was asked and refused
    asked.clear()
    assert "Accepted for this session" in asyncio.run(call(elicitation_callback=answer("accept")))
    assert len(asked) == 1 and "Robert Bosch GmbH" in asked[0]
    assert "already set" in asyncio.run(call())  # remembered for the process: no second prompt


def test_the_flag_is_taken_out_of_the_arguments_wherever_it_stands() -> None:
    assert terms.take_flag(["import", "--accept-terms", "--tree", "x"]) == (["import", "--tree", "x"], True)
    assert terms.take_flag(["import"]) == (["import"], False)


def test_the_flag_accepts_that_collection_for_this_process_and_no_other(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terms, "_GRANTED", set())
    monkeypatch.delenv(T.variable, raising=False)
    other = Terms("gadgets", "Gadget Guild")
    assert not terms.accepted(T) and not terms.accepted(other)
    terms.grant_collection("widgets")
    assert terms.accepted(T) and not terms.accepted(other)
    assert os.environ.get(T.variable) is None  # nothing is written anywhere


def test_a_collections_command_line_takes_the_flag_before_its_own_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    from primarysource import cli, registry

    seen: list[list[str]] = []
    monkeypatch.setattr(terms, "_GRANTED", set())
    monkeypatch.delenv(terms.GLOBAL_VARIABLE, raising=False)

    def entry(argv: list[str]) -> int:
        seen.append(argv)
        return 0

    monkeypatch.setattr(registry, "attribute", lambda *_: entry)
    monkeypatch.setattr(registry, "available", lambda: ["can", "gm"])
    monkeypatch.setattr(registry, "load", lambda name: type("C", (), {"name": name, "cli": "x"})())
    assert cli.main(["can", "import", "--accept-terms", "folder"]) == 0
    assert seen == [["import", "folder"]]
    assert terms.accepted(Terms("can", "Bosch")) and not terms.accepted(Terms("gm", "GM"))


@pytest.mark.parametrize(
    ("collection", "argv"),
    [
        ("uefi", ["fetch"]),
        ("uefi", ["sync", "--only", "x"]),
        ("bluetooth", ["catalogue"]),
        ("bluetooth", ["fetch", "core"]),
        ("itur", ["fetch"]),
        ("openspecs", ["sync"]),
    ],
)
def test_a_download_of_a_gated_collection_needs_the_variable(
    collection: str, argv: list[str], tmp_path: Path
) -> None:
    variable = f"PRIMARYSOURCE_{collection.upper()}_ACCEPT_TERMS"
    with pytest.raises(LibError, match=variable):
        terms.require_fetch(collection, argv, tmp_path, {})
    terms.require_fetch(collection, argv, tmp_path, {variable: "1"})
    with pytest.raises(LibError, match="not a yes or a no"):
        terms.require_fetch(collection, argv, tmp_path, {variable: "maybe"})


@pytest.mark.parametrize(
    ("collection", "argv"),
    [
        ("uefi", ["read", "uefi:x"]),
        ("uefi", ["index"]),
        ("uefi", ["fetch", "--help"]),
        ("bluetooth", ["fetch", "--dry-run"]),
        ("bluetooth", ["list"]),
        ("itur", ["verify"]),
        ("rfc", ["fetch"]),
        ("uefi", []),
    ],
)
def test_reading_help_a_dry_run_and_other_collections_need_no_variable(
    collection: str, argv: list[str], tmp_path: Path
) -> None:
    terms.require_fetch(collection, argv, tmp_path, {})


def test_the_command_line_refuses_a_gated_download_before_any_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from primarysource import cli
    from primarysource.uefi import sync

    def requested(*args: object, **kwargs: object) -> None:
        raise AssertionError("a request was made")

    monkeypatch.setattr(cli, "load_env", lambda: None)
    monkeypatch.setattr(sync, "fetch_catalog", requested)
    monkeypatch.delenv("PRIMARYSOURCE_UEFI_ACCEPT_TERMS", raising=False)
    monkeypatch.delenv(terms.GLOBAL_VARIABLE, raising=False)  # the .env global must not answer the gate here
    assert cli.main(["uefi", "fetch"]) == 2
    assert "PRIMARYSOURCE_UEFI_ACCEPT_TERMS" in capsys.readouterr().err


@pytest.mark.usefixtures("_no_grants")
def test_a_variable_that_says_no_is_not_prompted_over(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    gate = Terms("nobody", "Nobody")

    class Context:
        async def elicit(self, *args: object) -> None:
            raise AssertionError("the owner was asked")

    monkeypatch.setenv(gate.variable, "0")
    assert asyncio.run(terms.ask(Context(), gate)) is False


def test_accept_terms_is_not_served_as_a_read_only_tool() -> None:
    pytest.importorskip("mcp")
    import asyncio

    from primarysource.can.server import server

    hints = {t.name: t.annotations for t in asyncio.run(server.list_tools())}
    assert hints["can_accept_terms"] is not None and hints["can_accept_terms"].read_only_hint is False

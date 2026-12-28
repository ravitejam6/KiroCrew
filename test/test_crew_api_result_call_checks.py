"""Around the result call of a ``json_schema`` turn: who may still approve it, where its
confirm check runs, and what a Regenerate of the turn sends again."""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from aiohttp.test_utils import TestClient, TestServer
from chat_test_helpers import _make_app
from test_acp_tool_identity import _stub_state
from test_crew_api_responses_json_schema import (  # noqa: F401 -- a fixture among them
    FORMAT,
    _approval_turn,
    _call,
    _nobody_must_ask,
)

from kiro_crew.dashboard import chat_runner
from kiro_crew.dashboard import crew_api_structured_output as structured
from kiro_crew.dashboard import local_authorization as la
from kiro_crew.dashboard.chat_turn import tool_approval
from kiro_crew.dashboard.chat_utils import TEXT_INJECTED_META_KEY
from kiro_crew.permission_floor import ApprovalWithdrawn

FORMAT_READ = structured.parse_format(FORMAT)


class _Withdrawing:
    """A transport that reads *withdraw_if* last, as the ACP client does."""

    def __init__(self) -> None:
        self.approved: list[str] = []

    async def approve_tool(self, request_id: str, *, withdraw_if: Any = None) -> bool:
        if withdraw_if is not None and withdraw_if():
            raise ApprovalWithdrawn
        self.approved.append(request_id)
        return True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("grant", "stopped", "answer", "rows"),
    [
        ("grt_1", True, "", ["auto_approved", "auto_approve_declined"]),
        ("grt_1", False, "approved", ["auto_approved"]),
        ("", True, "approved", ["auto_approved"]),  # the owner's own turn has no grant
    ],
)
async def test_a_grant_stopped_before_the_approval_takes_it_back(
    _nobody_must_ask, monkeypatch, grant, stopped, answer, rows  # noqa: F811
) -> None:
    written: list[str] = []

    def _log(*_args: Any, outcome: str, **_kwargs: Any) -> None:
        written.append(outcome)

    monkeypatch.setattr("kiro_crew.sel.sel", lambda: SimpleNamespace(log_tool_invocation=_log))
    asked: list[str] = []
    store = SimpleNamespace(stopped_in_memory=lambda grant_id: asked.append(grant_id) or stopped)
    monkeypatch.setattr(la, "gateway_local_authorization", lambda: store)
    turn, _client = _approval_turn(result=False)
    structured.attach(turn.slot, FORMAT_READ, grant)
    turn.client = _Withdrawing()
    assert await structured.approve_result_call(turn, _call(), False, {}) == answer
    assert turn.client.approved == (["req-1"] if answer else [])
    assert written == rows
    assert asked == ([grant] if grant else [])


@pytest.mark.asyncio
async def test_a_transport_that_cannot_take_it_back_leaves_a_grants_call_to_the_owner(
    _nobody_must_ask,  # noqa: F811
) -> None:
    turn, client = _approval_turn(result=False)
    structured.attach(turn.slot, FORMAT_READ, "grt_1")
    turn.client = client
    assert await structured.approve_result_call(turn, _call(), False, {}) == ""
    assert client.approved == []


@pytest.mark.asyncio
@pytest.mark.parametrize("who", ["result call", "own child", "approve for me"])
async def test_the_confirm_check_runs_off_the_loop(
    _nobody_must_ask, monkeypatch, who  # noqa: F811
) -> None:
    """It reads the config files on every call after a degraded config load."""
    from kiro_crew.agent_sdk import kas_approve_for_me
    from kiro_crew.dashboard import approve_for_me

    threads: list[int] = []

    def _confirms(*_args: Any) -> bool:
        threads.append(threading.get_ident())
        return False

    monkeypatch.setattr(chat_runner, "_operator_confirms_call", _confirms)
    if who == "result call":
        turn, client = _approval_turn()
        turn.client = client
        assert await structured.approve_result_call(turn, _call(), False, {}) == "approved"
    elif who == "own child":
        names = tool_approval._conductor_own_child_call.__globals__
        monkeypatch.setitem(names, "_targets_own_child", lambda *_args: True)
        monkeypatch.setitem(names, "_conductor_own_child_verbs_enabled", lambda: True)
        slot = SimpleNamespace(agent="kirocrew-conductor")
        allowed = tool_approval._conductor_own_child_call(None, slot, _call())
        assert (await allowed if asyncio.iscoroutine(allowed) else allowed) is True
    else:
        monkeypatch.setattr(kas_approve_for_me, "engine_supported", lambda: True)
        monkeypatch.setattr(approve_for_me, "owner_allows", lambda *_args: True)
        allowed = tool_approval._approve_for_me_allows(None, "dashboard:1", _call())
        assert (await allowed if asyncio.iscoroutine(allowed) else allowed) is True
    assert len(threads) == 1
    assert threads[0] != threading.get_ident()


async def _regenerate(tmp_path, content: str, *, injected: bool = True) -> tuple[int, Any, list]:
    """``(status, answer, prompts)`` of a Regenerate of the reply to a row of *content*."""
    state = _stub_state(tmp_path)
    slot = state.get_or_create_slot("resp-1")
    slot._titled = True
    slot.append(
        "user", content, "msg msg-u", meta={TEXT_INJECTED_META_KEY: True} if injected else None
    )
    slot.append("assistant", "Done.", "msg msg-a")
    prompts: list[str] = []

    async def _ran(_state: Any, _slot: Any, prompt: str, **_kwargs: Any) -> None:
        prompts.append(prompt)

    with patch("kiro_crew.dashboard.chat_regenerate._run_chat", _ran):
        async with TestClient(TestServer(_make_app(state))) as client:
            response = await client.post("/api/chat/slots/resp-1/regenerate")
            answer = await response.json()
            if slot.task is not None:
                await slot.task
    return response.status, answer, prompts


@pytest.mark.asyncio
async def test_a_regenerate_sends_the_request_without_the_line_that_names_the_tool(
    tmp_path,
) -> None:
    line = "\n\n" + structured.instruction(FORMAT_READ)
    status, answer, prompts = await _regenerate(tmp_path, "Review this change." + line)
    assert status == 200, answer
    assert prompts == ["Review this change."]


@pytest.mark.asyncio
async def test_a_typed_message_that_quotes_the_line_is_sent_as_it_is(tmp_path) -> None:
    typed = "What does this mean?\n\n" + structured.instruction(FORMAT_READ)
    status, answer, prompts = await _regenerate(tmp_path, typed, injected=False)
    assert status == 200, answer
    assert prompts == [typed]


@pytest.mark.asyncio
async def test_the_reply_to_the_second_attempt_is_not_regenerated(tmp_path) -> None:
    status, answer, prompts = await _regenerate(tmp_path, structured.NUDGE)
    assert (status, answer["code"]) == (400, "automated_turn_reply")
    assert prompts == []

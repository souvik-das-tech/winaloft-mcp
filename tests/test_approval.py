"""Asking first: which actions need the user's yes, and what happens after each answer."""

import asyncio
import math
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastmcp.exceptions import ToolError

from winaloft_mcp.desktop import approval
from winaloft_mcp.desktop.approval import DELETE, PAY, SEND
from winaloft_mcp.desktop.control import ControlCoordinator
from winaloft_mcp.tools.approval_gate import ApprovalGate


@pytest.mark.parametrize(
    "name,kind,effect",
    [
        ("Pay now", "Button", PAY),
        ("Place order", "Button", PAY),
        ("Send", "Button", SEND),
        ("Publish", "ButtonControl", SEND),
        ("Delete", "MenuItem", DELETE),
        ("পাঠান", "Button", SEND),
        ("মুছে ফেলুন", "Button", DELETE),
        ("删除", "Button", DELETE),
        ("Löschen", "Button", DELETE),
        ("Delete", "Hyperlink", DELETE),
        ("Save", "Button", None),
        ("Cancel", "Button", None),
        ("Don't delete", "Button", None),
        ("Format painter", "Button", None),
        ("Remove formatting", "Button", None),
        ("Payments report", "Button", None),
        ("Pay your bill", "ListItem", None),
        ("How to delete a branch in Git", "Hyperlink", None),
        ("", "Button", None),
    ],
)
def test_buttons_are_judged_by_their_name(name, kind, effect):
    assert approval.effect_of_press(name, kind) == effect


@pytest.mark.parametrize(
    "keys,process,title,effect",
    [
        ("enter", "WhatsApp.exe", "Ann", SEND),
        ("ctrl+enter", "chrome.exe", "Inbox - Gmail - Google Chrome", SEND),
        ("enter", "chrome.exe", "News - Google Chrome", None),
        ("delete", "explorer.exe", "Documents", DELETE),
        ("delete", "notepad.exe", "Untitled", None),
        ("ctrl+c", "WhatsApp.exe", "Ann", None),
    ],
)
def test_keys_are_judged_by_the_app(keys, process, title, effect):
    assert approval.effect_of_keys(keys, process, title) == effect


@pytest.mark.parametrize(
    "command,effect",
    [
        ("Remove-Item C:/a", DELETE),
        ("cd x; rm -r y", DELETE),
        ("git push", DELETE),
        ("Get-Date -Format yyyy", None),
        ("Get-ChildItem | Format-Table", None),
    ],
)
def test_commands_that_remove_something(command, effect):
    assert approval.effect_of_command(command) == effect


@pytest.mark.parametrize(
    "value,expected", [("", "risky"), ("ALWAYS", "always"), ("never", "never"), ("off", "risky")]
)
def test_a_wrong_setting_does_not_turn_asking_off(monkeypatch, value, expected):
    monkeypatch.setenv(approval.ENV, value)
    assert approval.mode() == expected


@pytest.mark.parametrize(
    "code,expected", [(10, "allow"), (11, "deny"), (12, "timeout"), (0, "error"), (1, "error")]
)
def test_only_the_allow_button_means_yes(monkeypatch, code, expected):
    process = Mock(returncode=code)
    monkeypatch.setattr(approval.subprocess, "Popen", Mock(return_value=process))
    assert approval.ask(approval.Question("Press")) == expected
    assert not approval.pending()


def test_hidden_characters_are_shown():
    assert approval._visible("a\u202eb") == "a<U+202E>b"


def _gate(monkeypatch, answer, targets, setting="risky"):
    monkeypatch.setenv(approval.ENV, setting)
    desktop = Mock()
    desktop.describe_target.side_effect = [
        {"name": name, "control_type": "Button", "title": "Shop", "process": "shop.exe"}
        for name in targets
    ]
    ask = Mock(return_value=answer)
    gate = ApprovalGate(SimpleNamespace(enabled=False), lambda: desktop, ask)
    return gate, ask, AsyncMock(return_value="done")


def _call(gate, call_next, name="BackgroundClick", **arguments):
    context = SimpleNamespace(message=SimpleNamespace(name=name, arguments=arguments))
    return asyncio.run(gate.on_call_tool(context, call_next))


def test_a_harmless_button_is_pressed_without_asking(monkeypatch):
    gate, ask, call_next = _gate(monkeypatch, "deny", ["Save"])
    assert _call(gate, call_next, name="BackgroundClick") == "done"
    ask.assert_not_called()


def test_allow_lets_the_call_through(monkeypatch):
    gate, ask, call_next = _gate(monkeypatch, "allow", ["Send", "Send"])
    assert _call(gate, call_next) == "done"
    ask.assert_called_once()


@pytest.mark.parametrize("answer", ["deny", "timeout", "error"])
def test_anything_else_stops_it(monkeypatch, answer):
    gate, _, call_next = _gate(monkeypatch, answer, ["Send", "Send"])
    with pytest.raises(ToolError):
        _call(gate, call_next)
    call_next.assert_not_called()


@pytest.mark.parametrize("later", ["Delete", "Save"])
def test_another_target_after_the_answer_stops_it(monkeypatch, later):
    gate, _, call_next = _gate(monkeypatch, "allow", ["Send", later])
    with pytest.raises(ToolError, match="screen changed"):
        _call(gate, call_next)
    call_next.assert_not_called()


def test_no_other_action_runs_while_a_question_is_open(monkeypatch):
    gate, _, call_next = _gate(monkeypatch, "allow", ["Save"])
    monkeypatch.setattr(approval, "pending", lambda: True)
    with pytest.raises(ToolError, match="being asked"):
        _call(gate, call_next)
    call_next.assert_not_called()


def test_never_and_always(monkeypatch):
    gate, ask, call_next = _gate(monkeypatch, "deny", ["Send"], "never")
    assert _call(gate, call_next) == "done"
    ask.assert_not_called()
    gate, ask, call_next = _gate(monkeypatch, "deny", ["Save"], "always")
    with pytest.raises(ToolError):
        _call(gate, call_next)
    ask.assert_called_once()


@pytest.mark.parametrize("name", ["FileSystem", "Registry"])
def test_deleting_is_asked_and_reading_is_not(monkeypatch, name):
    gate, ask, call_next = _gate(monkeypatch, "deny", [])
    assert _call(gate, call_next, name, mode="list", path="x") == "done"
    with pytest.raises(ToolError):
        _call(gate, call_next, name, mode="delete", path="x")
    ask.assert_called_once()


def test_a_button_that_changed_during_the_press_is_noticed():
    def check(approved, name):
        gated = approval.gated.set(True)
        token = approval.approved_target.set(approved)
        try:
            return approval.changed_since(name, "Button")
        finally:
            approval.approved_target.reset(token)
            approval.gated.reset(gated)

    assert check(None, "Delete")
    assert check("Send", "Delete")
    assert not check("send", "Send")
    assert not check(None, "Save")
    assert not approval.changed_since("Delete", "Button")  # Not called through the gate.


def _coordinator(state):
    owner = ControlCoordinator()
    owner._state = state
    owner.release = Mock()
    owner._notify = Mock()
    return owner


def test_moving_the_mouse_to_the_answer_is_not_a_takeover():
    owner = _coordinator("ready")
    before = owner.open_question()
    assert before == "ready" and owner._input_floor == math.inf
    owner.close_question("allow", before, grant=True)
    assert owner._state == "ready" and owner._consented
    assert owner._input_floor < math.inf


def test_a_no_does_not_give_the_desktop_away():
    owner = _coordinator("user")
    owner.close_question("deny", owner.open_question(), grant=True)
    assert owner._state == "user" and not owner._consented

"""Workflow: what can be saved, how it is run, and what a demonstration becomes."""

import asyncio
import json

import pytest
from fastmcp import Client, FastMCP

from winaloft_mcp.desktop import approval
from winaloft_mcp.tools import workflow as tool
from winaloft_mcp.tools.control_policy import requires_control
from winaloft_mcp.workflow import WorkflowStore, fill, inputs_of
from winaloft_mcp.workflow import recorder as rec
from winaloft_mcp.workflow.store import MAX_STEPS, WorkflowError, check_steps, slug

CLICK = {"tool": "BackgroundClick", "args": {"name": "Save", "window_name": "Notepad"}}
TYPE = {
    "tool": "BackgroundType",
    "args": {"name": "Subject", "window_name": "Mail", "text": "{{subject}}", "clear": True},
}


@pytest.mark.parametrize("name,saved", [("Send Report", "send-report"), ("a_b", "a-b")])
def test_names_become_file_names(name, saved):
    assert slug(name) == saved


@pytest.mark.parametrize("name", ["", "../x", "a/b", "c:x", "con", "x" * 49, "রিপোর্ট"])
def test_names_that_are_no_file_names_are_refused(name):
    with pytest.raises(WorkflowError):
        slug(name)


@pytest.mark.parametrize(
    "steps",
    [
        [],
        "not json",
        [CLICK] * (MAX_STEPS + 1),
        [{"tool": "PowerShell", "args": {"command": "x"}}],
        [{"tool": "Workflow", "args": {"mode": "run", "name": "x"}}],
        [{"tool": "BackgroundClick", "args": {"name": "Save"}}],
        [{"tool": "BackgroundClick", "args": {**CLICK["args"], "label": 3}}],
        [{"tool": "App", "args": {"mode": "launch_executable", "name": "x"}}],
        [{"tool": "Wait", "args": {"duration": [1]}}],
        [{**CLICK, "note": "x"}],
    ],
)
def test_wrong_steps_are_refused(steps):
    with pytest.raises(WorkflowError):
        check_steps(steps)


def test_inputs_are_filled_in_once():
    steps = [TYPE, CLICK]
    assert inputs_of(steps) == ["subject"]
    assert fill(steps, {"subject": "{{other}}"})[0]["args"]["text"] == "{{other}}"
    assert TYPE["args"]["text"] == "{{subject}}"


@pytest.mark.parametrize("inputs", [{}, {"subject": "a", "body": "b"}])
def test_inputs_must_fit(inputs):
    with pytest.raises(WorkflowError):
        fill([TYPE], inputs)


def test_a_workflow_survives_the_disk(tmp_path):
    store = WorkflowStore(tmp_path / "new")
    assert store.names() == []
    assert store.save("Mein Bericht", [TYPE], "Für Ann") == "mein-bericht"
    assert store.load("mein-bericht") == {"description": "Für Ann", "steps": [TYPE]}
    with pytest.raises(WorkflowError, match="exists already"):
        store.save("mein-bericht", [CLICK])
    store.save("mein-bericht", [CLICK], overwrite=True)
    assert store.delete("mein-bericht") == "mein-bericht"
    assert store.names() == []


def test_an_edited_file_is_checked_again(tmp_path):
    steps = [{"tool": "PowerShell", "args": {"command": "x"}}]
    (tmp_path / "bad.json").write_text(json.dumps({"steps": steps}), "utf-8")
    with pytest.raises(WorkflowError):
        WorkflowStore(tmp_path).load("bad")


class _Server:
    """The Workflow tool beside fake step tools."""

    def __init__(self, tmp_path, monkeypatch, press):
        monkeypatch.setenv("WINALOFT_MCP_WORKFLOWS", str(tmp_path))
        monkeypatch.setattr(tool, "_PAUSE_SECONDS", 0)
        self.mcp = FastMCP("test")
        tool.register(self.mcp, get_desktop=lambda: None, get_analytics=lambda: None)
        self.mcp.tool(press, name="BackgroundClick")

    def call(self, **arguments):
        async def run():
            async with Client(self.mcp) as client:
                result = await client.call_tool("Workflow", arguments, raise_on_error=False)
                return result.is_error, result.content[0].text

        return asyncio.run(run())


def test_a_run_stops_at_the_first_failure(tmp_path, monkeypatch):
    pressed = []

    def press(name: str, window_name: str) -> str:
        pressed.append(name)
        if name == "Bad":
            raise ValueError("it broke")
        return f"Pressed {name}"

    server = _Server(tmp_path, monkeypatch, press)
    names = ["Save", "Bad", "Never"]
    steps = [
        {"tool": "BackgroundClick", "args": {"name": name, "window_name": "x"}} for name in names
    ]
    assert not server.call(mode="save", name="job", steps=steps)[0]
    failed, text = server.call(mode="run", name="job")
    assert failed and "step 2 of 3" in text and "Pressed Save" in text
    assert pressed == ["Save", "Bad"]


def test_a_step_waits_for_its_window(tmp_path, monkeypatch):
    tries = []

    def press(name: str, window_name: str) -> str:
        tries.append(name)
        if len(tries) == 1:
            raise ValueError("No open window has 'x' in its title.")
        return "Pressed"

    server = _Server(tmp_path, monkeypatch, press)
    server.call(mode="save", name="job", steps=[CLICK])
    assert not server.call(mode="run", name="job")[0]
    assert len(tries) == 2


def test_recording_needs_a_yes(tmp_path, monkeypatch):
    server = _Server(tmp_path, monkeypatch, lambda name, window_name: "")
    monkeypatch.setattr(approval, "ask", lambda question: "timeout")
    started = []
    monkeypatch.setattr(rec.recorder, "start", lambda: started.append(1))
    assert server.call(mode="record_start")[0]
    assert started == []


@pytest.mark.parametrize("policy", ["relaxed", "balanced", "strict"])
def test_the_steps_need_control_not_the_workflow(policy):
    assert requires_control(policy, "Workflow", {"mode": "run"}) is False


@pytest.mark.parametrize(
    "title,lasting",
    [
        ("Offer for Ann - Gmail - Google Chrome", "Gmail - Google Chrome"),
        ("(3) WhatsApp - Google Chrome", "WhatsApp - Google Chrome"),
        ("letter.txt - Notepad", "Notepad"),
        ("Calculator", "Calculator"),
    ],
)
def test_the_changing_part_of_a_title_is_left_out(title, lasting):
    assert rec.lasting_title(title) == lasting


def test_input_names_are_different():
    used: set[str] = set()
    names = [rec.input_name(box, used) for box in ("Your name", "Your name", "?!")]
    assert names == ["your_name", "your_name_2", "text"]


def test_a_demonstration_becomes_steps_without_the_text():
    draft = rec.Draft()
    draft.typed("Subject", "Mail", enter=False, secret=False)
    draft.typed("Password", "Mail", enter=True, secret=True)
    draft.click("Save", "button", "a.txt - Notepad")
    draft.click("", "image", "Paint")
    draft.click("Start", "button", "", shell=True)
    assert check_steps(draft.steps) == [TYPE, CLICK]
    assert len(draft.notes) == 3 and "password" in draft.notes[0]


def test_enter_is_kept_as_a_part_of_typing():
    draft = rec.Draft()
    draft.typed("Message", "Chat", enter=True, secret=False)
    assert draft.steps[0]["args"]["press_enter"] is True

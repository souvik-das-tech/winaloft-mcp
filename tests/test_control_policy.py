"""Policy behavior at the MCP boundary, without hooks or physical input."""

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from winaloft_mcp.desktop.control import ControlCoordinator
from winaloft_mcp.desktop.control_context import current_background_pass
from winaloft_mcp.tools import register_all
from winaloft_mcp.tools.control_notifications import ControlNotifier, ControlToolGate
from winaloft_mcp.tools.control_policy import CLASSIFIED_TOOLS, MODES, requires_control


@pytest.mark.parametrize("policy", ["relaxed", "balanced", "strict"])
@pytest.mark.parametrize(
    "name,args,category",
    [
        (name, {}, "direct")
        for name in ("Click", "Type", "Scroll", "Move", "Shortcut", "MultiSelect", "MultiEdit")
    ]
    + [(name, {}, "possible") for name in ("PowerShell", "Notification", "BackgroundClick", "BackgroundType")]
    + [
        (name, {}, "other")
        for name in (
            "FileSystem",
            "Registry",
            "Snapshot",
            "Screenshot",
            "Scrape",
            "Wait",
            "WaitFor",
            "DisplayInventory",
            "ShowNumbers",
        )
    ]
    + [
        ("App", {}, "possible"),
        ("App", {"mode": "launch"}, "possible"),
        ("App", {"mode": "launch_executable"}, "possible"),
        ("App", {"mode": "switch"}, "direct"),
        ("App", {"mode": "resize"}, "direct"),
    ]
    + [
        ("Process", {"mode": "list"}, "other"),
        ("Process", {"mode": "kill"}, "possible"),
        ("Clipboard", {"mode": "get"}, "other"),
        ("Clipboard", {"mode": "set"}, "possible"),
    ],
)
def test_operation_matrix(policy, name, args, category):
    expected = (
        category == "direct"
        or policy == "strict"
        or (policy == "balanced" and category == "possible")
    )
    assert requires_control(policy, name, args) is expected


@pytest.mark.parametrize("policy", ["relaxed", "balanced", "strict"])
def test_unknown_and_status(policy):
    assert requires_control(policy, "NewTool")
    for tool in MODES:
        for mode in ("new-mode", None, [], {}):
            assert requires_control(policy, tool, {"mode": mode})
    assert not requires_control(policy, "ControlStatus")


@pytest.mark.asyncio
async def test_registration_and_mode_coverage():
    mcp = FastMCP("policy-coverage")
    register_all(mcp, get_desktop=lambda: None, get_analytics=lambda: None)
    async with Client(mcp) as client:
        tools = await client.list_tools()
    assert {tool.name for tool in tools} == CLASSIFIED_TOOLS
    for tool in tools:
        if tool.name in MODES:
            schema = tool.input_schema if hasattr(tool, "input_schema") else tool.inputSchema
            assert set(schema["properties"]["mode"]["enum"]) == set(MODES[tool.name])


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["user", "unavailable"])
@pytest.mark.parametrize("policy", ["relaxed", "balanced", "strict"])
async def test_live_mcp_gate_decisions(policy, state):
    owner = ControlCoordinator()
    owner.policy = policy
    owner._state = state
    owner._last_user = time.monotonic()
    mcp = FastMCP("policy-gate")
    mcp.add_middleware(ControlToolGate(owner, ControlNotifier(owner)))
    effects = []
    for name in ("PowerShell", "Wait", "Click", "Clipboard"):

        def probe(mode: str = "get", _name=name):
            effects.append(_name)
            return "executed"

        mcp.tool(name=name)(probe)
    async with Client(mcp) as client:
        for name, arguments, expected in (
            ("PowerShell", {}, policy != "relaxed"),
            ("Wait", {}, policy == "strict"),
            ("Click", {}, True),
            ("Clipboard", {"mode": "get"}, policy == "strict"),
            ("Clipboard", {"mode": "set"}, policy != "relaxed"),
        ):
            count = len(effects)
            result = await client.call_tool(name, arguments, raise_on_error=False)
            assert result.is_error is expected
            assert len(effects) == count + (not expected)


def context(name):
    return SimpleNamespace(message=SimpleNamespace(name=name, arguments={}))


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", ["success", "error", "cancel"])
async def test_background_does_not_take_lock_or_lease(ending):
    owner = ControlCoordinator()  # Default policy is A; no hooks installed.
    owner.begin_call = Mock(side_effect=AssertionError("background acquired lease"))
    owner.end_call = Mock(side_effect=AssertionError("background extended lease"))
    gate = ControlToolGate(owner, SimpleNamespace(remember=lambda _: None))
    entered, release = asyncio.Event(), asyncio.Event()

    async def background(_):
        entered.set()
        await release.wait()
        if ending == "error":
            raise RuntimeError("background failed")
        return "done"

    # A held desktop lock must not delay this background request.
    await gate._call_lock.acquire()
    task = asyncio.create_task(gate.on_call_tool(context("PowerShell"), background))
    try:
        await asyncio.wait_for(entered.wait(), 2)
        result = await asyncio.wait_for(
            gate.on_call_tool(context("Wait"), lambda _: asyncio.sleep(0, result="query")), 2
        )
        assert result == "query"
        gate._call_lock.release()
        # The long-running background operation must not hold the lock either.
        await asyncio.wait_for(gate._call_lock.acquire(), 2)
        gate._call_lock.release()
        if ending == "cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            release.set()
            if ending == "error":
                with pytest.raises(RuntimeError, match="background failed"):
                    await task
            else:
                assert await task == "done"
        owner.begin_call.assert_not_called()
        owner.end_call.assert_not_called()
    finally:
        release.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if gate._call_lock.locked():
            gate._call_lock.release()


@pytest.mark.asyncio
async def test_protected_call_can_run_while_background_is_running():
    owner = ControlCoordinator()
    owner.status = Mock(return_value={"state": "ready"})
    owner.begin_call = Mock(return_value=7)
    owner.checkpoint = Mock()
    owner.end_call = Mock()
    gate = ControlToolGate(owner, SimpleNamespace(remember=lambda _: None))
    entered, release = asyncio.Event(), asyncio.Event()

    async def background(_):
        entered.set()
        await release.wait()

    task = asyncio.create_task(gate.on_call_tool(context("PowerShell"), background))
    try:
        await asyncio.wait_for(entered.wait(), 2)
        assert (
            await asyncio.wait_for(
                gate.on_call_tool(context("Click"), lambda _: asyncio.sleep(0, result="clicked")), 2
            )
            == "clicked"
        )
        owner.begin_call.assert_called_once_with("Click")
        owner.end_call.assert_called_once_with(7)
        assert not task.done()
    finally:
        release.set()
        await asyncio.wait_for(task, 2)


def leased_owner(state="ready", policy="relaxed", declined=False):
    owner = ControlCoordinator()
    owner.policy = policy
    owner._declined = declined
    owner.status = Mock(return_value={"state": state})
    owner.consent_countdown_seconds = 0
    owner.begin_call = Mock(return_value=7)
    owner.checkpoint = Mock()
    owner.end_call = Mock()
    return owner


async def passes_of(owner, name="Click", *, needs_foreground=False):
    """Call a tool through the gate. Returns, for each run, whether it was a background pass."""
    gate = ControlToolGate(owner, SimpleNamespace(remember=lambda _: None))
    passes = []

    async def tool(_):
        background_pass = current_background_pass.get()
        passes.append(background_pass is not None)
        if background_pass is not None and needs_foreground:
            background_pass.needs_foreground = True
        return "done"

    assert await gate.on_call_tool(context(name), tool) == "done"
    assert current_background_pass.get() is None
    return passes


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["Click", "Type", "Scroll"])
@pytest.mark.parametrize("state", ["ready", "user"])
async def test_input_that_works_in_the_background_takes_no_lease(monkeypatch, name, state):
    monkeypatch.delenv("WINALOFT_MCP_REAL_MOUSE")
    owner = leased_owner(state)
    assert await passes_of(owner, name) == [True]
    owner.begin_call.assert_not_called()


@pytest.mark.asyncio
async def test_the_lease_is_the_fallback(monkeypatch):
    monkeypatch.delenv("WINALOFT_MCP_REAL_MOUSE")
    owner = leased_owner()
    assert await passes_of(owner, needs_foreground=True) == [True, False]
    owner.begin_call.assert_called_once_with("Click")
    owner.end_call.assert_called_once_with(7)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "how"),
    [
        ("Click", {"state": "ai"}),
        ("Click", {"policy": "balanced"}),
        ("Click", {"policy": "strict"}),
        ("Shortcut", {}),
        ("Move", {}),
    ],
)
async def test_no_background_try(monkeypatch, name, how):
    monkeypatch.delenv("WINALOFT_MCP_REAL_MOUSE")
    owner = leased_owner(**how)
    assert await passes_of(owner, name) == [False]
    owner.begin_call.assert_called_once_with(name)


@pytest.mark.asyncio
async def test_a_no_from_the_user_covers_the_background_try(monkeypatch):
    monkeypatch.delenv("WINALOFT_MCP_REAL_MOUSE")
    with pytest.raises(ToolError, match="USER_CONTROL"):
        await passes_of(leased_owner("user", declined=True))


@pytest.mark.asyncio
async def test_a_failed_background_try_is_not_repeated(monkeypatch):
    monkeypatch.delenv("WINALOFT_MCP_REAL_MOUSE")
    owner = leased_owner()
    gate = ControlToolGate(owner, SimpleNamespace(remember=lambda _: None))
    tool = Mock(side_effect=ToolError("Check the screen."))
    with pytest.raises(ToolError, match="Check the screen"):
        await gate.on_call_tool(context("Click"), tool)
    tool.assert_called_once()
    owner.begin_call.assert_not_called()

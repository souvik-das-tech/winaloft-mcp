"""What the app's own pointer may press, and what it leaves to the mouse."""

import asyncio
from types import SimpleNamespace

import pytest
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from winaloft_mcp.desktop import background_press as bp
from winaloft_mcp.desktop import control_context, quiet
from winaloft_mcp.tools import input as input_tools
from winaloft_mcp.uia.enums import ControlType, PropertyId


def element(control_type, height=30, children=(), **on):
    have = {int(getattr(PropertyId, name)) for name in on}
    return SimpleNamespace(
        CachedControlType=control_type,
        CachedName="",
        CachedIsOffscreen=False,
        CachedBoundingRectangle=SimpleNamespace(left=0, top=0, right=200, bottom=height),
        GetCachedPropertyValue=lambda key: True if key in have else None,
        children=children,
    )


INVOKE = {"IsInvokePatternAvailableProperty": True}


def finder(kind, monkeypatch, front=True):
    made = object.__new__(kind)
    made.window = 7
    monkeypatch.setattr(quiet, "_in_front", lambda window: front)
    made._check_time = lambda: None
    made._children = lambda parent: parent.children
    made._outside_parent = lambda x, y, name: None
    return made


def test_a_video_or_card_is_not_a_button(monkeypatch):
    click = finder(quiet.ClickFinder, monkeypatch)
    assert click.action(element(ControlType.GroupControl, 30, **INVOKE))
    assert click.action(element(ControlType.GroupControl, 400, **INVOKE)) is None


def test_a_slider_in_a_button_is_left_to_the_mouse(monkeypatch):
    click = finder(quiet.ClickFinder, monkeypatch)
    slider = element(ControlType.SliderControl)
    click.root = element(
        ControlType.WindowControl,
        children=[element(ControlType.GroupControl, 60, [slider], **INVOKE)],
    )
    with pytest.raises(bp.PressError) as error:
        click.at_point(5, 5, "")
    assert not error.value.touched


def test_a_text_box_takes_the_cursor_only_in_the_window_in_front(monkeypatch):
    box = element(ControlType.EditControl)
    assert finder(quiet.ClickFinder, monkeypatch).action(box) == quiet._FOCUS
    assert finder(quiet.ClickFinder, monkeypatch, front=False).action(box) is None


def test_a_double_click_opens_items_only(monkeypatch):
    opens = finder(quiet.OpenFinder, monkeypatch)
    assert opens.action(element(ControlType.ListItemControl, **INVOKE)) == bp._INVOKE
    assert opens.action(element(ControlType.ButtonControl, **INVOKE)) is None


@pytest.mark.parametrize(("error", "touched"), [(bp.NotStarted, False), (bp.PressError, True)])
def test_a_failure_tells_whether_the_app_was_asked(monkeypatch, error, touched):
    current = element(ControlType.ButtonControl)
    current.CachedIsEnabled = True
    current.CachedLocalizedControlType = "button"
    current.BuildUpdatedCache = lambda cache: current

    def fail(*_):
        raise error("broken")

    fake = SimpleNamespace(
        cache=None, at_point=lambda *_: current, action=lambda _: "invoke", press=fail
    )
    with pytest.raises(bp.PressError) as raised:
        bp.press(bp.Target(7, point=(1, 2)), open_window=lambda *_: fake)
    assert raised.value.touched is touched


class FakeDesktop:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    def __getattr__(self, name):
        def call(*args, **options):
            self.calls.append(name)
            if name.startswith("quiet_") and self.error:
                raise self.error
            return "Done quietly." if name.startswith("quiet_") else ""

        return call


def use(monkeypatch, desktop, tool, **arguments):
    monkeypatch.delenv("WINALOFT_MCP_REAL_MOUSE", raising=False)
    mcp = FastMCP("t")
    input_tools.register(mcp, get_desktop=lambda: desktop, get_analytics=lambda: None)
    return asyncio.run(mcp.call_tool(tool, arguments)).content[0].text


CALLS = [
    ("Click", {"loc": [5, 6]}, "click"),
    ("Click", {"loc": [5, 6], "clicks": 2}, "click"),
    ("Type", {"loc": [5, 6], "text": "hi"}, "type"),
    ("Scroll", {"loc": [5, 6], "direction": "up"}, "scroll"),
]


@pytest.mark.parametrize(("tool", "arguments", "name"), CALLS)
def test_the_mouse_is_the_second_choice(monkeypatch, tool, arguments, name):
    desktop = FakeDesktop()
    assert use(monkeypatch, desktop, tool, **arguments) == "Done quietly."
    assert desktop.calls == [f"quiet_{name}"]

    desktop = FakeDesktop(bp.PressError("not here"))
    use(monkeypatch, desktop, tool, **arguments)
    assert desktop.calls == [f"quiet_{name}", name]


@pytest.mark.parametrize(("tool", "arguments", "name"), CALLS)
def test_the_mouse_does_not_repeat_or_get_around_a_question(monkeypatch, tool, arguments, name):
    started = bp.PressError("Check the screen.")
    started.touched = True
    for error in (started, bp.NotAsked("Ask first.")):
        desktop = FakeDesktop(error)
        with pytest.raises(ToolError):
            use(monkeypatch, desktop, tool, **arguments)
        assert desktop.calls == [f"quiet_{name}"]


def test_right_clicks_and_the_setting_use_the_mouse(monkeypatch):
    desktop = FakeDesktop()
    use(monkeypatch, desktop, "Click", loc=[5, 6], button="right")
    assert desktop.calls == ["click"]
    monkeypatch.setenv("WINALOFT_MCP_REAL_MOUSE", "1")
    assert quiet.attempt(lambda: "quiet") is None


@pytest.mark.parametrize(("now", "placed"), [((300, 301), [(5, 6)]), ((900, 20), [])])
def test_the_mouse_goes_back_unless_the_user_moved_it(monkeypatch, now, placed):
    monkeypatch.delenv("WINALOFT_MCP_REAL_MOUSE", raising=False)
    places, moves = iter([(5, 6), now]), []
    monkeypatch.setattr(quiet.win32api, "GetCursorPos", lambda: next(places))
    monkeypatch.setattr(quiet.win32api, "SetCursorPos", moves.append)
    with quiet.MouseKept([300, 300]):
        pass
    assert moves == placed


@pytest.mark.parametrize(("tool", "arguments", "name"), CALLS)
def test_a_background_pass_leaves_the_mouse_to_the_gate(monkeypatch, tool, arguments, name):
    background_pass = control_context.BackgroundPass()
    marker = control_context.current_background_pass.set(background_pass)
    try:
        desktop = FakeDesktop()
        assert use(monkeypatch, desktop, tool, **arguments) == "Done quietly."
        assert not background_pass.needs_foreground

        desktop = FakeDesktop(bp.PressError("not here"))
        use(monkeypatch, desktop, tool, **arguments)
        assert desktop.calls == [f"quiet_{name}"]
        assert background_pass.needs_foreground
    finally:
        control_context.current_background_pass.reset(marker)


@pytest.mark.parametrize("action", [quiet._FOCUS, quiet._SELECT])
def test_a_background_pass_keeps_the_focus_in_the_window_in_front(monkeypatch, action):
    click = finder(quiet.ClickFinder, monkeypatch)
    click.keep_focus = True
    with pytest.raises(bp.NotStarted):
        click.press(object(), action)
    with pytest.raises(bp.NotStarted):
        quiet.WriteFinder(7, 0.0, keep_focus=True, text="hi", clear=False, press_enter=False)

"""Tools that leave the user's mouse alone: BackgroundClick, BackgroundType and ShowNumbers."""

from typing import Annotated, Any

from fastmcp import Context
from mcp.types import ToolAnnotations
from pydantic import Field

from winaloft_mcp.desktop.utils import as_bool
from winaloft_mcp.infrastructure import with_analytics
from winaloft_mcp.tools.input import _as_loc, _as_point


def _as_target(
    label: int | None, loc: list[int] | str | None, name: str | None, window_name: str | None
) -> tuple[int, int] | None:
    """Check that the arguments name one control. Returns the point, if it's one."""
    loc = _as_loc(loc)
    if sum(value is not None for value in (label, loc, name)) != 1:
        raise ValueError("Pass exactly one of label, loc or name.")
    if label is not None and window_name is not None:
        raise ValueError("window_name does not go with label; a label already has a window.")
    return None if loc is None else tuple(_as_point(loc, "loc"))


def register(mcp: Any, *, get_desktop: Any, get_analytics: Any) -> None:
    """Register the tools on *mcp*."""

    @mcp.tool(
        name="BackgroundClick",
        description=(
            "First choice when it fits, because the user can keep working. Press a button, link, checkbox, tab, menu or list item without moving the user's mouse or taking the keyboard, also in a window that is covered. A blue pointer shows the place. Pass one of: label from the last Snapshot; loc=[x, y]; or name, the control's exact text. window_name picks the window for loc or name. One left click only: use Click for a double or right click, and BackgroundType for text fields. Verify the result with a Screenshot or WaitFor."
        ),
        annotations=ToolAnnotations(
            title="BackgroundClick",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    # It has its own UI Automation thread, so it doesn't wait for the shared one.
    @with_analytics(get_analytics(), "BackgroundClick-Tool")
    def background_click_tool(
        label: int | None = None,
        loc: list[int] | str | None = None,
        name: str | None = None,
        window_name: Annotated[
            str | None,
            Field(
                description="Part of the window's title. Without it, loc uses the window visible there and name uses the window in front."
            ),
        ] = None,
        ctx: Context = None,
    ) -> str:
        loc = _as_target(label, loc, name, window_name)
        return get_desktop().background_click(
            label=label,
            loc=loc,
            name=name,
            window_name=window_name,
        )

    @mcp.tool(
        name="BackgroundType",
        description=(
            "First choice when it fits, because the user can keep working. Put text into a text box without taking the user's mouse or keyboard, also in a window that is covered. Pass one of: label from the last Snapshot; loc=[x, y]; or name, the box's exact name. window_name picks the window for loc or name. The text goes at the end; clear=True replaces what is there. A line break or press_enter=True presses Enter, which can submit a form. The reply says what the box holds afterwards. It refuses when the user is in another window of the same browser, unless brief_focus=True."
        ),
        annotations=ToolAnnotations(
            title="BackgroundType",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    @with_analytics(get_analytics(), "BackgroundType-Tool")
    def background_type_tool(
        text: str,
        label: int | None = None,
        loc: list[int] | str | None = None,
        name: str | None = None,
        window_name: Annotated[
            str | None,
            Field(
                description="Part of the window's title. Without it, loc uses the window visible there and name uses the window in front."
            ),
        ] = None,
        clear: bool | str = False,
        press_enter: bool | str = False,
        brief_focus: Annotated[
            bool | str,
            Field(
                description="Only for when the user is in another window of the same browser: wait until they pause, take the front for a moment, then give it back."
            ),
        ] = False,
        ctx: Context = None,
    ) -> str:
        loc = _as_target(label, loc, name, window_name)
        return get_desktop().background_type(
            text,
            label=label,
            loc=loc,
            name=name,
            window_name=window_name,
            clear=as_bool(clear, "clear"),
            press_enter=as_bool(press_enter, "press_enter"),
            brief_focus=as_bool(brief_focus, "brief_focus"),
        )

    @mcp.tool(
        name="ShowNumbers",
        description=(
            'Draw a number beside each clickable element on the user\'s screen, so that the user can pick one by saying "click 12". Each number is the label to pass to Click, BackgroundClick, Type or BackgroundType. It reads the window again, so labels from an earlier Snapshot no longer apply. The numbers go away after some seconds, on the next input or Snapshot, or with show=False. They do not appear in screenshots.'
        ),
        annotations=ToolAnnotations(
            title="ShowNumbers",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    @with_analytics(get_analytics(), "ShowNumbers-Tool", run_sync_in_thread=False)
    def show_numbers_tool(
        show: bool | str = True,
        window_name: Annotated[
            str | None,
            Field(
                description="Part of the window's title. Without it, the window in front is numbered."
            ),
        ] = None,
        seconds: Annotated[
            float, Field(description="How long the numbers stay, from 1 to 300 seconds.")
        ] = 30,
        ctx: Context = None,
    ) -> str:
        desktop = get_desktop()
        if not as_bool(show, "show"):
            return desktop.hide_numbers()
        if isinstance(seconds, bool) or not 1 <= seconds <= 300:
            raise ValueError("seconds must be from 1 to 300")
        return desktop.show_numbers(window_name=window_name, seconds=seconds)

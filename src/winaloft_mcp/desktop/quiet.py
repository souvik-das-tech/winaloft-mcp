"""Does what a click, a wheel or typing would do, without the user's mouse.

``Click``, ``Type`` and ``Scroll`` try this first. Whatever an app does not offer raises a
``PressError`` whose ``touched`` is False, and then the real mouse does it.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from time import monotonic, sleep
from typing import Any

import win32api
import win32gui
from comtypes import COMError

from winaloft_mcp.desktop.background_press import (
    _DEFAULT,
    _INVOKE,
    _LIST_ITEMS,
    _SELECT,
    Finder,
    NotAsked,
    NotStarted,
    PressError,
)
from winaloft_mcp.desktop.background_type import PAGE, TextFinder
from winaloft_mcp.desktop.control_context import current_background_pass
from winaloft_mcp.uia.enums import ControlType, PatternId, PropertyId

logger = logging.getLogger(__name__)

#: The real mouse is quicker than a longer search.
SEARCH_SECONDS = 4.0
#: Pages make buttons out of plain boxes. A higher one is more than a button.
MAX_BUTTON_HEIGHT = 100
_CONTAINERS = frozenset({ControlType.GroupControl, ControlType.CustomControl})
_FOCUS, _SCROLL = "focus", "scroll"
_NO_SCROLL = -1.0
_GLIDE_SECONDS = 1.0
#: A wheel step moves about a tenth of what is visible.
_WHEEL_PART = 0.1


def use_mouse() -> bool:
    """Return whether WINALOFT_MCP_REAL_MOUSE turns this off."""
    return os.getenv("WINALOFT_MCP_REAL_MOUSE", "").strip().lower() in ("1", "true", "yes", "on")


def attempt(work: Callable[[], str]) -> str | None:
    """Do it without the mouse. Returns None when the mouse has to do it.

    Raises:
        PressError: The app was asked and had a problem, or the user must be asked first.
            Clicking as well could do it twice, or past the question.
    """
    if use_mouse():
        return None
    try:
        return work()
    except NotAsked:
        raise
    except (PressError, ValueError) as error:
        if getattr(error, "touched", False):
            raise
        logger.debug("The mouse is needed: %s", error)
        return None


def in_background_pass() -> bool:
    """Return whether this call runs without the desktop lease."""
    return current_background_pass.get() is not None


def leave_to_foreground() -> bool:
    """Call it before using the real mouse or keyboard.

    Returns True in a background pass. The tool must then return without doing anything;
    its reply is dropped, and the gate runs it again with the lease.
    """
    background_pass = current_background_pass.get()
    if background_pass is None:
        return False
    background_pass.needs_foreground = True
    return True


class MouseKept:
    """Puts the pointer back after the real mouse was needed, unless the user moved it."""

    def __init__(self, loc: list[int] | None) -> None:
        self.loc = loc
        self.before: tuple[int, int] | None = None

    def __enter__(self) -> None:
        if self.loc is not None and not use_mouse():
            try:
                self.before = win32api.GetCursorPos()
            except Exception:
                logger.debug("The pointer could not be read", exc_info=True)

    def __exit__(self, *_: object) -> None:
        if self.before is None:
            return
        sleep(0.05)  # The app reads the place of a wheel step a moment later.
        try:
            now = win32api.GetCursorPos()
            if max(abs(now[0] - self.loc[0]), abs(now[1] - self.loc[1])) <= 2:
                win32api.SetCursorPos(self.before)
        except Exception:
            logger.debug("The pointer could not be put back", exc_info=True)


def _in_front(window: int) -> bool:
    return win32gui.GetForegroundWindow() == window


def _take_focus(element: Any) -> bool:
    """Put the keyboard focus on a control of the window in front, for the keys that follow."""
    try:
        element.SetFocus()
        sleep(0.05)
        return bool(element.CurrentHasKeyboardFocus)
    except COMError, ValueError:
        return False


class ClickFinder(Finder):
    """Presses what a single click would press, and puts the cursor into text boxes."""

    # A click on these depends on the exact place, or is not a press of what is around them.
    own_clicks = frozenset(
        {
            ControlType.EditControl,
            ControlType.SliderControl,
            ControlType.SpinnerControl,
            ControlType.ScrollBarControl,
        }
    )

    def __init__(self, window: int, deadline: float, *, keep_focus: bool = False) -> None:
        super().__init__(window, min(deadline, monotonic() + SEARCH_SECONDS))
        self.keep_focus = keep_focus

    def action(self, element: Any) -> str | None:
        if element.CachedControlType == ControlType.EditControl and _in_front(self.window):
            return _FOCUS
        if element.CachedControlType in _CONTAINERS:
            box = element.CachedBoundingRectangle
            if box.bottom - box.top > MAX_BUTTON_HEIGHT:
                return None  # A video or a card: what a click does depends on the place.
        return super().action(element)

    def press(self, element: Any, action: str) -> str:
        if self.keep_focus and action in (_FOCUS, _SELECT) and _in_front(self.window):
            raise NotStarted("This moves the keyboard focus in the window the user is in.")
        if action == _FOCUS:
            if not _take_focus(element):
                raise NotStarted("The box did not take the cursor.")
            return "focused"
        state = super().press(element, action)
        if action == _SELECT and _in_front(self.window):
            _take_focus(element)
        return state


class OpenFinder(ClickFinder):
    """Opens a file, folder or icon, as a double click does."""

    own_clicks = frozenset()

    def action(self, element: Any) -> str | None:
        if element.CachedControlType not in _LIST_ITEMS:
            return None
        if (
            element.GetCachedPropertyValue(int(PropertyId.IsInvokePatternAvailableProperty))
            is True
        ):
            return _INVOKE
        default = element.GetCachedPropertyValue(
            int(PropertyId.LegacyIAccessibleDefaultActionProperty)
        )
        return _DEFAULT if str(default).casefold() == "double click" else None


class WriteFinder(TextFinder):
    """Types into a box, and leaves the cursor there when its window is in front."""

    def __init__(
        self, window: int, deadline: float, *, keep_focus: bool = False, **how: Any
    ) -> None:
        if keep_focus and _in_front(window):
            raise NotStarted("This moves the keyboard focus in the window the user is in.")
        super().__init__(window, min(deadline, monotonic() + SEARCH_SECONDS), **how)

    def _type(self, element: Any, action: str) -> str:
        if (
            element.CachedControlType == ControlType.DocumentControl
            and not self.clear
            and self._value(element).strip()
        ):
            raise NotStarted("The text belongs at the place of the click.")
        state = super()._type(element, action)
        if action != PAGE and not self.press_enter and _in_front(self.window):
            _take_focus(element)
        return state


class ScrollFinder(Finder):
    """Scrolls the innermost area at a point."""

    cannot = "Nothing there can be scrolled in the background."
    extra_properties = (
        PropertyId.IsScrollPatternAvailableProperty,
        PropertyId.ScrollVerticallyScrollableProperty,
        PropertyId.ScrollHorizontallyScrollableProperty,
    )

    def __init__(self, window: int, deadline: float, *, across: bool, steps: int) -> None:
        super().__init__(window, min(deadline, monotonic() + SEARCH_SECONDS))
        self.across, self.steps = across, steps

    def action(self, element: Any) -> str | None:
        scrollable = (
            PropertyId.ScrollHorizontallyScrollableProperty
            if self.across
            else PropertyId.ScrollVerticallyScrollableProperty
        )
        needed = (PropertyId.IsScrollPatternAvailableProperty, scrollable)
        found = all(element.GetCachedPropertyValue(int(item)) is True for item in needed)
        return _SCROLL if found else None

    def press(self, element: Any, action: str) -> str:
        pattern = element.GetCurrentPattern(int(PatternId.ScrollPattern)).QueryInterface(
            self.core.IUIAutomationScrollPattern
        )

        def place() -> float:
            return (
                pattern.CurrentHorizontalScrollPercent
                if self.across
                else pattern.CurrentVerticalScrollPercent
            )

        size = pattern.CurrentHorizontalViewSize if self.across else pattern.CurrentVerticalViewSize
        start = place()
        if start < 0 or not 0 < size < 100:
            raise NotStarted("The area does not say where it is.")
        goal = start + self.steps * _WHEEL_PART * size / (100 - size) * 100
        goal = min(100.0, max(0.0, goal))
        if abs(goal - start) < 0.01:
            return f"at the {'end' if self.steps > 0 else 'start'} already"
        pattern.SetScrollPercent(*((goal, _NO_SCROLL) if self.across else (_NO_SCROLL, goal)))
        # Pages glide to the new place, and some start late.
        end = monotonic() + _GLIDE_SECONDS
        while abs(place() - goal) > 0.5 and monotonic() < end:
            sleep(0.05)
        now = place()
        if abs(now - start) < 0.01:
            raise NotStarted("The area did not move.")
        return f"at {now:.0f}%"

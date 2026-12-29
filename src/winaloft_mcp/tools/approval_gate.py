"""Asks the user before a tool call that may pay, send or delete.

The gate stands before the control gate. The user has to use the mouse to answer, which
must not count as taking the desktop back from the AI.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from typing import Any

import win32gui
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext

from winaloft_mcp.desktop import approval
from winaloft_mcp.desktop.approval import DELETE, Question
from winaloft_mcp.desktop.utils import as_bool
from winaloft_mcp.infrastructure.thread_affinity import run_uia_affine

logger = logging.getLogger(__name__)

# These only look, or, like Workflow, act through calls that pass the gate themselves.
_FREE = frozenset(
    {
        "ControlStatus", "DisplayInventory", "Screenshot", "Snapshot", "Scrape", "ShowNumbers",
        "Wait", "WaitFor", "Notification", "Workflow",
    }
)  # fmt: skip
_READING_MODES = frozenset({"read", "list", "search", "info", "get"})
_ADDRESS_BAR = "address and search bar"
_MAX_LISTED = 5


class ApprovalGate(Middleware):
    """Holds a risky call until the user has answered."""

    def __init__(
        self,
        controller: Any,
        get_desktop: Callable[[], Any],
        ask: Callable[[Question], str] = approval.ask,
    ) -> None:
        self.controller = controller
        self.get_desktop = get_desktop
        self.ask = ask

    async def on_call_tool(self, context: MiddlewareContext, call_next: Callable) -> Any:
        name = context.message.name
        arguments = getattr(context.message, "arguments", None) or {}
        mode = approval.mode()
        if name in _FREE or arguments.get("mode") in _READING_MODES or mode == approval.NEVER:
            return await call_next(context)
        if approval.pending():
            # Without this, the AI could answer its own question with a click.
            raise ToolError(
                "The user is being asked about another action. Wait until they have answered."
            )
        question = await self._question(name, arguments, mode)
        approved = None
        if question is not None:
            await self._ask(name, arguments, question)
            # The screen can change while the user is reading.
            again = await self._question(name, arguments, mode)
            if again != question:
                raise ToolError(
                    "The screen changed while the user was asked. Nothing was done. "
                    "Look at it again before you retry."
                )
            approved = question.target
        approved_token = approval.approved_target.set(approved)
        gated_token = approval.gated.set(True)
        try:
            return await call_next(context)
        finally:
            approval.gated.reset(gated_token)
            approval.approved_target.reset(approved_token)

    async def _ask(self, name: str, arguments: dict, question: Question) -> None:
        from winaloft_mcp.tools.control_policy import requires_control

        controlled = self.controller.enabled
        if controlled:
            state = self.controller.open_question()
        answer = "error"
        try:
            answer = await asyncio.to_thread(self.ask, question)
        finally:
            if controlled:
                self.controller.close_question(
                    answer,
                    state,
                    grant=requires_control(self.controller.policy, name, arguments),
                )
        if answer == "allow":
            return
        reason = {
            "deny": "The user did not allow this. Don't try it another way. Ask them what they "
            "want instead.",
            "timeout": "The user did not answer, so nothing was done. Ask them in the chat.",
        }.get(
            answer,
            "The user could not be asked, so nothing was done. Ask them to do this step.",
        )
        raise ToolError(reason)

    async def _question(self, name: str, arguments: dict, mode: str) -> Question | None:
        try:
            question = await self._risk(name, arguments)
        except ToolError:
            raise
        except Exception:
            # The tool reports wrong arguments and vanished windows better than the gate.
            logger.debug("The target of %s could not be read", name, exc_info=True)
            question = None
        if question is None and mode == approval.ALWAYS:
            shown = {key: value for key, value in arguments.items() if value is not None}
            return Question(f"Use {name}", text=json.dumps(shown, ensure_ascii=False, indent=1))
        return question

    async def _risk(self, name: str, arguments: dict) -> Question | None:
        """Return the question for a call that may do harm, or None."""
        if name in ("Click", "BackgroundClick"):
            if arguments.get("button", "left") != "left" or arguments.get("clicks", 1) == 0:
                return None
            return self._press(await self._target(name, arguments))
        if name == "MultiSelect":
            return await self._several(arguments)
        if name in ("Type", "BackgroundType"):
            return await self._enter(name, arguments)
        if name == "Shortcut":
            window = win32gui.GetForegroundWindow()
            title, process = _window(window)
            keys = str(arguments.get("shortcut", ""))
            effect = approval.effect_of_keys(keys, process, title)
            return Question(f"Press {keys}", effect, title or process) if effect else None
        if name == "PowerShell":
            command = str(arguments.get("command") or "")
            effect = approval.effect_of_command(command)
            return Question("Run a command", effect, "PowerShell", command) if effect else None
        if name == "FileSystem" and arguments.get("mode") == "delete":
            return Question("Delete a file or folder", DELETE, text=str(arguments.get("path")))
        if name == "Registry" and arguments.get("mode") == "delete":
            entry = f"{arguments.get('path')}\n{arguments.get('name') or '(the whole key)'}"
            return Question("Delete from the Windows registry", DELETE, text=entry)
        return None

    async def _target(self, name: str, arguments: dict) -> dict:
        def look() -> dict:
            return self.get_desktop().describe_target(
                label=arguments.get("label"),
                loc=_point(arguments.get("loc")),
                name=arguments.get("name"),
                window_name=arguments.get("window_name"),
                background=name.startswith("Background"),
            )

        if name.startswith("Background"):
            return await asyncio.to_thread(look)
        return await run_uia_affine(look)

    def _press(self, target: dict) -> Question | None:
        effect = approval.effect_of_press(target["name"], target["control_type"])
        if effect is None:
            return None
        return Question(
            f"Press “{' '.join(target['name'].split())}”",
            effect,
            target["title"] or target["process"],
            target=target["name"],
        )

    async def _several(self, arguments: dict) -> Question | None:
        points = [{"loc": loc} for loc in _as_list(arguments.get("locs"))]
        points += [{"label": label} for label in _as_list(arguments.get("labels"))]
        found = [self._press(await self._target("Click", point)) for point in points]
        risky = [question for question in found if question]
        if not risky:
            return None
        names = "\n".join(question.target for question in risky[:_MAX_LISTED])
        return Question("Press several things", risky[0].effect, risky[0].where, names)

    async def _enter(self, name: str, arguments: dict) -> Question | None:
        text = str(arguments.get("text") or "")
        if "\n" not in text and not as_bool(arguments.get("press_enter") or False, "press_enter"):
            return None
        if str(arguments.get("name") or "").casefold() == _ADDRESS_BAR:
            return None
        target = await self._target(name, arguments)
        if target["name"].casefold() == _ADDRESS_BAR:
            return None
        if not approval.is_chat(target["process"], target["title"]):
            return None
        return Question("Type this and press Enter", approval.SEND, target["title"], text)


def _window(handle: int) -> tuple[str, str]:
    from winaloft_mcp.tree.service import _window_process_name

    return win32gui.GetWindowText(handle), _window_process_name(handle) or ""


def _as_list(value: Any) -> list:
    if isinstance(value, str):
        value = json.loads(value)
    return list(value or [])


def _point(value: Any) -> tuple[int, int] | None:
    return None if value is None else (int(_as_list(value)[0]), int(_as_list(value)[1]))

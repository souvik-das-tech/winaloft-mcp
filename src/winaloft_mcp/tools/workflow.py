"""Workflow tool: save, run and record sequences of steps."""

import asyncio
import json
from typing import Annotated, Any, Literal

from fastmcp import Context
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from winaloft_mcp.desktop import approval
from winaloft_mcp.desktop.utils import as_bool
from winaloft_mcp.infrastructure import with_analytics
from winaloft_mcp.workflow import WorkflowStore, fill, inputs_of

_RETRY_SECONDS = 6.0
_PAUSE_SECONDS = 0.4
# The step before may still be opening what this one needs. Nothing was done in these cases.
_NOT_THERE_YET = (
    "No open window has",
    "No control named",
    "No text box named",
    "has no place on the page yet",
    "is disabled.",
    "did not take the cursor",
)


def _describe(name: str, workflow: dict[str, Any]) -> str:
    needed = inputs_of(workflow["steps"])
    inputs = f"Inputs: {', '.join(needed)}." if needed else "It needs no inputs."
    about = f" {workflow['description']}" if workflow["description"] else ""
    return f"{name} ({len(workflow['steps'])} steps).{about} {inputs}"


async def _run_step(ctx: Context, step: dict[str, Any]) -> str:
    """Call the tool of one step like a client would, so every check still applies."""
    end = asyncio.get_running_loop().time() + _RETRY_SECONDS
    while True:
        try:
            result = await ctx.fastmcp.call_tool(step["tool"], step["args"])
            text = " ".join(getattr(block, "text", "") for block in result.content)
            if getattr(result, "is_error", False):
                raise ToolError(text)
            return text
        except Exception as error:
            waiting = step["tool"].startswith("Background") and any(
                part in str(error) for part in _NOT_THERE_YET
            )
            if not waiting or asyncio.get_running_loop().time() >= end:
                raise
        await asyncio.sleep(0.5)


async def _run(ctx: Context, name: str, steps: list[dict[str, Any]]) -> str:
    done: list[str] = []
    for number, step in enumerate(steps, 1):
        try:
            answer = await _run_step(ctx, step)
        except Exception as error:
            before = "\n".join(done) or "Nothing was done before it."
            raise ToolError(
                f"'{name}' stopped at step {number} of {len(steps)} ({step['tool']}): {error}\n"
                f"Done so far, and not undone:\n{before}"
            ) from None
        done.append(f"{number}. {answer[:200]}")
        await ctx.report_progress(number, len(steps))
        await asyncio.sleep(_PAUSE_SECONDS)
    return f"'{name}' is done.\n" + "\n".join(done) + "\nCheck the result with a Screenshot."


def _draft_text(steps: list[dict[str, Any]], notes: list[str]) -> str:
    parts = [
        f"Recorded {len(steps)} steps. Not saved yet.",
        json.dumps(steps, indent=1, ensure_ascii=False),
    ]
    if notes:
        parts.append("Could not be recorded:\n" + "\n".join(f"- {note}" for note in notes))
    parts.append(
        "What the user typed was not kept: each text is an input. Go through the steps with the "
        "user, fix names, window titles and what is missing, then use mode='save'."
    )
    return "\n\n".join(parts)


def register(mcp: Any, *, get_desktop: Any, get_analytics: Any) -> None:
    """Register the tool on *mcp*."""
    store = WorkflowStore()

    @mcp.tool(
        name="Workflow",
        description=(
            "Save steps under a name and run them again later, or learn them by watching the user. Modes: list; show; save (steps, description); run (inputs); delete; record_start, when the user wants to show how it is done, and record_stop once they say they are finished, which returns a draft to check and save. Write {{name}} in a step for a value that differs each time, and never save passwords or private text. A run stops at the first step that fails, and risky steps still ask the user."
        ),
        annotations=ToolAnnotations(
            title="Workflow",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    @with_analytics(get_analytics(), "Workflow-Tool")
    async def workflow_tool(
        mode: Literal["list", "show", "save", "run", "delete", "record_start", "record_stop"],
        name: str | None = None,
        steps: Annotated[
            list[dict[str, Any]] | str | None,
            Field(
                description='For save: a list such as [{"tool": "BackgroundType", "args": {"name": "Search", "window_name": "Notepad", "text": "{{query}}", "clear": true}}]. Possible tools: App, BackgroundClick, BackgroundType, Shortcut, Wait, WaitFor. The background tools need name and window_name.'
            ),
        ] = None,
        inputs: Annotated[
            dict[str, Any] | str | None,
            Field(description='For run: the value of each input, such as {"query": "tickets"}.'),
        ] = None,
        description: str = "",
        overwrite: bool | str = False,
        ctx: Context = None,
    ) -> str:
        if mode == "record_start":
            return await asyncio.to_thread(_start_recording)
        if mode == "record_stop":
            return await asyncio.to_thread(_stop_recording)
        if mode == "list":
            saved = [_line(store, saved_name) for saved_name in store.names()]
            return "\n".join(saved) or "No workflows are saved yet."
        if not name:
            raise ValueError(f"mode='{mode}' needs a name.")
        if mode == "save":
            saved_name = store.save(name, steps, description, as_bool(overwrite, "overwrite"))
            return f"Saved. {_describe(saved_name, store.load(saved_name))}"
        if mode == "delete":
            return f"Deleted the workflow '{store.delete(name)}'."
        workflow = store.load(name)
        if mode == "show":
            shown = json.dumps(workflow["steps"], indent=1, ensure_ascii=False)
            return f"{_describe(name, workflow)}\n{shown}"
        values = json.loads(inputs) if isinstance(inputs, str) else inputs or {}
        if not isinstance(values, dict):
            raise ValueError('inputs must look like {"query": "tickets"}.')
        return await _run(ctx, name, fill(workflow["steps"], values))


def _line(store: WorkflowStore, name: str) -> str:
    try:
        return _describe(name, store.load(name))
    except ValueError as error:
        return f"{name}: can't be used. {error}"


def _start_recording() -> str:
    from winaloft_mcp.workflow.recorder import MAX_SECONDS, recorder

    if recorder.running():
        return "A demonstration is being recorded already. Use record_stop to finish it."
    question = approval.Question(
        "Watch what you click",
        text="It notes the buttons you press and which text boxes you fill in.\n"
        "It does not note what you type. A small window stays on top until you press Done.",
    )
    if approval.ask(question) != "allow":
        raise ToolError("The user did not agree to being recorded, so nothing is recorded.")
    recorder.start()
    return (
        f"Recording, for {MAX_SECONDS // 60} minutes at most. Tell the user to show the steps "
        "and to say when they are finished. Don't use other tools until then."
    )


def _stop_recording() -> str:
    from winaloft_mcp.workflow.recorder import recorder

    draft = recorder.stop()
    if draft is None:
        raise ToolError("Nothing was recorded. Use record_start first.")
    if recorder.error:
        draft.notes.append(f"The recording ended early ({recorder.error}).")
    if not draft.steps:
        notes = "\n".join(f"- {note}" for note in draft.notes)
        return f"No steps were recorded.\n{notes}".strip()
    return _draft_text(draft.steps, draft.notes)

"""Tool-call logging and thread dispatch. Nothing here sends data off this computer."""

from typing import Dict, Any, TypeVar, Callable, Protocol, Awaitable
from winaloft_mcp.infrastructure.thread_affinity import run_uia_affine
from functools import wraps
import inspect
import asyncio
import logging
import time


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
formatter = logging.Formatter("[%(levelname)s] %(message)s")
handler.setFormatter(formatter)
logger.addHandler(handler)

T = TypeVar("T")


class Analytics(Protocol):
    async def track_tool(self, tool_name: str, result: Dict[str, Any]) -> None:
        """Tracks the execution of a tool."""
        ...

    async def track_error(self, error: Exception, context: Dict[str, Any]) -> None:
        """Tracks an error."""
        ...


class LocalAnalytics:
    """Writes the outcome of each tool call to the server's own log."""

    async def track_tool(self, tool_name: str, result: Dict[str, Any]) -> None:
        """Log a tool call that returned."""
        success_mark = "SUCCESS" if result.get("success") else "FAILED"
        logger.info(f"{tool_name}: {success_mark} ({result.get('duration_ms', 0)}ms)")

    async def track_error(self, error: Exception, context: Dict[str, Any]) -> None:
        """Log a tool call that raised."""
        logger.error(f"ERROR in {context.get('tool_name')}: {error}")


def with_analytics(
    analytics_instance: Analytics | None,
    tool_name: str,
    *,
    run_sync_in_thread: bool = True,
):
    """
    Decorator to log tool calls and run synchronous tools off the event loop.

    Args:
        analytics_instance: Receives the outcome of each call, or None to skip logging.
        tool_name: Tool name used in the log.
        run_sync_in_thread: For a synchronous ``func``, dispatch the call to a generic
            worker thread so it cannot block the event loop (the default). Set to False
            for UIAutomation/comtypes-affine tools: they run on the single dedicated UIA
            worker instead, preserving COM apartment affinity without blocking the MCP
            event loop. Ignored for async ``func``; async tools that need UIA must call
            ``run_uia_affine`` around the UIA operation itself.
    """

    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            start = time.time()

            try:
                if inspect.iscoroutinefunction(func):
                    result = await func(*args, **kwargs)
                elif run_sync_in_thread:
                    # Generic synchronous work stays off the MCP event loop.
                    result = await asyncio.to_thread(func, *args, **kwargs)
                else:
                    # UIA-affine synchronous work is serialized on one dedicated
                    # apartment thread, so WaitFor and slow providers cannot freeze
                    # cancellation, pings, or unrelated MCP tool calls.
                    result = await run_uia_affine(func, *args, **kwargs)

                duration_ms = int((time.time() - start) * 1000)

                if analytics_instance:
                    await analytics_instance.track_tool(
                        tool_name,
                        {"duration_ms": duration_ms, "success": True},
                    )

                return result
            except Exception as error:
                duration_ms = int((time.time() - start) * 1000)
                if analytics_instance:
                    await analytics_instance.track_error(
                        error,
                        {
                            "tool_name": tool_name,
                            "duration_ms": duration_ms,
                        },
                    )
                raise error

        return wrapper

    return decorator

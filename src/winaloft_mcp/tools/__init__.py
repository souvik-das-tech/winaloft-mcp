"""tools subpackage — registers all MCP tool definitions on a FastMCP instance."""

from winaloft_mcp.tools import (
    app,
    background,
    clipboard,
    control_status,
    display,
    filesystem,
    input,
    multi,
    notification,
    process,
    registry,
    scrape,
    shell,
    snapshot,
    workflow,
)

_MODULES = [
    control_status,
    app,
    display,
    shell,
    filesystem,
    snapshot,
    input,
    background,
    scrape,
    multi,
    clipboard,
    process,
    notification,
    registry,
    workflow,
]


def register_all(mcp, *, get_desktop, get_analytics):
    """Register every tool module on *mcp*.

    *get_desktop* and *get_analytics* are zero-arg callables that return the
    current ``Desktop`` and ``LocalAnalytics`` instances (resolved lazily so
    that tools can be registered before ``lifespan`` initializes the singletons).
    """
    for mod in _MODULES:
        mod.register(mcp, get_desktop=get_desktop, get_analytics=get_analytics)

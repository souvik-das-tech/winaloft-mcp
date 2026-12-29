# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

WinAloft-MCP is a Python MCP (Model Context Protocol) server that bridges AI LLM agents with the Windows OS, enabling direct desktop automation. It exposes 25 tools via FastMCP:

| Group | Tools |
|---|---|
| Capture | `Screenshot`, `Snapshot`, `Scrape`, `DisplayInventory`, `ShowNumbers` |
| Input | `Click`, `BackgroundClick`, `BackgroundType`, `Type`, `Scroll`, `Move` (also drag-and-drop via `drag=True`), `Shortcut`, `MultiSelect`, `MultiEdit` |
| Timing | `Wait`, `WaitFor` |
| System | `App`, `PowerShell`, `FileSystem`, `Registry`, `Process`, `Clipboard`, `Notification`, `ControlStatus`, `Workflow` |

Tool names are defined by the `name=` argument of each `@mcp.tool(...)` in `src/winaloft_mcp/tools/`; that directory is the source of truth. Note the shell tool is registered as `PowerShell`, not `Shell`. Any subset can be removed at startup with `serve --exclude-tools` (e.g. `winaloft-mcp serve --exclude-tools PowerShell,Registry`).

The English tool descriptions, `Field` parameter descriptions and server instructions (`instructions` in `__main__.py`) are mirrored in `src/winaloft_mcp/language/en.json`, which translations fall back to; `tests/test_language_en.py` fails when the two differ, so change both together. The other `language/*.json` files (zh, ja, ko, es, pt, de, fr, ru) are not checked against later English changes: when changing English text, update the matching entries there too, or say in the PR which translations are now out of date. Keep code tokens (tool and parameter names, `key=value`, quoted literals, key names, paths) byte-identical in every translation; `python scripts/check_language.py` checks this. `language/__init__.py` applies a translation for the Windows display language at startup (`serve --language`, `[server] language`, `WINALOFT_MCP_LANGUAGE`).

`README.md` is a short overview; `docs/REFERENCE.md` holds client setup, server options, environment variables and the tool list. This project is a fork of Windows-MCP: keep `LICENSE.md`, `THIRD_PARTY_NOTICES.md`, `LICENSES/` and the headers in `uia/` intact, and add a notice when porting code from Opensky or elsewhere.

## Build & Development Commands

```bash
uv sync --extra dev        # Install runtime and development dependencies
uv run winaloft-mcp serve   # Run the MCP server
uv run --extra dev ruff format .  # Format code
uv run --extra dev ruff check .   # Lint code
uv run --extra dev ruff check --fix .  # Lint and auto-fix
uv run --extra dev pytest         # Run all tests
uv run --extra dev pytest tests/test_desktop_views.py  # Run a single test file
```

**Package manager**: UV (not pip). **Python**: 3.14+. **Build backend**: setuptools.

## Architecture

The codebase follows a layered service architecture under `src/winaloft_mcp/`:

**Entry point** — `__main__.py`: Builds the FastMCP server, parses CLI flags, and selects the transport. Tool registration is delegated to `tools.register_all()`; an async lifespan initializes the Desktop, WatchDog, and Analytics singletons, which tools resolve lazily through the `get_desktop` / `get_analytics` callables.

**Tools layer** — `tools/`: One module per tool group, each exposing `register(mcp, *, get_desktop, get_analytics)`. `tools/__init__.py` holds the module list and `register_all()`. Tool functions are thin — they normalize arguments and delegate to a service package. The `@with_analytics` decorator wraps each one for local logging and thread dispatch, making it the existing precedent for cross-cutting concerns at the tool boundary.

**Desktop service** — `desktop/service.py`: High-level orchestrator. Manages window operations (launch, resize, switch), screenshots, mouse/keyboard actions, and clipboard. Interfaces with Tree service for UI element discovery. `desktop/views.py` defines data models: `DesktopState`, `Window`, `Size`, `BoundingBox`, `Status`. `desktop/window_list.py` lists the top-level windows with Win32 and DWM only (position, status, owner, Z-order, visible share), for callers that must not wait for UI Automation, such as `Screenshot`.

**Background press** — `desktop/background_press.py`: `BackgroundClick` asks the app to press its own control (UI Automation patterns, or `BM_CLICK` for standard Windows buttons), so mouse and focus stay with the user. Each press has its own thread and UI Automation client, because an app may answer only after the dialog it opened has closed; never use the shared client there. `AutoSetFocus` must stay off, or every press brings the app to the front. `desktop/pointer_overlay.py` draws the blue pointer and the `ShowNumbers` numbers on one thread that ends when nothing is shown; both stay out of screenshots. `desktop/background_type.py` adds `BackgroundType` with a subclass of its `Finder`: messages for standard Windows boxes, a posted click and `WM_CHAR` for Chromium windows, `ValuePattern.SetValue` for the rest. `SetValue` must not be used for web pages: a rich text box shows the text, but the page gets no input event. A covered Chromium page reports old values until `Finder.refresh` is called, and a click posted to one brings it forward when another window of the same thread is in front, hence `brief_focus`.

**Own pointer first** — `desktop/quiet.py`: `Click`, `Type` and `Scroll` try `Desktop.quiet_click`, `quiet_type` and `quiet_scroll` before the real mouse. Only a `PressError` with `touched` False may fall back; after anything else the app may have acted already, and `NotAsked` means that the user must be asked first. Large groups, sliders and text positions are left to the mouse. Under the relaxed policy `ControlToolGate` first runs these tools without the desktop lease (`current_background_pass` in `desktop/control_context.py`), and again with it if `quiet.leave_to_foreground` was reached. So call that before any real input in them, and never move the keyboard focus in the window in front during such a pass (`keep_focus`).

**Asking first** — `tools/approval_gate.py`: `ApprovalGate` runs before `ControlToolGate` and holds a call that may pay, send or delete until the user presses Allow. The rules are in `desktop/approval.py` (words on buttons, Enter in chat apps, deleting commands); the window is `desktop/approval_dialog.py`, run as its own process, and its exit code is the answer. Anything but Allow means no. After the answer the target is read again, and `Desktop._run_background` checks it once more with `changed_since`. The window must not take the keyboard: `LockSetForegroundWindow` has to come before Tk lays it out. A new tool that acts must be covered in `_risk`, or listed in `_FREE` if it only looks.

**Workflows** — `workflow/`: `store.py` checks steps and keeps them as JSON files; only the tools in `STEP_ARGUMENTS` can be steps. `tools/workflow.py` runs each step with `ctx.fastmcp.call_tool`, so both gates apply to it. `recorder.py` turns a demonstration into steps. It must never read keys or keep typed text: a text box is compared by hash and becomes an input.

**Tree service** — `tree/service.py`: Captures the Windows accessibility tree from active and background windows. Identifies interactive elements and scrollable areas. Uses `ThreadPoolExecutor` for multi-threaded UI traversal. `tree/views.py` defines `TreeElementNode`, `ScrollElementNode`, `TreeState`. `tree/config.py` has control type configurations.

**UIAutomation wrapper** — `uia/`: Low-level abstraction over the Windows UIAutomation COM API via `comtypes`. `core.py` wraps the main automation object, `controls.py` has control-specific logic, `patterns.py` wraps UIAutomation patterns, `enums.py` has COM enumerations, `events.py` handles event subscriptions.

**WatchDog** — `watchdog/service.py`: Runs in a dedicated STA thread. When enabled, it polls `IUIAutomation.GetFocusedElement()` every 0.25s and notifies the Tree service when the focused element's RuntimeId changes. After 5 consecutive COMErrors it rebuilds the UIA client, with exponential backoff. `PumpEvents` runs only while a structure or property handler is registered; the production focus path does not. Off unless `WINALOFT_MCP_WATCHDOG` is set.

**Virtual Desktop Manager** — `vdm/core.py`: Tracks which windows belong to which Windows virtual desktop (Win10/11).

**Domain services** — thin packages backing the system tools: `filesystem/` (read/write/copy/move/delete/list/search/info), `registry/` (get/set/delete/list, implemented via PowerShell cmdlets), `powershell/` (`PowerShellExecutor` plus environment resolution), `process/` (list/kill), `notifications/`. Registry and PowerShell tools shell out, so their latency is dominated by process startup.

**Infrastructure** — `infrastructure/`: cross-cutting concerns. `analytics.py` (`with_analytics`: logs each tool call locally and runs synchronous tools on the right thread; there is no telemetry, and none may be added without the maintainer's decision), `auth.py` and `oauth.py` (bearer-token and OAuth middleware for HTTP transports), `security.py` (SSRF validation, IP allowlist middleware), `config.py` (server configuration). Note `winaloft_mcp/config.py` at the package root is unrelated — it only holds the `WINALOFT_MCP_DEBUG` helpers.

## Code Style

- Formatter/linter: **Ruff** (line length 100, double quotes)
- Naming: PEP 8 — `snake_case` functions/variables, `PascalCase` classes, `UPPER_CASE` constants
- Type hints required on function signatures
- Google-style docstrings for public functions/classes

## Key Design Details

- Screenshots are capped to 1920x1080 for token efficiency
- Mouse/keyboard input uses UIA (same coordinate space as BoundingRectangle; no DPI mismatch)
- Screenshot is the preferred fast visual-context tool; Snapshot is the heavier path for UI element ids and DOM extraction
- Browser detection (Chrome, Edge, Firefox, Brave, Comet, Opera, Vivaldi) triggers special DOM extraction mode in Snapshot
- Fuzzy string matching (`rapidfuzz`) is used for element name matching
- UI element fetching has retry logic (`THREAD_MAX_RETRIES=3` in tree service)
- The server supports stdio, SSE, and streamable HTTP transports

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `WINALOFT_MCP_SCREENSHOT_SCALE` | `1.0` | Scale factor for screenshots (range `0.1`–`1.0`). Lower on 1440p/4K to stay under Claude Desktop's 1 MB limit. Resolved in `tools/_snapshot_helpers.py`. |
| `WINALOFT_MCP_SCREENSHOT_BACKEND` | `auto` | Screenshot backend: `auto`, `dxcam`, `mss`, `pillow`. Resolved in `desktop/screenshot.py`. |
| `WINALOFT_MCP_DXCAM_IDLE_SECONDS` | `30` | Seconds an idle dxcam camera and its last frame are kept before release. Unset or blank → default silently; non-number, `nan`/`inf`, or `<= 0` → warning + default; above `threading.TIMEOUT_MAX` (~49.7 days) → clamped with a warning. Read once at import in `desktop/screenshot.py`, which also releases cameras at exit via `atexit`. |
| `WINALOFT_MCP_MAX_TREE_ELEMENTS` | `500` | Max UI elements a single Snapshot/WaitFor tree capture may collect before it stops descending and returns a truncated tree (with a note in the output). Bounds both traversal time and response size on huge flat lists/grids (e.g. an unfiltered inventory view with thousands of rows). Resolved in `tree/budget.py`. |
| `WINALOFT_MCP_PROFILE_SNAPSHOT` | _(off)_ | Set to `1`/`true`/`yes`/`on` to log per-stage timing for Screenshot/Snapshot. Checked in `tools/_snapshot_helpers.py` and `desktop/service.py`. |
| `WINALOFT_MCP_WATCHDOG` | _(off)_ | Set to `on`/`1`/`true`/`yes`/`enabled` to start the UIA focus WatchDog thread. Unset, or any other value, leaves it off. Opt-in because it only emits debug logging today. When on, it polls the focused element every 0.25s and notifies the Tree service only when the RuntimeId changes; after 5 consecutive COMErrors it rebuilds the UIA client, with exponential backoff. `PumpEvents` runs only while a structure or property handler is registered (#332). Resolved in `__main__.py`. |
| `WINALOFT_MCP_DEBUG` | `false` | Set to `1`/`true`/`yes`/`on` to enable debug mode. Checked in `config.py`. Also available as `--debug` CLI flag. |
| `WINALOFT_MCP_DISABLE_FLASH` | _(off)_ | Set to `1`/`true`/`yes`/`on` to suppress the orange-red glowing border that briefly appears after every screenshot. Resolved in `desktop/flash_overlay.py`. |
| `WINALOFT_MCP_REAL_MOUSE` | _(off)_ | Set to `1`, `true`, `yes` or `on` to make `Click`, `Type` and `Scroll` always use the real mouse and keyboard, and leave the pointer where they put it. Resolved in `desktop/quiet.py`; the test suite sets it. |
| `WINALOFT_MCP_DISABLE_POINTER` | _(off)_ | Set to `1`/`true`/`yes`/`on` to hide the blue pointer of `BackgroundClick`. Resolved in `desktop/pointer_overlay.py`. |
| `WINALOFT_MCP_ASK_BEFORE` | `risky` | When to ask the user first: `risky` (paying, sending, deleting), `always` (every call that acts) or `never`. Another value → warning + `risky`. Resolved in `desktop/approval.py`. The test suite sets `never`. |
| `WINALOFT_MCP_WORKFLOWS` | `~/.winaloft-mcp/workflows` | Folder of the saved workflows. Resolved in `workflow/store.py`. |
| `WINALOFT_MCP_LANGUAGE` | `en` | Language of the tool descriptions, server instructions and on-screen prompts: `en` (the default, until native speakers have reviewed the translations) keeps English, `auto` follows the Windows display language (`GetUserDefaultUILanguage`), or a tag such as `zh-CN`. Missing translations fall back to English. Resolved in `language/__init__.py`; also `--language` and `[server] language`. |

## Security Context

This server has **full system access** with no sandboxing. `PowerShell`, `FileSystem`, `Registry`, `Process`, and `App` can all perform irreversible operations, and there is no rollback. An audit log is opt-in (`WINALOFT_MCP_AUDIT_LOG`). The recommended deployment target is a VM or Windows Sandbox. Use `serve --exclude-tools` to drop the tools a given deployment does not need.

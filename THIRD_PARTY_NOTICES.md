# Third-party notices

WinAloft-MCP contains code from the projects below.

## Windows-MCP

- Source: https://github.com/CursorTouch/Windows-MCP
- Copyright (c) 2025 Jeomon George
- License: MIT. The full text and the original copyright notice are in [LICENSE.md](LICENSE.md).
- Changes: WinAloft-MCP started from commit `cbb8464` (version 0.9.1). The project, package, command and settings were renamed, and the PostHog telemetry was removed. The git history records later changes.

## Python-UIAutomation-for-Windows (uiautomation)

- Source: https://github.com/yinkaisheng/Python-UIAutomation-for-Windows
- Author: yinkaisheng
- License: Apache License 2.0. The full text is in [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).
- Files:
  - `src/winaloft_mcp/uia/controls.py`
  - `src/winaloft_mcp/uia/core.py`
  - `src/winaloft_mcp/uia/enums.py`
  - `src/winaloft_mcp/uia/patterns.py`
- Changes: the files were modified for Windows-MCP, and again for WinAloft-MCP.

## Opensky

- Source: https://github.com/saadkamal/opensky
- Copyright (c) 2026 Saad Kamal and Opensky contributors
- License: MIT. The full text is in [LICENSES/Opensky-MIT.txt](LICENSES/Opensky-MIT.txt).
- File: `src/winaloft_mcp/desktop/pointer_overlay.py`. The way `place_numbers` chooses a place for each number is adapted from `layout` in Opensky's `app/controls/numbers.js` and rewritten in Python.
- Opensky also inspired the blue pointer, the background clicks and the questions before risky actions. That code was written for WinAloft-MCP. Opensky's artwork is not included.

## Dependencies

The Python packages in `pyproject.toml` are not part of this repository. The package manager downloads them from their own publishers, under their own licenses.

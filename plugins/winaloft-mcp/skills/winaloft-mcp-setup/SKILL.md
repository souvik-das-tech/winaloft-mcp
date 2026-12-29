---
name: winaloft-mcp-setup
description: >
  Install and configure WinAloft-MCP for AI agents on Windows. Trigger for uvx,
  winaloft-mcp install/serve, Claude Code/Desktop/Codex MCP config, transports
  stdio/sse/streamable-http, config.toml, env vars, auth, TLS, OAuth, language,
  or desktop control setup.
---

# WinAloft-MCP setup

Requires **Windows 10/11** and **Python 3.14+**. Package manager: **UV** (`pip install uv` or Astral's install script).

## Run the server

Default transport is **stdio**:

```shell
uvx --from git+https://github.com/souvik-das-tech/winaloft-mcp winaloft-mcp serve
```

HTTP transports (defaults host `localhost`, port `8000` unless overridden):

```shell
uvx --from git+https://github.com/souvik-das-tech/winaloft-mcp winaloft-mcp serve --transport sse --host localhost --port 8000
uvx --from git+https://github.com/souvik-das-tech/winaloft-mcp winaloft-mcp serve --transport streamable-http --host localhost --port 8000
```

CLI entrypoint is the `serve` subcommand (`winaloft-mcp serve …`). Serve flags belong on `serve`, not the top-level group.

### Run at login

```shell
winaloft-mcp install
winaloft-mcp install --transport sse --host 127.0.0.1 --port 8000
winaloft-mcp uninstall
```

Creates a scheduled task and `~/.winaloft-mcp/start-server.cmd`.

## Agent MCP config (stdio, as documented)

- Claude Code: `claude mcp add --transport stdio winaloft-mcp -- uvx --from git+https://github.com/souvik-das-tech/winaloft-mcp winaloft-mcp serve`
- Codex (`%USERPROFILE%/.codex/config.toml`):

```toml
[mcp_servers.winaloft-mcp]
command="uvx"
args=["--from", "git+https://github.com/souvik-das-tech/winaloft-mcp", "winaloft-mcp", "serve"]
startup_timeout_sec=60
```

This plugin's `.mcp.json` bundles the same `uvx --from` stdio command. The project isn't on PyPI, so always keep the GitHub address.

From source: `uv --directory "<path>" run winaloft-mcp serve`. On Windows path issues, use the full path to `uvx.exe`. First `uvx` launch can be slow; raise client startup timeouts (Codex `startup_timeout_sec`; Claude Code `MCP_TIMEOUT`) or preinstall with `uv tool install git+https://github.com/souvik-das-tech/winaloft-mcp`.

## Config file

Search order: `--config /path/to/config.toml`, then `~/.winaloft-mcp/config.toml`. CLI flags override the file.

Common tables: `[server]` (`transport`, `host`, `port`, `auth_key`, `ssl_certfile`, `ssl_keyfile`, `language`, …), `[security]` (`ip_allowlist`, `cors_origins`, OAuth client id/secret), `[tools]` (`exclude = ["PowerShell", "Registry"]`), `[control]` (`enabled`, `policy`, `idle_timeout_seconds`, `consent_countdown_seconds`).

## Security flags (remote HTTP)

- Auth: `--auth-key` / `WINALOFT_MCP_AUTH_KEY`
- IP allowlist: `--ip-allowlist` / `WINALOFT_MCP_IP_ALLOWLIST`
- CORS: `--cors-origins` / `WINALOFT_MCP_CORS_ORIGINS` (opt-in; unset means no CORS headers)
- Tool filter: `--tools` / `WINALOFT_MCP_TOOLS`, `--exclude-tools` / `WINALOFT_MCP_EXCLUDE_TOOLS` (`ControlStatus` cannot be excluded)
- TLS: `--ssl-certfile` + `--ssl-keyfile` (or env equivalents)
- OAuth 2.0 + PKCE: `--oauth-client-id` + `--oauth-client-secret` (HTTP transports)
- Stateless streamable HTTP: `--stateless-http` / `WINALOFT_MCP_STATELESS_HTTP`

Binding beyond localhost without auth requires acknowledging insecure remote access (see README `--allow-insecure-remote`).

## Desktop control CLI

Defaults: enabled, policy `relaxed`, idle timeout `10.0` seconds.

```shell
winaloft-mcp serve --no-control
winaloft-mcp serve --control --control-idle-timeout 3
winaloft-mcp serve --control-policy strict
```

Env equivalents: `WINALOFT_MCP_CONTROL`, `WINALOFT_MCP_CONTROL_POLICY`, `WINALOFT_MCP_CONTROL_IDLE_TIMEOUT`. Restart required after changes.

## Notable environment variables

| Variable | Default | Notes |
|---|---|---|
| `WINALOFT_MCP_SCREENSHOT_SCALE` | `1.0` | Range `0.1`–`1.0` |
| `WINALOFT_MCP_SCREENSHOT_BACKEND` | `auto` | `auto`, `dxcam`, `mss`, `pillow` |
| `WINALOFT_MCP_DXCAM_IDLE_SECONDS` | `30` | Idle dxcam camera retention |
| `WINALOFT_MCP_MAX_TREE_ELEMENTS` | `500` | Snapshot/WaitFor tree budget |
| `WINALOFT_MCP_MAX_IMAGE_SIZE` | `1920x1080` | Or `none` to disable cap |
| `WINALOFT_MCP_PROFILE_SNAPSHOT` | off | `1`/`true`/`yes`/`on` for timing logs |
| `WINALOFT_MCP_DISABLE_FLASH` | off | Suppress post-screenshot flash |
| `WINALOFT_MCP_DEBUG` | `false` | Or `--debug` |
| `WINALOFT_MCP_LANGUAGE` | `en` | `en`, `auto`, or tags like `zh-CN`; also `--language` / `[server] language` |
| `WINALOFT_MCP_EXCLUDE_HOST_PROCESS` | on for `stdio`, off for `sse` / `streamable-http` | Keeps the windows of the program that launched the server out of UI Automation; `1` or `0` overrides on any transport |
| `WINALOFT_MCP_WATCHDOG` | off | Opt-in UIA focus watchdog (`on`/`1`/`true`/`yes`/`enabled`) |

Priority for overlapping settings is generally CLI > environment > `config.toml` > default (language follows that rule; empty env counts as unset).

## Plugin marketplace (skills + bundled MCP)

Generic marketplace: `.agents/plugins/marketplace.json` (plugin `winaloft-mcp` → `./plugins/winaloft-mcp`).

- Claude Code: `/plugin marketplace add souvik-das-tech/winaloft-mcp`, then install `winaloft-mcp`.
- Codex: `codex plugin marketplace add souvik-das-tech/winaloft-mcp` then `codex plugin add winaloft-mcp@winaloft-mcp` (repo checkout also auto-discovers `.agents/plugins/marketplace.json`).

# WinAloft-MCP

mcp-name: io.github.souvik-das-tech/winaloft-mcp

An MCP server that lets AI agents see and control a Windows desktop. It works with any MCP client, such as Claude Code, Claude Desktop, Cursor or Codex.

WinAloft-MCP is a fork of [Windows-MCP](https://github.com/CursorTouch/Windows-MCP), with ideas from [Opensky](https://github.com/saadkamal/opensky). It is an independent project, not affiliated with or endorsed by either project or Microsoft.

> **Status: early development.** WinAloft-MCP has every tool of Windows-MCP 0.9.1 and the additions below. There is no PyPI release yet, so install from source.

## What it can do

| Group | Tools |
|---|---|
| See the screen | `Screenshot`, `Snapshot`, `Scrape`, `DisplayInventory`, `ShowNumbers` |
| Mouse and keyboard | `Click`, `BackgroundClick`, `BackgroundType`, `Type`, `Scroll`, `Move`, `Shortcut`, `MultiSelect`, `MultiEdit` |
| Wait | `Wait`, `WaitFor` |
| System | `App`, `PowerShell`, `FileSystem`, `Registry`, `Process`, `Clipboard`, `Notification`, `ControlStatus`, `Workflow` |

It reads the Windows accessibility tree, so an agent can click elements by label, even with a model that can't read images.

## What it adds to Windows-MCP

- **Your mouse stays yours:** `Click`, `Type` and `Scroll` use a pointer of their own where the app allows it. Otherwise they take the mouse for a moment and put it back. The agent is told to work in the background first and to take over only when a task needs it.
- **Background clicks:** `BackgroundClick` presses buttons, links, checkboxes, tabs and menu items without your mouse or keyboard, even in a window that is covered. You can keep working in another app.
- **Background typing:** `BackgroundType` fills in text boxes the same way, in web forms too, and checks that the text arrived.
- **A blue pointer:** it glides to the place the agent is about to press, so you can follow along while your own pointer stays where it is.
- **Numbers on the screen:** `ShowNumbers` puts a number beside each clickable element. Tell the agent "click 12" instead of describing the button.
- **Asks before risky steps:** before the agent presses a button such as Pay, Send, Publish or Delete, a small window asks you. Nothing happens unless you press **Allow**.
- **Workflows:** save a series of steps under a name and run it again, with new text each time.
- **Learns by watching:** show the agent how you do something, and it turns your clicks into a workflow. It notes which text boxes you fill in, not what you type.
- **No telemetry.**

Not every app supports this. Games, canvases and some custom controls need the normal `Click` and `Type`. A browser also pauses a page whose window is completely covered, so leave a part of it showing for longer jobs.

## Install

You need Windows 10 or 11, [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). The project needs Python 3.14 or newer, which uv can download for you.

```shell
git clone https://github.com/souvik-das-tech/winaloft-mcp.git
cd winaloft-mcp
uv sync
```

Then add the server to your MCP client, with the path to your clone:

```json
{
  "mcpServers": {
    "winaloft-mcp": {
      "command": "uv",
      "args": ["--directory", "C:\\path\\to\\winaloft-mcp", "run", "winaloft-mcp", "serve"]
    }
  }
}
```

In Claude Code, use this command instead:

```shell
claude mcp add --transport stdio winaloft-mcp -- uv --directory C:/path/to/winaloft-mcp run winaloft-mcp serve
```

The [reference](docs/REFERENCE.md) covers other clients, HTTP access, authentication, environment variables and every tool.

## Safety

**The server has full access to your PC and is not sandboxed.** An agent can run PowerShell, delete files and edit the registry, and some of that can't be undone. Use a virtual machine or Windows Sandbox where you can, and turn off tools you don't need:

```shell
uv run winaloft-mcp serve --exclude-tools PowerShell,Registry
```

The agent needs your **Allow** before it presses a button that looks like it pays, sends, publishes or deletes, presses Enter in a chat or mail app, or runs a command that plainly deletes something. No answer within 40 seconds means no. This goes by names, so it can miss a button with an unusual name or none, and what a script does inside. Set `WINALOFT_MCP_ASK_BEFORE` to `always` to be asked before every action, or to `never` to turn it off.

To take control back from the agent, move the mouse or press `Ctrl+Alt+Shift+Backspace`. By default this stops `Click`, `Type`, `Scroll` and the other mouse and keyboard tools. While you are just working and have not taken control back, `Click`, `Type` and `Scroll` can still act in the background. It does not stop `BackgroundClick`, `BackgroundType`, `PowerShell` or a command that is already running; start the server with `--control-policy strict` to cover new calls of every tool. Read the [security policy](SECURITY.md) before you allow network access.

## Privacy

Workflows are plain files in `.winaloft-mcp\workflows` in your user folder. A recording never contains what you typed, but the names of buttons and windows can be private too, so look through a workflow before you share it.

**No telemetry.** WinAloft-MCP does not send usage data or crash reports to anyone. The server's only outgoing requests of its own are the web pages an agent opens with `Scrape`. Commands and apps the agent runs can use the network themselves.

Screenshots, screen text and file contents that a tool returns go to your MCP client, which normally passes them to the AI model you use. Keep passwords and other private information off the screen while an agent works.

## Credits

- [Windows-MCP](https://github.com/CursorTouch/Windows-MCP) by Jeomon George and contributors: the code this project is built on (MIT).
- [Python-UIAutomation-for-Windows](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows) by yinkaisheng: the UI Automation wrapper (Apache 2.0).
- [Opensky](https://github.com/saadkamal/opensky) by Saad Kamal and contributors: the ideas for the blue pointer, background clicks and on-screen numbers, and the method that places the numbers, rewritten in Python (MIT).

## License

[MIT](LICENSE.md), except for the UI Automation files listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), which are under Apache 2.0. That file also lists the other projects whose work is included here.

Product names such as Windows, Chrome and WhatsApp belong to their owners and are used only to say what WinAloft-MCP works with.

To contribute, see [CONTRIBUTING.md](CONTRIBUTING.md).

# Security Policy

## Overview

WinAloft-MCP provides powerful automation capabilities that interact directly with your Windows operating system. This document outlines security considerations, best practices, and our commitment to maintaining a secure project.

## ⚠️ CRITICAL WARNING

**READ THIS BEFORE DEPLOYING WINALOFT-MCP**

### Direct Operating System Interaction

WinAloft-MCP is **NOT** a sandboxed or isolated tool. It interacts **directly with your actual Windows operating system** on behalf of the connected LLM agent. This means:

- **Real System Actions**: Every tool call executes real actions on your physical or virtual Windows machine
- **Limited Safety Net**: By default, a window asks you before some risky actions. It goes by names and can miss some, and there is no simulation or preview mode
- **User Permissions**: The MCP server operates on behalf of the user running it

### OAuth access

The built-in `/oauth/authorize` endpoint has no separate user login or consent screen. Anyone with the client ID and secret can complete the OAuth flow and use enabled tools with the Windows account's privileges, potentially taking full control of the PC. Use a unique, high-entropy secret, protect the credentials, and rotate them immediately if exposed. Use TLS and allow only exact, trusted HTTPS callbacks for hosted clients.

Access tokens expire after one hour. The server issues no refresh tokens, so clients must repeat authorization every hour.

### Irreversible and Destructive Changes

Many operations performed by WinAloft-MCP **CANNOT BE UNDONE**:

- **File Deletions**: Files deleted through PowerShell or UI interactions may be permanently lost
- **Data Overwrites**: Text typed with `clear=True` replaces existing content without recovery options
- **System Modifications**: PowerShell commands can modify registry, services, and system configurations
- **Application Actions**: Clicking "Delete", "Yes", or "Confirm" buttons has real consequences
- **No Undo/Rollback**: Unlike text editors or IDEs, most Windows operations don't have an undo feature

### Where NOT to Deploy

**DO NOT** deploy WinAloft-MCP on systems where you cannot tolerate the risk of:

- ❌ Accidental data loss or corruption
- ❌ Unintended system configuration changes
- ❌ Exposure of sensitive information through screenshots
- ❌ Execution of malicious commands if the LLM is compromised
- ❌ Compliance violations in regulated environments

**Specifically, NEVER deploy on:**

- Production servers or workstations
- Systems containing irreplaceable data
- Machines with access to sensitive databases or networks
- Compliance-regulated environments (healthcare, finance, government)
- Shared systems or multi-user environments without explicit consent
- Any system you don't fully control and can't afford to lose

### Recommended Safe Deployment

For safer experimentation and usage, **strongly consider** deploying WinAloft-MCP in:

✅ **Virtual Machines (VMs)**
- Use VMware, VirtualBox, Hyper-V, or similar virtualization platforms
- Take snapshots before each session for easy rollback
- Isolate the VM from production networks
- Limit VM access to non-sensitive resources only

✅ **Sandboxed Environments**
- Windows Sandbox (built into Windows 10/11 Pro/Enterprise)
- Containerized Windows environments
- Dedicated test machines with no production data
- Isolated network segments with restricted access

✅ **Dedicated Test Systems**
- Separate physical machines used only for testing
- Systems with regular backups and disaster recovery plans
- Machines that can be wiped and rebuilt without consequence

### Impact Limitation Strategies

If you must use WinAloft-MCP on a regular system:

1. **Create a Dedicated User Account**: Run the MCP server under a restricted user account with minimal permissions
2. **Regular Backups**: Maintain frequent, verified backups of all important data
3. **Network Isolation**: Disconnect from production networks or use firewall rules
4. **Supervised Operation**: Always monitor the agent's actions in real-time
5. **Disable High-Risk Tools**: Remove or restrict access to PowerShell and other destructive tools
6. **Test First**: Thoroughly test workflows in a safe environment before production use

## Security Considerations

### System Access Level

WinAloft-MCP operates with the same permissions as the user running it. This means:

- **Full System Access**: The MCP server can perform any action that the current user can perform
- **No Sandboxing**: Tools execute directly on your Windows system without isolation
- **Persistent Changes**: Actions taken by the MCP server can permanently modify your system state

### Tool-Specific Security Implications

What each tool can do:

#### **High-Risk Tools** (Potentially Destructive)

| Tool | Description |
|------|-------------|
| **PowerShell** | Runs any PowerShell command, including system changes, file deletion and network access |
| **FileSystem** | Writes, overwrites, moves and deletes files |
| **Registry** | Changes and deletes registry values and keys |
| **Process** | `kill` ends programs, and unsaved work in them is lost |
| **Click**, **BackgroundClick**, **MultiSelect** | Can press any button, including ones that delete, send or pay |
| **Type**, **BackgroundType**, **MultiEdit** | Can overwrite text, for example with `clear=True`, and submit forms |
| **Move** | With `drag=True`, can move files and other items |
| **Shortcut** | Can press destructive shortcuts, such as Delete or Alt+F4 |
| **Workflow** | Runs saved steps; each step passes the same checks as a direct call |

#### **Medium-Risk Tools**

| Tool | Description |
|------|-------------|
| **App** | Starts, resizes and switches between programs |
| **Clipboard** | Reads the clipboard, which can hold private data, or replaces it |
| **Notification** | Shows a Windows notification |
| **Scroll** | Scrolls a window |

#### **Tools That Only Read**

These change nothing on the PC, but what they return goes to the AI model:

| Tool | Description |
|------|-------------|
| **Screenshot**, **Snapshot** | Return the content of the screen, including private information on it |
| **Scrape** | Fetches a web page, so the website sees your IP address |
| **DisplayInventory**, **ShowNumbers**, **Wait**, **WaitFor**, **ControlStatus** | Read the display layout, number the elements, wait, or report who has control |

## Best Practices

### 1. **Run with Least Privilege**

- Use a standard user account, not an administrator account, when possible
- Avoid running WinAloft-MCP with elevated privileges unless absolutely necessary
- Consider creating a dedicated user account for automation tasks

### 2. **Trusted LLM Clients Only**

- Only connect WinAloft-MCP to trusted MCP clients
- Be cautious when using with third-party or experimental LLM applications
- Review the client application's security practices before integration

### 3. **Monitor Tool Usage**

- Regularly review logs to understand what actions are being performed
- Be especially vigilant with high-risk tools (PowerShell, Click, etc.)
- Set up alerts for unexpected or suspicious activity

### 4. **Network Security**

- The default `stdio` transport has no network exposure — prefer it for local use
- HTTP transports (`sse`, `streamable-http`) enforce authentication for any non-loopback bind address; starting without `--auth-key`, `--oauth-client-id/secret`, or `--allow-insecure-remote` on a non-loopback host is refused at startup
- **CORS is disabled by default** — no `Access-Control-Allow-Origin` headers are emitted, so browsers block cross-origin requests via their own Same-Origin Policy; use `--cors-origins` only if you need a browser-based MCP client and restrict it to the specific origin(s) required
- **DNS rebinding protection** is applied automatically — the server validates the `Host` header against the configured bind address so a DNS rebinding attack cannot be used to reach a localhost-bound server from an external site
- Use localhost / loopback binding (`127.0.0.1`) instead of `0.0.0.0` when network-wide access is not required
- Implement firewall rules to restrict access to the MCP server ports
- Never expose the MCP server to the internet without `--auth-key` or OAuth and TLS (`--ssl-certfile`/`--ssl-keyfile`)

### 5. **Data Protection**

- Be aware that **Snapshot** captures screenshots that may contain sensitive information
- **Scrape** may fetch content from untrusted websites. A page can carry text written to steer the AI agent (indirect prompt injection), for example into running commands with PowerShell or writing files. Scrape returns page text inside `<untrusted_web_content>` tags and marks it as data, not instructions, which lowers this risk but cannot remove it: keep your MCP client's confirmation step on for high-risk tools when the agent browses the web
- Avoid using WinAloft-MCP in environments with highly sensitive data
- When handling confidential information, consider turning off `Screenshot` with `--exclude-tools`. `Snapshot` still returns the text on the screen

### 6. **Code Review**

- Review the source code before deployment in production environments
- Audit any custom extensions or modifications
- Keep dependencies up to date to patch known vulnerabilities

### 7. **Backup and Recovery**

- Maintain regular backups before using automation tools
- Test automation workflows in a safe environment first
- Have a recovery plan in case of unintended system changes

## Deployment Recommendations

### **Recommended Use Cases**

- Personal productivity automation on your own machine
- Development and testing environments
- QA automation in isolated test systems
- Controlled demonstrations with supervision

### **Use with Caution**

- Shared workstations or multi-user systems
- Systems with access to production data
- Environments with compliance requirements (HIPAA, PCI-DSS, etc.)
- Automated workflows without human oversight

### **Not Recommended**

- Production servers or critical infrastructure
- Systems handling highly sensitive data (financial, medical, personal)
- Public-facing systems or kiosks
- Environments where destructive actions cannot be tolerated
- Systems without proper backups

## Vulnerability Reporting

We take security vulnerabilities seriously. If you discover a security issue, please follow responsible disclosure practices:

### How to Report

**DO NOT** open a public GitHub issue for security vulnerabilities.

Instead, please report security issues via:

- **GitHub Security Advisories**: Use the [GitHub Security Advisory](https://github.com/souvik-das-tech/winaloft-mcp/security/advisories) feature

### What to Include

Please provide:

- Description of the vulnerability
- Steps to reproduce the issue
- Potential impact assessment
- Suggested fix (if available)
- Your contact information for follow-up

### What Happens Next

This project is maintained by volunteers. Reports are read and answered as soon as possible, and serious problems come first, but no response time is guaranteed.

We will acknowledge your contribution in the security advisory and release notes (unless you prefer to remain anonymous).

## Security Updates

### Staying Informed

- Watch this repository for security announcements

### Update Policy

- Only the latest version on the `main` branch gets security fixes
- Fixes are published in this repository, and serious ones as a GitHub security advisory

## Dependency Security

WinAloft-MCP relies on several third-party libraries. We:

- Use Dependabot to propose dependency updates
- Use `uv` for reproducible dependency management

### Key Dependencies

- **comtypes / uia**: Low-level Windows UIAutomation COM bindings for UI interaction and accessibility-tree traversal
- **FastMCP**: MCP server framework (stdio, SSE, Streamable HTTP transports)
- **Starlette / Uvicorn**: ASGI layer used by the HTTP transports; provides CORS, TrustedHost, and custom auth middleware
- **requests**: HTTP client used by the Scrape tool for web content fetching

## Compliance and Auditing

### Logging

There is no audit log by default. Set `WINALOFT_MCP_AUDIT_LOG` to a file path to record every tool call as a line of JSON; typed text and commands are replaced by their length. See the [reference](docs/REFERENCE.md#audit-log). For compliance-sensitive environments, consider also using Windows Event Logging and monitoring file system and registry changes.

### Data Privacy

- **No telemetry**: WinAloft-MCP does not send usage data or crash reports to anyone.
- **Local log**: The server logs the name, duration and result of each tool call on your computer. Error messages in the log can contain file paths.
- **Tool results**: Screenshots, screen text and file contents that a tool returns go to your MCP client, which normally passes them to the AI model you use.
- **Web requests**: `Scrape` contacts the websites it reads, so they can see your IP address. Commands and apps an agent runs can also use the network.

## Tool Annotations Reference

Tools include security-relevant annotations:

- **readOnlyHint**: `true` if the tool only reads data
- **destructiveHint**: `true` if the tool may perform destructive updates
- **idempotentHint**: `true` if repeated calls have no additional effect
- **openWorldHint**: `true` if the tool interacts with external entities

Refer to `src/winaloft_mcp/__main__.py` and `src/winaloft_mcp/tools/` for complete tool annotations.

## Disclaimer

**USE AT YOUR OWN RISK**

WinAloft-MCP is provided "as is" without warranty of any kind. The maintainers are not responsible for:

- Data loss or system damage caused by tool usage
- Security breaches resulting from improper configuration
- Actions performed by LLM agents using this MCP server
- Compliance violations in regulated environments

Users are solely responsible for:

- Ensuring appropriate use in their environment
- Implementing necessary security controls
- Complying with applicable laws and regulations
- Monitoring and auditing tool usage

## License

This security policy is part of the WinAloft-MCP project, licensed under the MIT License. See [LICENSE](LICENSE.md) for details.
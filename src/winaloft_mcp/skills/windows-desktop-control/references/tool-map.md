# Tool map

One line per tool: what it is for, and what it is not for.

| Tool | Use it for |
|---|---|
| `Screenshot` | Fast look at the desktop, cursor and window summary. |
| `Snapshot` | Desktop state with interactive element labels, scroll areas and browser DOM. |
| `DisplayInventory` | Monitor geometry, DPI and scale. |
| `App` | Launch by Start Menu name, launch an executable with argv, switch to a window, resize it. |
| `Click` | Mouse click by label or coordinates; `clicks=0` hovers. Tries the background first for left and double clicks. |
| `BackgroundClick` | First choice for a left click. Press a control without the mouse or focus, also in a covered window. |
| `BackgroundType` | First choice for text boxes. Type into a text box without the mouse or keyboard, also in a covered window. |
| `ShowNumbers` | Number the clickable elements on screen for the user to pick from. |
| `Type` | Text entry by label or coordinates, optional clear and Enter. Tries the background first. |
| `Scroll` | Wheel input at a target, vertical or horizontal. Tries the background first. |
| `Move` | Pointer movement and drag and drop. |
| `Shortcut` | Key combinations. |
| `MultiSelect` | Multi-select several items (ctrl or successive clicks). |
| `MultiEdit` | Fill several inputs in one call. |
| `WaitFor` | Block until a UI condition holds. |
| `Wait` | Plain delay. |
| `Clipboard` | Read or write clipboard text, list copied files. |
| `Notification` | Toast to the user. Use sparingly. |
| `PowerShell` | Anything a command does better than a GUI: files, processes, services, network, installs. |
| `FileSystem` | read, write, copy, move, delete, list, search, info. |
| `Registry` | Read and write registry values and keys. |
| `Process` | List or kill processes. |
| `Scrape` | Fetch a page as text, or read the active browser tab's DOM. |
| `Workflow` | Save steps and run them again, or record them while the user shows how. |
| `ControlStatus` | Who owns the desktop, and release it. |

Prefer the non-GUI tools for correctness and speed. Every GUI step costs a round trip and a screenshot.

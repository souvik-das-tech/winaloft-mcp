"""The windows for questions and for recording, run as a script in their own process.

Tk needs a thread of its own, and a crash here must not take the server along. What to
show arrives as JSON on stdin; the answer is the exit code.
"""

import ctypes
import json
import os
import sys
import threading
import tkinter as tk

ALLOW, DENY, TIMEOUT = 10, 11, 12
_FONT = "Segoe UI"
_WS_EX_NOACTIVATE = 0x08000000
_GWL_EXSTYLE = -20
_LSFW_LOCK, _LSFW_UNLOCK = 1, 2
_IGNORE_FIRST_MS = 500  # A click already on its way must not answer.


def _window(title: str) -> tk.Tk:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except AttributeError, OSError:
        pass
    # Tk brings a new window to the front while it is laid out. This has to come before.
    ctypes.windll.user32.LockSetForegroundWindow(_LSFW_LOCK)
    root = tk.Tk()
    root.withdraw()
    root.title(title)
    root.attributes("-topmost", True)
    root.resizable(False, False)
    return root


def _show(root: tk.Tk, top: float) -> None:
    """Show the window without taking the keyboard from what the user is typing in."""
    root.update_idletasks()
    x = (root.winfo_screenwidth() - root.winfo_reqwidth()) // 2
    y = int((root.winfo_screenheight() - root.winfo_reqheight()) * top)
    root.geometry(f"+{x}+{y}")
    user32 = ctypes.windll.user32
    user32.GetParent.argtypes = [ctypes.c_void_p]
    user32.GetParent.restype = ctypes.c_void_p
    user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
    user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    frame = user32.GetParent(root.winfo_id())
    style = user32.GetWindowLongW(frame, _GWL_EXSTYLE)
    user32.SetWindowLongW(frame, _GWL_EXSTYLE, style | _WS_EX_NOACTIVATE)
    root.deiconify()
    root.update()
    user32.LockSetForegroundWindow(_LSFW_UNLOCK)


def ask(shown: dict) -> int:
    """Ask for a yes or no. No answer means no."""
    answer = TIMEOUT
    ready = False
    root = _window("WinAloft-MCP")
    root.configure(padx=26, pady=20)

    def finish(value: int) -> None:
        nonlocal answer
        if ready or value == TIMEOUT:
            answer = value
            root.destroy()

    def label(text: str, size: int, **options) -> None:
        pady = options.pop("pady", (0, 6))
        tk.Label(
            root, text=text, font=(_FONT, size), wraplength=520, justify="left", **options
        ).pack(anchor="w", pady=pady)

    root.protocol("WM_DELETE_WINDOW", lambda: finish(DENY))
    label("The AI wants to do this:", 10, fg="#555555")
    label(shown["action"], 14)
    if shown["where"]:
        label(f"in {shown['where']}", 10, fg="#555555")
    if shown["text"]:
        box = tk.Text(
            root, font=(_FONT, 10), width=62, height=min(8, shown["text"].count("\n") + 3)
        )
        box.insert("1.0", shown["text"])
        box.configure(state="disabled", wrap="char", relief="solid", borderwidth=1)
        box.pack(anchor="w", pady=(2, 8))
    if shown["effect"]:
        label(shown["effect"], 10, fg="#b42318")
    countdown = tk.Label(root, font=(_FONT, 9), fg="#555555")
    buttons = tk.Frame(root)
    buttons.pack(anchor="e", pady=(10, 4))
    # takefocus=0: answered by click only, so a key typed elsewhere can't say yes.
    for text, value in (("Don't allow", DENY), ("Allow", ALLOW)):
        tk.Button(
            buttons, text=text, width=13, takefocus=0, font=(_FONT, 10),
            command=lambda value=value: finish(value),
        ).pack(side="left", padx=(8, 0))  # fmt: skip
    countdown.pack(anchor="e")

    def tick(left: int) -> None:
        if left <= 0:
            finish(TIMEOUT)
            return
        countdown.configure(text=f"No answer in {left} s means no")
        root.after(1000, tick, left - 1)

    def arm() -> None:
        nonlocal ready
        ready = True

    tick(int(shown["seconds"]))
    root.after(_IGNORE_FIRST_MS, arm)
    _show(root, 0.33)
    root.bell()
    root.mainloop()
    return answer


def _end_with_server() -> None:
    sys.stdin.buffer.read()
    os._exit(DENY)


def record(shown: dict) -> int:
    """Say that clicks are being recorded, until the user or the server ends it."""
    root = _window("WinAloft-MCP is recording")
    root.configure(padx=14, pady=8, bg="#fff4f2")
    tk.Label(root, text="●", fg="#d92d20", bg="#fff4f2", font=(_FONT, 14)).pack(side="left")
    tk.Label(
        root, bg="#fff4f2", font=(_FONT, 10), justify="left",
        text="Recording the steps you show. What you type is not kept.",
    ).pack(side="left", padx=8)  # fmt: skip
    tk.Button(root, text="Done", width=8, takefocus=0, font=(_FONT, 10), command=root.destroy).pack(
        side="left"
    )
    root.after(int(shown["seconds"]) * 1000, root.destroy)
    threading.Thread(target=_end_with_server, daemon=True).start()
    _show(root, 0.01)
    root.mainloop()
    return ALLOW


if __name__ == "__main__":
    request = json.loads(sys.stdin.buffer.readline())
    sys.exit((record if request["kind"] == "record" else ask)(request))

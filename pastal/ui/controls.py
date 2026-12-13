from __future__ import annotations

import tkinter as tk
from collections.abc import Callable


TITLE_COLOR = "#dfc3c3"
BAR_COLOR = "#e8e8e8"
PANEL_COLOR = "#f5f6f7"
ACCENT = "#0078d4"
INK = "#243447"


def toolbar_button(parent: tk.Widget, icon: str, label: str,
                   command: Callable[[], None] | None, *, accent: bool = False) -> tk.Button:
    background = ACCENT if accent else BAR_COLOR
    button = tk.Button(parent, text=icon, font=("Segoe MDL2 Assets", 12), width=2,
                       relief="flat", borderwidth=0, padx=5, pady=4,
                       background=background, foreground="white" if accent else INK,
                       activebackground="#d6e9fa", activeforeground=INK,
                       disabledforeground="#7a8593", takefocus=command is not None,
                       command=command, state="normal" if command is not None else "disabled")
    tooltip(button, label)
    return button


def tooltip(widget: tk.Widget, label: str) -> None:
    pending: str | None = None
    popup: tk.Toplevel | None = None

    def show() -> None:
        nonlocal pending, popup
        pending = None
        popup = tk.Toplevel(widget)
        popup.overrideredirect(True)
        popup.geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 4}")
        tk.Label(popup, text=label, background=INK, foreground="white",
                 padx=7, pady=4, font=("Segoe UI", 9)).pack()

    def hide(_event: tk.Event) -> None:
        nonlocal pending, popup
        if pending is not None:
            widget.after_cancel(pending)
            pending = None
        if popup is not None:
            popup.destroy()
            popup = None

    def enter(event: tk.Event) -> None:
        nonlocal pending
        hide(event)
        pending = widget.after(500, show)

    widget.bind("<Enter>", enter, add="+")
    for sequence in ("<Leave>", "<ButtonPress>", "<Destroy>"):
        widget.bind(sequence, hide, add="+")

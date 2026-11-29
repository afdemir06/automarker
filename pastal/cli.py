from __future__ import annotations

import sys
from pathlib import Path
import tkinter as tk
from pastal.diagnostics import run_self_check
from pastal.sources.dpe import read_dpe_styles
from pastal.ui.app import MarkerApp


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--dpe-style":
        if len(sys.argv) != 3:
            raise SystemExit('Usage: run_windows.bat --dpe-style "file.dpe"')
        for style, parts in read_dpe_styles(Path(sys.argv[2])).items():
            print(f"\n{style}")
            print(f"{'Piece':<30} {'S':>3} {'X':>3} {'Y':>3} {'Total':>6}")
            for part in parts:
                s, x, y = part.counts
                print(f"{part.name:<30} {s:>3} {x:>3} {y:>3} {s + x + y:>6}")
            s, x, y = map(sum, zip(*(part.counts for part in parts)))
            print(f"{'TOTAL':<30} {s:>3} {x:>3} {y:>3} {s + x + y:>6}")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        base = Path(__file__).resolve().parent.parent / "sample_data"
        result = run_self_check(base / "DENEME.DXF", base / "DENEME.RUL", base / "WSTPRT_SS-E5B5_IMLT_147.plt")
        for k, v in result.items():
            print(f"{k}: {v}")
        return
    root = tk.Tk()
    app = MarkerApp(root)
    root.mainloop()

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path


def parse_plt_summary(path: Path) -> dict:
    text = path.read_text(encoding="ascii", errors="replace")
    commands = Counter(re.findall(r"(?m)^([A-Z]{2})", text))
    coords = []
    for _, body in re.findall(r"(?m)^(PU|PD)([^\r\n]*)", text):
        for x, y in re.findall(r"(-?\d+),(-?\d+)", body):
            coords.append((int(x), int(y)))
    return {
        "bytes": path.stat().st_size,
        "commands": commands,
        "points": len(coords),
        "extent": (
            min(x for x, _ in coords), min(y for _, y in coords),
            max(x for x, _ in coords), max(y for _, y in coords),
        ) if coords else None,
    }

from __future__ import annotations
from pastal.models import Placement
from collections.abc import Iterable

import math
import colorsys


def size_colors(placements: Iterable[Placement], known_sizes: Iterable[int | str]=()) -> dict[str, str]:
    sizes = sorted({str(pl.piece.size) for pl in placements} | {str(size) for size in known_sizes})
    return {
        size: "#%02x%02x%02x" % tuple(round(channel * 255) for channel in
                                     colorsys.hls_to_rgb(index * 0.61803398875 % 1, 0.80, 0.62))
        for index, size in enumerate(sizes)
    }


def size_dividers(placements: list[Placement]) -> list[float]:
    spans = {}
    for pl in placements:
        label = pl.piece.size_group or str(pl.piece.size)
        left, right = spans.get(label, (math.inf, -math.inf))
        spans[label] = min(left, pl.x), max(right, pl.x + pl.shape.width)
    ordered = sorted(spans.values())
    boundary = -math.inf
    result = []
    for left, right in ordered:
        if boundary != -math.inf and left >= boundary - 1e-8:
            result.append((left + boundary) / 2)
        boundary = max(boundary, right)
    return result

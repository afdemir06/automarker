from __future__ import annotations

import math
from dataclasses import replace
from pastal.geometry.collisions import can_place
from pastal.models import Piece, Placement


def snap_drop(candidate: Placement, placements: list[Placement], length: float, width: float, gap: float) -> Placement | None:
    max_x = length - candidate.shape.width
    max_y = width - candidate.shape.height
    if min(max_x, max_y) < -1e-8:
        return None
    max_x, max_y = max(0, max_x), max(0, max_y)
    target_x = min(max(0, candidate.x), max_x)
    target_y = min(max(0, candidate.y), max_y)
    target = replace(candidate, x=target_x, y=target_y)
    if can_place(target, placements, length, width, gap):
        return target

    xs, ys = {0, max_x}, {0, max_y}
    for other in placements:
        if other.instance_no == candidate.instance_no:
            continue
        edge_x = (other.x - candidate.shape.width - gap, other.x + other.shape.width + gap)
        edge_y = (other.y - candidate.shape.height - gap, other.y + other.shape.height + gap)
        xs.update(x for x in edge_x if 0 <= x <= max_x)
        ys.update(y for y in edge_y if 0 <= y <= max_y)
    positions = {(x, target_y) for x in xs} | {(target_x, y) for y in ys}
    # Combine nearby vertical and horizontal edges to cover corners and narrow gaps.
    near_x = sorted(xs, key=lambda x: (abs(x - target_x), x))[:20]
    near_y = sorted(ys, key=lambda y: (abs(y - target_y), y))[:20]
    positions.update((x, y) for x in near_x for y in near_y)
    for x, y in sorted(positions, key=lambda p: (math.dist(p, (candidate.x, candidate.y)), p)):
        trial = replace(candidate, x=x, y=y)
        if can_place(trial, placements, length, width, gap):
            return trial
    return None


def find_copy_position(piece: Piece, kind: str, placements: list[Placement], length: float, width: float, gap: float) -> Placement | None:
    number = max((pl.instance_no for pl in placements), default=0) + 1
    candidate = Placement(piece, number, 0, 0, kind)
    w, h = candidate.shape.width, candidate.shape.height
    if placements:
        last = placements[-1]
        sides = [(last.x + last.shape.width + gap, last.y), (last.x - w - gap, last.y),
                 (last.x, last.y + last.shape.height + gap), (last.x, last.y - h - gap)]
    else:
        sides = []
    xs = {0.0, *(pl.x + pl.shape.width + gap for pl in placements)}
    ys = {0.0, *(pl.y + pl.shape.height + gap for pl in placements)}
    from itertools import chain, product
    for x, y in chain(sides, product(sorted(xs), sorted(ys))):
        trial = replace(candidate, x=x, y=y)
        if can_place(trial, placements, length, width, gap):
            return trial
    return None

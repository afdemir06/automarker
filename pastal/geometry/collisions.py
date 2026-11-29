from __future__ import annotations
from pastal.models import Placement

from pastal.geometry.polygons import edges, point_segment_distance, polygons_overlap


def find_collisions(placements: list[Placement]) -> list[tuple[str, str]]:
    collisions = []
    active = []
    for current in sorted(placements, key=lambda pl: pl.x):
        active = [pl for pl in active if pl.x + pl.shape.width > current.x + 1e-8]
        for other in active:
            if (min(current.y + current.shape.height, other.y + other.shape.height)
                    - max(current.y, other.y) <= 1e-8):
                continue
            if polygons_overlap(current.contour, other.contour):
                collisions.append((placement_label(other), placement_label(current)))
        active.append(current)
    return collisions


def placement_label(placement: Placement) -> str:
    return f"{placement.piece.name} / {placement.piece.size} · {placement.kind}{placement.instance_no} · {placement.angle}°"


def can_place(candidate: Placement, placements: list[Placement], length: float, width: float, gap: float) -> bool:
    right = candidate.x + candidate.shape.width
    top = candidate.y + candidate.shape.height
    if min(candidate.x, candidate.y) < -1e-8 or right > length + 1e-8 or top > width + 1e-8:
        return False
    for other in placements:
        if other.instance_no == candidate.instance_no:
            continue
        if (right + gap <= other.x + 1e-8 or other.x + other.shape.width + gap <= candidate.x + 1e-8
                or top + gap <= other.y + 1e-8 or other.y + other.shape.height + gap <= candidate.y + 1e-8):
            continue
        if polygons_overlap(candidate.contour, other.contour):
            return False
        if gap and any(
            point_segment_distance(point, a, b) < gap - 1e-8
            for source, target in ((candidate.contour, other.contour), (other.contour, candidate.contour))
            for a, b in edges(target) for point in source
        ):
            return False
    return True

from __future__ import annotations
from collections.abc import Sequence

import math
from dataclasses import replace
from pastal.config import ROTATIONS
from pastal.geometry.polygons import simple_contour
from pastal.models import ParseError, Piece, Placement


def unfold_piece(piece: Piece) -> Piece:
    if not piece.guides:
        return piece
    if len(piece.guides) != 1:
        raise ParseError(f"{piece.name}: More than one fold line was found.")
    a, b = piece.guides[0]
    length = math.dist(a, b)
    vertices = piece.vertices
    if length <= 1e-8:
        raise ParseError(f"{piece.name}: The fold line has zero length.")
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    signed = [(x - a[0]) * -uy + (y - a[1]) * ux for x, y in vertices]
    on_fold = [abs(d) <= 0.02 for d in signed]
    starts = [i for i, seam in enumerate(on_fold) if seam and not on_fold[i - 1]]
    if len(starts) != 1 or sum(on_fold) < 2 or (min(signed) < -0.02 and max(signed) > 0.02):
        raise ParseError(f"{piece.name}: The fold line does not match a single outer edge.")
    start = starts[0]
    end = (start + sum(on_fold) - 1) % len(vertices)
    seam = vertices[start], vertices[end]
    if min(math.dist(a, seam[0]) + math.dist(b, seam[1]),
           math.dist(a, seam[1]) + math.dist(b, seam[0])) > 0.04:
        raise ParseError(f"{piece.name}: The fold line endpoints do not match the outer edge.")

    def reflect(point: tuple[float, float]) -> tuple[float, float]:
        x, y = point
        distance = (x - a[0]) * -uy + (y - a[1]) * ux
        return x + 2 * distance * uy, y - 2 * distance * ux

    outer = (vertices[end:] + vertices[:end])[0:len(vertices) - sum(on_fold) + 2]
    full = outer + [reflect(point) for point in reversed(outer[1:-1])]
    if not simple_contour(full):
        raise ParseError(f"{piece.name}: Unfolding did not produce a valid outer contour.")

    def mirror_path(path: Sequence[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
        return tuple(map(reflect, path))

    axis_degrees = math.degrees(math.atan2(uy, ux))
    return replace(
        piece, vertices=full, guides=(),
        inner_paths=tuple(dict.fromkeys((*piece.inner_paths, *map(mirror_path, piece.inner_paths)))),
        drill_points=tuple(dict.fromkeys((*piece.drill_points, *map(reflect, piece.drill_points)))),
        markings=tuple(dict.fromkeys((*piece.markings, *((text, reflect(point), height, 2 * axis_degrees - angle)
                            for text, point, height, angle in piece.markings)))),
    )


def ink_angle(placement: Placement, point: tuple[float, float], angle: int) -> float:
    radians = math.radians(angle)
    anchor = placement.transform(point)
    end = placement.transform((point[0] + math.cos(radians), point[1] + math.sin(radians)))
    degrees = math.degrees(math.atan2(end[1] - anchor[1], end[0] - anchor[0]))
    return (degrees + 90) % 180 - 90


def rotated_copy(placement: Placement) -> Placement:
    if placement.piece.rotation == "None":
        return placement
    angle = (placement.angle + int(placement.piece.rotation)) % 360
    candidate = replace(placement, angle=angle)
    return replace(candidate, x=placement.x + (placement.shape.width - candidate.shape.width) / 2,
                   y=placement.y + (placement.shape.height - candidate.shape.height) / 2)


def rotated_group(members: Sequence[Placement]) -> list[Placement]:
    steps = [pl.piece.rotation for pl in members]
    if "None" in steps:
        raise ValueError("A piece in this group does not allow rotation.")
    degrees = math.lcm(*(int(step) for step in steps))
    left, bottom, right, top = copy_bounds(members)
    cx, cy = (left + right) / 2, (bottom + top) / 2
    radians = math.radians(degrees)
    cosine, sine = math.cos(radians), math.sin(radians)
    if degrees % 90 == 0:
        cosine, sine = round(cosine), round(sine)
    result = []
    for pl in members:
        points = [(cx + (x - cx) * cosine - (y - cy) * sine,
                   cy + (x - cx) * sine + (y - cy) * cosine) for x, y in pl.contour]
        direction = -1 if pl.kind in {"X", "Y"} else 1
        angle = (pl.angle + direction * degrees) % 360
        if angle not in {allowed % 360 for allowed in ROTATIONS[pl.piece.rotation]}:
            raise ValueError(f"{pl.piece.name}: The group rotation is not an allowed angle.")
        result.append(replace(pl, x=min(x for x, _ in points), y=min(y for _, y in points), angle=angle))
    return result


def translate_copies(placements: list[Placement], dx: float, dy: float) -> list[Placement]:
    return [replace(pl, x=pl.x + dx, y=pl.y + dy) for pl in placements]


def copy_bounds(placements: list[Placement]) -> tuple[float, float, float, float]:
    left = min(pl.x for pl in placements)
    bottom = min(pl.y for pl in placements)
    right = max(pl.x + pl.shape.width for pl in placements)
    top = max(pl.y + pl.shape.height for pl in placements)
    return left, bottom, right, top

from __future__ import annotations
from pathlib import Path

import math
import re
from collections import Counter
from dataclasses import replace
from pastal.config import PALETTE, ROTATIONS
from pastal.geometry.collisions import can_place
from pastal.models import Piece, Placement

LEGACY_NO_ROTATION_STEP = "\u0059\u006f\u006b"  # Rotation-step token in earlier SVG exports.


def read_reference(path: Path, pieces: list[Piece]) -> tuple[float, list[tuple[Placement, str | None]]]:
    from xml.etree import ElementTree

    try:
        root = ElementTree.parse(path).getroot()
    except LookupError as exc:
        raise ValueError("The SVG declares an unknown text encoding.") from exc
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Select an SVG saved by this prototype.")
    width_value = root.get("height", "")
    if not width_value.endswith("mm"):
        raise ValueError("SVG fabric width must be in millimetres.")
    width = float(width_value[:-2])
    if not math.isfinite(width) or width <= 0:
        raise ValueError("SVG fabric width is invalid.")
    by_label = {}
    for piece in pieces:
        key = (piece.name, str(piece.size))
        if key in by_label:
            by_label[key] = None
        else:
            by_label[key] = piece
    rows = []
    for group in root.findall("{*}g"):
        title = group.findtext("{*}title", "")
        polygon = group.find("{*}polygon")
        match = re.fullmatch(r"(.+) / (\S+) · ([SXY])\d+ · (-?\d+)°", title)
        if match is None or polygon is None:
            raise ValueError("A piece identifier or contour is missing from the SVG.")
        name, size, kind, angle_text = match.groups()
        piece = by_label.get((name, size))
        if piece is None:
            raise ValueError(f"{name} / {size}: A unique match was not found in the DXF.")
        points = [tuple(map(float, token.split(","))) for token in polygon.get("points", "").split()]
        if not points or any(len(point) != 2 or not all(map(math.isfinite, point)) for point in points):
            raise ValueError(f"{name}: The SVG contour is invalid.")
        angle = int(angle_text) % 360
        if angle % 45:
            raise ValueError(f"{name}: The SVG angle does not match an allowed rotation step.")
        placement = Placement(piece, len(rows) + 1, min(x for x, _ in points),
                              width - max(y for _, y in points), kind, angle)
        if len(points) != len(placement.contour) or any(
            math.dist(actual, (x, width - y)) > 0.002
            for actual, (x, y) in zip(placement.contour, points)
        ):
            raise ValueError(f"{name}: The SVG contour does not match the loaded DXF.")
        step = group.get("data-rotation-step")
        if step == LEGACY_NO_ROTATION_STEP:
            step = "None"
        if step is not None and (step not in ROTATIONS or angle not in {v % 360 for v in ROTATIONS[step]}):
            raise ValueError(f"{name}: The SVG rotation permission is invalid.")
        rows.append((placement, step))
    if not rows or len(rows) > 2000:
        raise ValueError("The SVG must contain 1 to 2,000 pieces.")
    expected = [placement for placement, _ in rows]
    end = max(pl.x + pl.shape.width for pl in expected)
    if any(not can_place(pl, expected, end, width, 0) for pl in expected):
        raise ValueError("The reference SVG contains a collision or fabric-boundary violation.")
    return width, rows


def example_settings(rows: list[tuple[Placement, str | None]]) -> dict[tuple[str, int | str], tuple[int, int, int, str]]:
    settings = {}
    for placement, step in rows:
        key = (placement.piece.block_name, placement.piece.size)
        counts, angles = settings.setdefault(key, (Counter(), set()))
        counts[placement.kind] += 1
        if step is None:
            angles.add(placement.angle)
        else:
            angles.update(angle % 360 for angle in ROTATIONS[step])
    return {
        key: (*(counts[kind] for kind in PALETTE),
              next(step for step, allowed in ROTATIONS.items() if angles <= {v % 360 for v in allowed}))
        for key, (counts, angles) in settings.items()
    }


def matching_reference(rows: list[tuple[Placement, str | None]], pieces: list[Piece],
                       length: float, width: float, gap: float) -> list[Placement] | None:
    selected = {(piece.block_name, piece.size): piece for piece in pieces if any(piece.counts)}
    counts = Counter()
    placements = []
    for original, _ in rows:
        key = (original.piece.block_name, original.piece.size)
        piece = selected.get(key)
        if piece is None or original.angle not in {v % 360 for v in ROTATIONS[piece.rotation]}:
            return None
        counts[key, original.kind] += 1
        placements.append(replace(original, piece=piece))
    if any(counts[key, kind] != count for key, piece in selected.items()
           for kind, count in zip(PALETTE, piece.counts)):
        return None
    if not all(can_place(pl, placements, length, width, gap) for pl in placements):
        return None
    return placements

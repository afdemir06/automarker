from __future__ import annotations
from collections.abc import Iterable, Iterator, Sequence
from typing import TypeAlias

import math
from dataclasses import dataclass
from pastal.config import ROTATIONS
from pastal.geometry.collisions import find_collisions
from pastal.geometry.polygons import edges
from pastal.models import Layout, Piece, Placement, RotatedContour
from pastal.placement.validation import validate_job


STRATEGIES = {
    "Area": lambda piece: -piece.area,
    "Height": lambda piece: -piece.height,
    "Width": lambda piece: -piece.width,
}


@dataclass(frozen=True)
class GroupOption:
    shape: RotatedContour
    offset_x: float
    offset_y: float
    width: float
    height: float

CopySpec: TypeAlias = tuple[str, int, int]
Band: TypeAlias = tuple[float, float, float, float]
Unit: TypeAlias = tuple[Piece, list[CopySpec], list[GroupOption]]
PlanEntry: TypeAlias = tuple[Unit, float, float, GroupOption]


def group_options(piece: Piece, copies: Sequence[CopySpec], gap: float,
                  angles: Iterable[int]) -> Iterator[GroupOption]:
    for angle in angles:
        shape = RotatedContour(piece, angle)
        step_x, step_y = shape.width + gap, shape.height + gap
        coordinates = [(column * step_x, row * step_y) for _, column, row in copies]
        xs, ys = zip(*coordinates)
        yield GroupOption(shape, min(xs), min(ys), max(xs) - min(xs) + shape.width, max(ys) - min(ys) + shape.height)


def create_layout(pieces: list[Piece], fabric_width: float, gap: float) -> Layout:
    active, count = validate_job(pieces, fabric_width, gap)
    units = []
    for piece in active:
        group = ([("S", 0, 0)] if piece.normal else [])
        group += [("X", i, 0) for i in range(1, piece.mirror_x + 1)]
        group += [("Y", 0, i) for i in range(1, piece.mirror_y + 1)]
        for copies, repetitions in ((group, 1), ([("S", 0, 0)], max(0, piece.normal - 1))):
            if not repetitions:
                continue
            options = list(group_options(piece, copies, gap, ROTATIONS[piece.rotation]))
            fitting = [option for option in options if option.height <= fabric_width + 1e-8]
            if not fitting:
                needed = min(option.height for option in options)
                raise ValueError(f"{piece.name} / {piece.size}: Allowed angles require at least {needed:.2f} mm of fabric width.")
            units.extend([(piece, copies, fitting)] * repetitions)

    # Compare multiple orderings and placement scores, including the zero-rotation baseline.
    best = None
    for name, key in STRATEGIES.items():
        ordered = sorted(units, key=lambda unit: key(unit[0]))
        for mode in ("length", "height", "width", "baseline"):
            result = pack_columns(ordered, fabric_width, gap, mode)
            if result is None:
                continue
            length, plan = result
            if best is None or length < best[0] - 1e-8:
                best = length, plan, name

    length, plan, name = best
    if not math.isfinite(length):
        raise ValueError("Layout coordinates exceed the supported numeric range.")
    if count <= 40:
        tightened_length, tightened_plan = tighten_plan(plan, fabric_width, gap)
        if tightened_length < length - 1e-8:
            length, plan = tightened_length, tightened_plan
    if count <= 60:
        length, plan = search_contour_layout(units, plan, length, fabric_width, gap)
    placements = []
    for (piece, copies, _), x, y, option in plan:
        placements.extend(place_group(piece, copies, x, y, option, gap, len(placements)))
    total_area = sum(sum(piece.counts) * piece.area for piece in active)
    return Layout(name, placements, fabric_width, length, total_area,
                  total_area / (fabric_width * length), find_collisions(placements))


def place_group(piece: Piece, copies: Sequence[CopySpec], x: float, y: float,
                option: GroupOption, gap: float, start: int=0) -> list[Placement]:
    step_x, step_y = option.shape.width + gap, option.shape.height + gap
    return [
        Placement(piece, start + index, x + (column * step_x - option.offset_x),
                  y + (row * step_y - option.offset_y), kind, option.shape.angle)
        for index, (kind, column, row) in enumerate(copies, 1)
    ]


def contour_bands(placement: Placement) -> Iterator[tuple[float, float, float, float]]:
    # Each rectangle encloses the part of the contour in one horizontal band.
    contour = placement.contour
    polygon_edges = edges(contour)
    height = placement.shape.height
    levels = [placement.y + height * i / 12 for i in range(13)]
    for bottom, top in zip(levels, levels[1:]):
        xs = [x for x, y in contour if bottom <= y <= top]
        for (x1, y1), (x2, y2) in polygon_edges:
            for level in (bottom, top):
                if (y1 < level < y2) or (y2 < level < y1):
                    xs.append(x1 + (x2 - x1) * (level - y1) / (y2 - y1))
        if xs:
            yield min(xs), max(xs), bottom, top


def first_clear_x(bands: Sequence[Band], fixed_bands: Sequence[Band], y: float, gap: float) -> float:
    blocked = sorted(
        (fixed_left - right - gap, fixed_right - left + gap)
        for left, right, bottom, top in bands
        for fixed_left, fixed_right, fixed_bottom, fixed_top in fixed_bands
        if top + y + gap > fixed_bottom and fixed_top + gap > bottom + y
        and fixed_right - left + gap > 0
    )
    x = 0.0
    for low, high in blocked:
        if low >= x:
            break
        x = max(x, high)
    return x


def search_contour_layout(units: list[Unit], best_plan: list[PlanEntry], best_length: float,
                          fabric_width: float, gap: float) -> tuple[float, list[PlanEntry]]:
    # Keep the previous solution as a fallback. Search both fabric axes and
    # cache each local contour envelope for reuse at different coordinates.
    y_steps = 8 if len(units) <= 24 else 4
    orders = [
        sorted(units, key=lambda unit: -unit[0].area * len(unit[1])),
        sorted(units, key=lambda unit: -next(group_options(unit[0], unit[1], gap, (0,))).width),
    ]
    if len(units) <= 24:
        orders.append(sorted(units, key=lambda unit: -next(group_options(unit[0], unit[1], gap, (0,))).height))
        orders.append(list(reversed(orders[0])))
    attempts = [(order, False) for order in orders]
    if any(unit[0].rotation != "None" for unit in units):
        attempts += [(order, True) for order in orders]
    for order, fixed_angles in attempts:
        cache = {}
        fixed = []
        extents = []
        plan = []
        length = 0.0
        for unit in order:
            piece, copies, allowed_options = unit
            if id(unit) not in cache:
                options = []
                for option in allowed_options:
                    if (fixed_angles and option.shape.angle) or option.width > best_length + 1e-8:
                        continue
                    bands = [band for pl in place_group(piece, copies, 0, 0, option, gap)
                             for band in contour_bands(pl)]
                    options.append((option, bands))
                cache[id(unit)] = options
            selected = None
            for option, bands in cache[id(unit)]:
                free_y = max(0.0, fabric_width - option.height)
                positions = {free_y * i / y_steps for i in range(y_steps + 1)}
                for bottom, top in extents:
                    if 0 <= top + gap <= free_y:
                        positions.add(top + gap)
                    if 0 <= bottom - option.height - gap <= free_y:
                        positions.add(bottom - option.height - gap)
                # Bound refinement cost on long layouts.
                if len(positions) > 16:
                    ordered = sorted(positions)
                    positions = {ordered[i * (len(ordered) - 1) // 15] for i in range(16)}
                for y in sorted(positions):
                    x = first_clear_x(bands, fixed, y, gap)
                    end = x + option.width
                    score = (max(length, end), end, y, abs(option.shape.angle))
                    if selected is None or score < selected[0]:
                        selected = score, x, y, option, bands
            if selected is None or selected[0][0] >= best_length - 1e-8:
                break
            (length, *_), x, y, option, bands = selected
            plan.append((unit, x, y, option))
            extents.append((y, y + option.height))
            fixed.extend((left + x, right + x, bottom + y, top + y)
                         for left, right, bottom, top in bands)
        else:
            best_length, best_plan = length, plan
    return best_length, best_plan


def tighten_plan(plan: list[PlanEntry], fabric_width: float, gap: float) -> tuple[float, list[PlanEntry]]:
    # Try every permitted angle at the existing Y origins. Conservative band
    # bounds allow interlocking silhouettes while protecting the configured gap.
    fixed_bands = []
    tightened = []
    length = 0.0
    for unit, _, y, _ in sorted(plan, key=lambda entry: (entry[1], entry[2])):
        piece, copies, options = unit
        candidates = []
        for option in options:
            if y + option.height > fabric_width + 1e-8:
                continue
            bands = [band for pl in place_group(piece, copies, 0, y, option, gap)
                     for band in contour_bands(pl)]
            x = first_clear_x(bands, fixed_bands, 0, gap)
            candidates.append((x + option.width, x, option, bands))
        end, x, option, bands = min(candidates, key=lambda candidate: candidate[0])
        fixed_bands.extend((left + x, right + x, bottom, top) for left, right, bottom, top in bands)
        tightened.append((unit, x, y, option))
        length = max(length, end)
    return length, tightened


def pack_columns(units: list[Unit], fabric_width: float, gap: float,
                 mode: str) -> tuple[float, list[PlanEntry]] | None:
    plan = []
    x = y = column_width = 0.0
    for unit in units:
        _, _, options = unit
        candidates = []
        for option in options:
            if mode == "baseline" and option.shape.angle:
                continue
            fits = y + option.height <= fabric_width + 1e-8
            next_x, next_y = (x, y) if fits else (x + column_width + gap, 0.0)
            width = max(column_width, option.width) if fits else option.width
            end = next_x + width
            penalty = 0 if fits else 1
            if mode == "height":
                score = penalty, next_y + option.height, end
            elif mode == "width":
                score = penalty, end, option.width
            else:
                score = end, penalty, next_y + option.height
            candidates.append((score, next_x, next_y, width, option))
        if not candidates:
            return None
        _, x, y, column_width, option = min(candidates, key=lambda candidate: candidate[0])
        plan.append((unit, x, y, option))
        y += option.height + gap
    return x + column_width, plan

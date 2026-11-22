from __future__ import annotations

import math
import random
from threading import Event
import time
from dataclasses import replace
from pastal.config import INDEPENDENT_COPY_LIMIT, PALETTE, ROTATIONS
from pastal.geometry.collisions import can_place, find_collisions
from pastal.models import Layout, Placement
from pastal.placement.packing import contour_bands, create_layout, first_clear_x
from pastal.placement.validation import validate_job
from pastal.svg.reference import matching_reference


def refine_reference(placements, width, gap, *, locked=frozenset(), preserve_angles=False,
                     deadline=math.inf, stopped=lambda: False, passes=2, steps=96):
    result = list(placements)
    if len(result) > 40:
        return result
    variants = {}
    for pl in placements:
        if pl.instance_no in locked:
            continue
        variants[pl.instance_no] = [
            (shape, list(contour_bands(shape)))
            for angle in ((pl.angle,) if preserve_angles else ROTATIONS[pl.piece.rotation])
            for shape in (replace(pl, x=0, y=0, angle=angle),)
            if shape.shape.height <= width + 1e-8
        ]
    for _ in range(passes):
        changed = False
        order = sorted(range(len(result)), key=lambda index: -(result[index].x + result[index].shape.width))
        for index in order:
            original = result[index]
            if original.instance_no in locked:
                continue
            if stopped() or time.monotonic() >= deadline:
                return result
            others = result[:index] + result[index + 1:]
            fixed_bands = [band for other in others for band in contour_bands(other)]
            best = original
            right = original.x + original.shape.width
            for shape, bands in variants[original.instance_no]:
                height = shape.shape.height
                free_y = max(0.0, width - height)
                positions = {0, free_y, min(original.y, free_y)}
                positions.update(i * free_y / steps for i in range(steps + 1))
                positions.update(y for other in others for y in
                                 (other.y + other.shape.height + gap, other.y - height - gap)
                                 if 0 <= y <= free_y)
                for y in sorted(positions):
                    if stopped() or time.monotonic() >= deadline:
                        return result
                    x = first_clear_x(bands, fixed_bands, y, gap)
                    end = x + shape.shape.width
                    if end >= right - 1e-7:
                        continue
                    candidate = replace(shape, x=x, y=y)
                    if can_place(candidate, others, right, width, gap):
                        best, right = candidate, end
            if best is not original:
                result[index] = best
                changed = True
        if not changed:
            break
    return result


def layout_from_placements(name, placements, width):
    extent = max(pl.x + pl.shape.width for pl in placements)
    area = sum(pl.piece.area for pl in placements)
    return Layout(name, placements, width, extent, area, area / (extent * width), find_collisions(placements))


class SearchControl:
    def __init__(self, seconds):
        self.started = time.monotonic()
        self.deadline = self.started + seconds
        self.stop = Event()
        self.attempts = 0
        self.best = None

    def remaining(self):
        return max(0.0, self.deadline - time.monotonic())

    def publish(self, layout, links=()):
        if layout is None or layout.collisions:
            return
        previous = self.best[0] if self.best else None
        if (previous is None or layout.used_length < previous.used_length - 1e-8
                or layout.utilization > previous.utilization + 1e-10):
            self.best = layout, tuple(links)


def search_independent(placements, length, width, gap, seconds, incumbent=None,
                       locked=frozenset(), preserve_angles=False, control=None, on_best=None):
    """Search copy order and contour contact levels, retaining only valid improvements."""
    if len(placements) > INDEPENDENT_COPY_LIMIT or seconds <= 0:
        return incumbent
    deadline = min(time.monotonic() + seconds, control.deadline if control else math.inf)
    stopped = control.stop.is_set if control else lambda: False
    rng = random.Random(902)
    fixed = [pl for pl in placements if pl.instance_no in locked]
    fixed_right = max((pl.x + pl.shape.width for pl in fixed), default=0)
    fixed_bands = [band for pl in fixed for band in contour_bands(pl)]
    variants = []
    min_length = max(fixed_right, sum(pl.piece.area for pl in placements) / width)
    for original in placements:
        if stopped() or time.monotonic() >= deadline:
            return incumbent
        if original.instance_no in locked:
            continue
        options = []
        angles = (original.angle,) if preserve_angles else ROTATIONS[original.piece.rotation]
        for angle in angles:
            shape = replace(original, x=0, y=0, angle=angle)
            if shape.shape.height <= width + 1e-8:
                options.append((shape, list(contour_bands(shape))))
        if not options:
            return incumbent
        variants.append(options)
        min_length = max(min_length, min(pl.shape.width for pl, _ in options))
    if not variants:
        return incumbent

    large = len(placements) > 60
    dense = len(placements) > 140
    grid_steps = 5 if dense else 12 if large else 24
    contact_limit = 9 if dense else 25
    attempt = 0
    while time.monotonic() < deadline and not stopped():
        if incumbent is not None and not incumbent.collisions and incumbent.used_length <= min_length + 1e-7:
            return incumbent
        if control:
            control.attempts += 1
        limit = incumbent.used_length if incumbent is not None else length + 1e-7

        def priority(options):
            shape = options[0][0]
            weight = (shape.piece.area, shape.shape.width ** 2, shape.shape.height ** 2)[attempt % 3]
            spread = 1.5 if attempt < 24 else (1.18, 1.8, 2.3)[(attempt // 8) % 3]
            return -weight * (rng.uniform(.65, spread) if attempt >= 6 else 1)

        placed = list(fixed)
        bands = list(fixed_bands)
        right = fixed_right
        for options in sorted(variants, key=priority):
            best = None
            for shape, profile in options:
                free_y = max(0, width - shape.shape.height)
                height = shape.shape.height
                positions = {i * free_y / grid_steps for i in range(grid_steps + 1)}
                for other in placed:
                    bottom, top = other.y, other.y + other.shape.height
                    positions.update(y for y in (bottom, top + gap, bottom - height - gap, top - height)
                                     if 0 <= y <= free_y)
                    if attempt >= 12 and not large:
                        vertices = other.contour[::max(1, len(other.contour) // 5)]
                        positions.update(y for _, edge in vertices
                                         for y in (edge + gap, edge - height - gap)
                                         if 0 <= y <= free_y)
                if large and len(positions) > contact_limit:
                    levels = sorted(positions)
                    positions = {levels[i * (len(levels) - 1) // (contact_limit - 1)]
                                 for i in range(contact_limit)}
                for y in sorted(positions):
                    if time.monotonic() >= deadline or stopped():
                        return incumbent
                    x = first_clear_x(profile, bands, y, gap)
                    end = x + shape.shape.width
                    if attempt < 24 or attempt % 3 == 0:
                        score = (end, y if attempt % 2 == 0 else -y)
                    else:
                        score = (max(right, end), abs(y - free_y * ((attempt % 7) / 6)), end)
                    if end < limit - 1e-8 and (best is None or score < best[0]):
                        best = score, shape, x, y, profile
            if best is None:
                break
            _, shape, x, y, profile = best
            placed.append(replace(shape, x=x, y=y))
            bands.extend((left + x, edge + x, bottom + y, top + y)
                         for left, edge, bottom, top in profile)
            right = max(right, x + shape.shape.width)
        else:
            if right < limit - 1e-8 and all(can_place(pl, placed, length, width, gap) for pl in placed):
                incumbent = layout_from_placements("Kontur araması", placed, width)
                if on_best:
                    on_best(incumbent)
        attempt += 1
        if incumbent is not None and not incumbent.collisions and len(placements) <= 40 and attempt % 9 == 0:
            refined = refine_reference(incumbent.placements, width, gap, locked=locked,
                                       preserve_angles=preserve_angles, deadline=deadline,
                                       stopped=stopped, passes=1, steps=36)
            end = max(pl.x + pl.shape.width for pl in refined)
            if end < incumbent.used_length - 1e-7 and all(
                can_place(pl, refined, length, width, gap) for pl in refined
            ):
                incumbent = layout_from_placements("Kontur sıkıştırma", refined, width)
                if on_best:
                    on_best(incumbent)
    return incumbent


def create_benchmarked_layout(pieces, length, width, gap, reference=None, search_seconds=0, control=None,
                              on_best=None):
    pieces, count = validate_job(pieces, width, gap)
    matched = None
    if reference is not None and abs(reference[0] - width) <= 1e-8:
        matched = matching_reference(reference[1], pieces, length, width, gap)
    candidates = []
    if matched:
        refined = refine_reference(matched, width, gap,
                                   deadline=control.deadline if control else math.inf,
                                   stopped=control.stop.is_set if control else lambda: False)
        candidates.append(layout_from_placements("Örnekten iyileştirildi", refined, width))
    try:
        automatic = create_layout(pieces, width, gap)
    except ValueError:
        if not candidates and not (0 < search_seconds and count <= INDEPENDENT_COPY_LIMIT):
            raise
    else:
        if not automatic.collisions and all(
            can_place(pl, automatic.placements, length, width, gap) for pl in automatic.placements
        ):
            candidates.append(automatic)
    best = min(candidates, key=lambda layout: layout.used_length, default=None)
    if best is not None and on_best:
        on_best(best)
    if search_seconds > 0 and count <= INDEPENDENT_COPY_LIMIT:
        copies = []
        for piece in pieces:
            for kind, quantity in zip(PALETTE, piece.counts):
                for _ in range(quantity):
                    copies.append(Placement(piece, len(copies) + 1, 0, 0, kind))
        best = search_independent(copies, length, width, gap, search_seconds,
                                  incumbent=best, control=control, on_best=on_best)
    if best is None:
        raise ValueError("Kumaş boyu içinde çakışmasız bir pastal bulunamadı.")
    return best, bool(matched)

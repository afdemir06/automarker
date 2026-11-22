from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import replace
from pastal.config import PALETTE, ROTATIONS
from pastal.geometry.collisions import can_place
from pastal.models import Placement


def read_reference(path, pieces):
    from xml.etree import ElementTree

    root = ElementTree.parse(path).getroot()
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Prototipten kaydedilmiş bir SVG seçin.")
    width_value = root.get("height", "")
    if not width_value.endswith("mm"):
        raise ValueError("SVG kumaş eni mm cinsinden olmalı.")
    width = float(width_value[:-2])
    if not math.isfinite(width) or width <= 0:
        raise ValueError("SVG kumaş eni geçersiz.")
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
            raise ValueError("SVG içindeki kalıp kimliği veya konturu eksik.")
        name, size, kind, angle_text = match.groups()
        piece = by_label.get((name, size))
        if piece is None:
            raise ValueError(f"{name} / {size}: DXF içinde tek bir eşleşme bulunamadı.")
        points = [tuple(map(float, token.split(","))) for token in polygon.get("points", "").split()]
        if not points or any(len(point) != 2 or not all(map(math.isfinite, point)) for point in points):
            raise ValueError(f"{name}: SVG konturu geçersiz.")
        angle = int(angle_text) % 360
        if angle % 45:
            raise ValueError(f"{name}: SVG açısı desteklenen dönüş adımlarına uymuyor.")
        placement = Placement(piece, len(rows) + 1, min(x for x, _ in points),
                              width - max(y for _, y in points), kind, angle)
        if len(points) != len(placement.contour) or any(
            math.dist(actual, (x, width - y)) > 0.002
            for actual, (x, y) in zip(placement.contour, points)
        ):
            raise ValueError(f"{name}: SVG konturu yüklü DXF ile eşleşmiyor.")
        step = group.get("data-rotation-step")
        if step is not None and (step not in ROTATIONS or angle not in {v % 360 for v in ROTATIONS[step]}):
            raise ValueError(f"{name}: SVG dönüş izni geçersiz.")
        rows.append((placement, step))
    if not rows or len(rows) > 2000:
        raise ValueError("SVG içinde 1–2.000 kalıp olmalı.")
    expected = [placement for placement, _ in rows]
    end = max(pl.x + pl.shape.width for pl in expected)
    if any(not can_place(pl, expected, end, width, 0) for pl in expected):
        raise ValueError("Örnek SVG çakışma veya kumaş sınırı ihlali içeriyor.")
    return width, rows


def example_settings(rows):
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


def matching_reference(rows, pieces, length, width, gap):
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

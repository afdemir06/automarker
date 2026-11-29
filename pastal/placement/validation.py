from __future__ import annotations

import math
import re
from pastal.config import ROTATIONS
from pastal.models import Piece


def validate_job(pieces: list[Piece], fabric_width: float, gap: float) -> tuple[list[Piece], int]:
    if not math.isfinite(fabric_width) or fabric_width <= 0:
        raise ValueError("Fabric width must be finite and positive.")
    if not math.isfinite(gap) or gap < 0:
        raise ValueError("Gap must be finite and nonnegative.")
    for piece in pieces:
        if any(type(value) is not int or value < 0 for value in piece.counts):
            raise ValueError(f"{piece.name} / {piece.size}: S, X, and Y must be nonnegative integers.")
        if piece.rotation not in ROTATIONS:
            raise ValueError(f"{piece.name}: The rotation selection is invalid.")
    active = [piece for piece in pieces if any(piece.counts)]
    count = sum(sum(piece.counts) for piece in active)
    if not count:
        raise ValueError("There are no pieces to place. Enter at least one S, X, or Y quantity.")
    if count > 2000:
        raise ValueError("This prototype handles at most 2,000 copies in one layout.")

    for piece in active:
        if piece.source_classes and piece.grainline is None:
            continue
        if piece.grainline is None:
            raise ValueError(f"{piece.name}: Exactly one layer 7 grainline candidate is required.")
        (ax, ay), (bx, by) = piece.grainline
        if abs(ay - by) > 1e-8 or abs(ax - bx) <= 1e-8:
            raise ValueError(f"{piece.name}: The source grainline candidate is not horizontal or has zero length.")
    return active, count


def fabric_length_mm(value: str) -> float:
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", value.strip()):
        raise ValueError("Enter fabric length as a number in metres.")
    metres = float(value.replace(",", "."))
    if not 1 <= metres <= 100:
        raise ValueError("Fabric length must be between 1 and 100 metres.")
    return metres * 1000


def duration_from_minutes(raw: str) -> int:
    if not re.fullmatch(r"[0-9]+", raw.strip()):
        raise ValueError("Placement time must be an integer from 1 to 60 minutes.")
    minutes = int(raw)
    if not 1 <= minutes <= 60:
        raise ValueError("Placement time must be between 1 and 60 minutes.")
    return minutes * 60

from __future__ import annotations
from typing import Any

import re
from collections import Counter
from dataclasses import replace
from pastal.config import PALETTE, ROTATIONS
from pastal.models import Piece, Placement


def restore_source_selection(pieces: list[Piece], previous_pieces: list[Piece],
                             included_rows: set[int], same_source: bool) -> tuple[list[Piece], set[int]]:
    """Keep user choices only when the same DXF is reloaded."""
    key = lambda piece: (piece.block_name, piece.name, piece.size)
    previous = {key(piece): (*piece.counts, piece.rotation) for piece in previous_pieces} if same_source else {}
    picked = {key(previous_pieces[row]) for row in included_rows} if same_source else set()
    for piece in pieces:
        piece.normal, piece.mirror_x, piece.mirror_y, piece.rotation = previous.get(
            key(piece), (1, 0, 0, "None"))
    selected = {row for row, piece in enumerate(pieces) if key(piece) in picked}
    return pieces, selected


def restore_reference_selection(pieces: list[Piece], included_rows: set[int],
                                settings: dict) -> tuple[list[Piece], set[int]]:
    """Apply SVG quantities when the user has not selected any pieces yet."""
    if included_rows:
        return pieces, included_rows
    selected = set()
    for row, piece in enumerate(pieces):
        key = (piece.block_name, piece.size)
        if key in settings:
            piece.normal, piece.mirror_x, piece.mirror_y, piece.rotation = settings[key]
            selected.add(row)
    return pieces, selected


def card_inventory(pieces: list[Piece], included_rows: set[int]) -> list:
    columns = {}
    for row in sorted(included_rows):
        piece = pieces[row]
        for kind, count in zip(PALETTE, piece.counts):
            for copy in range(count):
                columns.setdefault((piece.name, kind), {}).setdefault(copy, []).append((row, copy))
    return [(name, kind, slots) for (name, kind), copies in columns.items() for slots in copies.values()]


def card_group_marks(workspace: list[Placement], links: list[frozenset[int]],
                     returned: list[tuple[Placement, ...]]) -> set[tuple[tuple[str, int | str, str], int]]:
    linked_ids = set().union(*links)
    counts = Counter()
    marks = set()
    for pl in sorted(workspace, key=lambda pl: pl.instance_no):
        key = inventory_key(pl.piece, pl.kind)
        if pl.instance_no in linked_ids:
            marks.add((key, counts[key]))
        counts[key] += 1
    for group in returned:
        for pl in group:
            key = inventory_key(pl.piece, pl.kind)
            marks.add((key, counts[key]))
            counts[key] += 1
    return marks


def card_slot(columns: list, column: int, line: int) -> tuple[int, str, int] | None:
    if not 0 <= column < len(columns):
        return None
    _, kind, slots = columns[column]
    if not 0 <= line < len(slots):
        return None
    row, ordinal = slots[line]
    return row, kind, ordinal


def inventory_key(piece: Piece, kind: str) -> tuple[str, int | str, str]:
    return piece.block_name, piece.size, kind


def rebuild_inventory(pieces: list[Piece], groups: list[tuple[Placement, ...]]) -> tuple[list[Placement], list[frozenset[int]]]:
    available = {inventory_key(piece, kind): [piece, count] for piece in pieces
                 for kind, count in zip(PALETTE, piece.counts) if count}
    copies = []
    links = []
    for members in groups:
        ids = set()
        for member in members:
            key = inventory_key(member.piece, member.kind)
            if key not in available or not available[key][1]:
                raise ValueError("Linked-group quantities do not match the selected pieces. Unlink the group first.")
            piece = available[key][0]
            allowed = {angle % 360 for angle in ROTATIONS[piece.rotation]}
            if member.angle % 360 not in allowed:
                raise ValueError("Current linked-group angles do not match the new rotation permissions.")
            available[key][1] -= 1
            number = len(copies) + 1
            copies.append(replace(member, instance_no=number, piece=piece))
            ids.add(number)
        links.append(frozenset(ids))
    for (_, _, kind), (piece, amount) in available.items():
        for _ in range(amount):
            copies.append(Placement(piece, len(copies) + 1, 0, 0, kind))
    return copies, links


def small_copy_ids(placements: list[Placement]) -> set[int] | None:
    names = ("ON", "ARKA", "KOL", "ROBA", "SAG", "SOL")
    parts = [(pl, re.split(r"[^A-Z0-9]+", pl.piece.name.upper().translate(
        str.maketrans("\u00d6\u00dc\u015e\u011e\u00c7\u0130", "OUSGCI")))) for pl in placements]
    primary = [pl for pl, tokens in parts
               if any(token.startswith(names) and not token.startswith("ONLUK") for token in tokens)]
    if not primary:
        return None
    main_ids = {pl.instance_no for pl in primary}
    limit = min(pl.piece.area for pl in primary)
    return {pl.instance_no for pl in placements
            if pl.instance_no not in main_ids and pl.piece.area < limit - 1e-8}

from __future__ import annotations
from collections.abc import Callable

from dataclasses import replace
from pastal.models import Layout, Piece, Placement
from pastal.placement.search import SearchControl, create_benchmarked_layout, layout_from_placements


def create_grouped_layout(pieces: list[Piece], length: float, width: float, gap: float,
                          reference: tuple[float, list[tuple[Placement, str | None]]] | None=None,
                          search_seconds: float=0, control: SearchControl | None=None,
                          on_best: Callable[[Layout], None] | None=None) -> tuple[Layout, bool]:
    if not any(piece.size_group or piece.part_group for piece in pieces):
        return create_benchmarked_layout(pieces, length, width, gap, reference, search_seconds, control, on_best)
    size_blocks = {}
    for piece in pieces:
        part_blocks = size_blocks.setdefault(piece.size_group, {})
        part_blocks.setdefault(piece.part_group, []).append(piece)
    blocks = [block for part_blocks in size_blocks.values() for block in part_blocks.values()]
    results = [None] * len(blocks)

    def combined() -> Layout | None:
        if any(layout is None for layout in results):
            return None
        offset = 0.0
        placements = []
        for layout in results:
            start = len(placements)
            placements.extend(replace(pl, x=pl.x + offset, instance_no=start + index)
            for index, pl in enumerate(layout.placements, 1))
            offset += layout.used_length + gap
        if offset - gap <= length + 1e-8:
            return layout_from_placements("Grouped layout", placements, width)
        return None

    if on_best:
        for index, block in enumerate(blocks):
            try:
                results[index], _ = create_benchmarked_layout(block, length, width, gap)
            except ValueError:
                pass
        initial = combined()
        if initial:
            on_best(initial)
    for index, block in enumerate(blocks):
        budget = control.remaining() / (len(blocks) - index) if control else search_seconds / len(blocks)

        def publish_block(candidate: Layout) -> None:
            results[index] = candidate
            overall = combined()
            if overall and on_best:
                on_best(overall)

        if budget <= 0 and results[index] is not None:
            continue
        results[index], _ = create_benchmarked_layout(block, length, width, gap, search_seconds=budget,
                                                      control=control, on_best=publish_block if on_best else None)
    final = combined()
    if final is None:
        raise ValueError("Group blocks do not fit within the selected fabric length.")
    return final, False

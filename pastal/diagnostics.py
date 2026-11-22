from __future__ import annotations

from collections import Counter
from pathlib import Path
from pastal.geometry.transforms import unfold_piece
from pastal.placement.packing import create_layout
from pastal.sources.dxf import parse_dxf
from pastal.sources.plt import parse_plt_summary
from pastal.sources.rul import parse_rul


def run_self_check(dxf_path: Path, rul_path: Path, plt_path: Path) -> dict:
    pieces, labels, diag = parse_dxf(dxf_path)
    rul = parse_rul(rul_path)
    plt = parse_plt_summary(plt_path)
    expected_ids = set(rul.rules)
    sample_idx = rul.sizes.index(rul.sample_size)
    sample_zero = all(abs(v[2 * sample_idx]) < 1e-8 and abs(v[2 * sample_idx + 1]) < 1e-8 for v in rul.rules.values())
    pieces = [unfold_piece(piece) for piece in pieces]
    pieces[0].normal, pieces[0].mirror_x, pieces[0].mirror_y = 2, 2, 2
    pieces[0].rotation = "90"
    layout = create_layout(pieces, 1500.0, 5.0)
    return {
        "pieces": len(pieces),
        "dxf_blocks": diag["block_count"],
        "layer1_closed": diag["closed_layer1_contours"],
        "outer_vertices": diag["all_vertices"],
        "mapped_outer_vertices": diag["mapped_outer_vertices"],
        "unmapped_outer_vertices": diag["unmapped_outer_vertices"],
        "rul_rules": len(rul.rules),
        "rul_sizes": rul.sizes,
        "sample_size": rul.sample_size,
        "rul_dxf_ids_match": expected_ids == labels,
        "sample_deltas_zero": sample_zero,
        "plt_bytes": plt["bytes"],
        "plt_points": plt["points"],
        "layout_pieces": len(layout.placements),
        "rotation_counts": dict(Counter(pl.angle for pl in layout.placements)),
        "layout_counts": dict(Counter(pl.kind for pl in layout.placements)),
        "layout_length_mm": layout.used_length,
        "layout_collisions": len(layout.collisions),
    }

"""Compatibility entry point for the Pastal prototype."""

import sys
import time
import traceback
from pastal.config import APP_TITLE, SAMPLE_SIZE_ONLY_NOTE, ROTATIONS, INDEPENDENT_COPY_LIMIT, EDITABLE_FIELDS, PALETTE, CARD_WIDTH, CARD_HEADER, CARD_ROW
from pastal.models import Piece, RulData, RotatedContour, Placement, Layout, DpeMarker, ParseError, StylePart, DpeStyleJob
from pastal.sources.dpe import read_dpe_styles, dpe_preview_entries, read_dpe_marker, match_style_preview, load_dpe_style_jobs, build_style_pieces
from pastal.sources.dxf import parse_dxf
from pastal.sources.rul import parse_rul
from pastal.sources.plt import parse_plt_summary
from pastal.geometry.polygons import polygon_area, edges, simple_contour, polygons_overlap, point_segment_distance
from pastal.geometry.transforms import unfold_piece, ink_angle, rotated_copy, rotated_group, translate_copies, copy_bounds
from pastal.geometry.collisions import find_collisions, placement_label, can_place
from pastal.placement.validation import validate_job, fabric_length_mm, duration_from_minutes
from pastal.placement.packing import STRATEGIES, GroupOption, group_options, create_layout, place_group, contour_bands, first_clear_x, search_contour_layout, tighten_plan, pack_columns
from pastal.placement.search import refine_reference, layout_from_placements, SearchControl, search_independent, create_benchmarked_layout
from pastal.placement.grouping import create_grouped_layout
from pastal.workspace.inventory import card_inventory, card_group_marks, card_slot, inventory_key, rebuild_inventory, small_copy_ids
from pastal.workspace.editing import snap_drop, find_copy_position
from pastal.workspace.groups import group_proxy, snap_group, compound_search
from pastal.svg.reference import read_reference, example_settings, matching_reference
from pastal.svg.export import save_svg
from pastal.visuals import size_colors, size_dividers
from pastal.diagnostics import run_self_check
from pastal.ui.app import MarkerApp
from pastal.cli import main


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        if sys.stdout.isatty():
            input("Press Enter to exit...")
        raise

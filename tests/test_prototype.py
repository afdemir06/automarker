from typing import Any
import logging
import math
import struct
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from xml.etree import ElementTree
from zipfile import ZIP_LZMA, ZipFile
from pastal.cli import configure_logging
from pastal.sources.dpe import load_dpe_source
from pastal.sources.dxf_rul import load_dxf_rul
from pastal.ui.search_dialog import UNEXPECTED_ERROR
from pastal.workspace.inventory import restore_reference_selection, restore_source_selection
from assyst_marker_prototype import (
    ROTATIONS, DpeStyleJob, MarkerApp, Placement, SearchControl, StylePart, build_style_pieces, can_place,
    card_group_marks, card_inventory, card_slot, compound_search, inventory_key, rebuild_inventory,
    rotated_group, size_dividers, small_copy_ids, snap_group,
    create_benchmarked_layout, create_grouped_layout, create_layout,
    ParseError, duration_from_minutes, example_settings, fabric_length_mm, layout_from_placements, matching_reference,
    read_dpe_marker, read_dpe_styles, read_reference,
    search_independent,
    find_collisions, find_copy_position, parse_dxf, parse_plt_summary, parse_rul, polygon_area,
    polygons_overlap, rotated_copy, save_svg, simple_contour, snap_drop, unfold_piece,
)

BASE = Path(__file__).resolve().parent.parent / "sample_data"

class PrototypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source_pieces, cls.labels, cls.diag = parse_dxf(BASE / "DENEME.DXF")
        cls.rul = parse_rul(BASE / "DENEME.RUL")

    def setUp(self) -> None:
        self.pieces = [replace(piece) for piece in self.source_pieces]

    def test_piece_and_block_counts(self) -> None:
        self.assertEqual(len(self.pieces), 12)
        self.assertEqual(self.diag["block_count"], 12)
        self.assertEqual(self.diag["layer1_contours"], 12)
        self.assertEqual(self.diag["closed_layer1_contours"], 12)
        self.assertEqual(self.diag["all_vertices"], 313)
        self.assertEqual(self.diag["mapped_outer_vertices"], 297)
        self.assertEqual(self.diag["unmapped_outer_vertices"], 16)

    def test_rul_metadata_and_rules(self) -> None:
        self.assertEqual(self.rul.sample_size, 40)
        self.assertEqual(self.rul.sizes, list(range(36, 51)))
        self.assertEqual(len(self.rul.rules), 337)
        self.assertEqual(set(self.rul.rules), self.labels)

    def test_dxf_rul_loader_accepts_pair_and_rejects_wrong_piece_size(self) -> None:
        loaded = load_dxf_rul(BASE / "DENEME.DXF", BASE / "DENEME.RUL")
        self.assertEqual(len(loaded.pieces), 12)
        self.assertEqual(loaded.labels, set(loaded.rul.rules))
        self.assertTrue(all(not piece.guides for piece in loaded.pieces))
        with TemporaryDirectory() as temp:
            source = (BASE / "DENEME.DXF").read_text(encoding="utf-8")
            changed = Path(temp) / "wrong-size.dxf"
            changed.write_text(source.replace("Size: 40", "Size: 41", 1), encoding="utf-8")
            with self.assertRaisesRegex(ParseError, "do not match the RUL sample size"):
                load_dxf_rul(changed, BASE / "DENEME.RUL")

    def test_malformed_dxf_numbers_name_the_block_and_field(self) -> None:
        block = self.source_pieces[0].block_name
        line = "LINE\n8\n7\n10\n{}\n20\n0\n11\n5\n21\n5\n"
        point = "POINT\n8\n13\n10\n{}\n20\n0\n"
        text = "TEXT\n8\n15\n10\n0\n20\n0\n40\n{}\n1\nA\n"
        polyline = ("POLYLINE\n8\n11\n70\n{}\n0\nVERTEX\n10\n{}\n20\n0\n42\n{}\n"
                    "0\nSEQEND\n")
        cases = (
            (line.replace("10\n{}\n", ""), "LINE / layer 7: group code 10 is missing"),
            (line.format("abc"), "LINE / layer 7: group code 10 is not a number: 'abc'"),
            (line.format("inf"), "LINE / layer 7: group code 10 must be finite"),
            (point.format("abc"), "POINT / layer 13: group code 10 is not a number: 'abc'"),
            (text.format("abc"), "TEXT / layer 15: group code 40 is not a number: 'abc'"),
            (text.format("0"), "Layer 15 text geometry is invalid"),
            (polyline.format("1.5", "0", "0"), "POLYLINE / layer 11: group code 70 is not a number: '1.5'"),
            (polyline.format("0", "abc", "0"), "VERTEX 1: group code 10 is not a number: 'abc'"),
            (polyline.format("0", "0", "abc"), "VERTEX 1: group code 42 is not a number: 'abc'"),
        )
        source = (BASE / "DENEME.DXF").read_text(encoding="utf-8")
        with TemporaryDirectory() as temp:
            changed = Path(temp) / "malformed.dxf"
            for entity, message in cases:
                with self.subTest(message):
                    changed.write_text(source.replace("  0\nENDBLK", f"  0\n{entity}  0\nENDBLK", 1),
                                       encoding="utf-8")
                    with self.assertRaises(ParseError) as caught:
                        parse_dxf(changed)
                    self.assertIn(block, str(caught.exception))
                    self.assertIn(message, str(caught.exception))

    def test_overflowing_dxf_numbers_raise_parse_error(self) -> None:
        source = (BASE / "DENEME.DXF").read_text(encoding="utf-8")
        huge = f"POLYLINE\n8\n11\n70\n{'9' * 400}\n0\nSEQEND\n"
        cases = (
            ("Size: 40", "Size: inf", "size/quantity metadata is not numeric"),
            ("Quantity: ", "Quantity: inf\n999\n", "size/quantity metadata is not numeric"),
            ("  0\nENDBLK", f"  0\n{huge}  0\nENDBLK", "layer 11: group code 70 is not a number"),
        )
        with TemporaryDirectory() as temp:
            changed = Path(temp) / "overflow.dxf"
            for old, new, message in cases:
                with self.subTest(new[:20]):
                    self.assertIn(old, source)
                    changed.write_text(source.replace(old, new, 1), encoding="utf-8")
                    with self.assertRaisesRegex(ParseError, message):
                        parse_dxf(changed)

    def test_reloading_source_preserves_only_same_dxf_choices(self) -> None:
        previous = [replace(piece) for piece in self.pieces]
        previous[1].normal, previous[1].mirror_x, previous[1].rotation = 2, 1, "90"
        same, selected = restore_source_selection(
            load_dxf_rul(BASE / "DENEME.DXF", BASE / "DENEME.RUL").pieces,
            previous, {1}, True)
        self.assertEqual(selected, {1})
        self.assertEqual((*same[1].counts, same[1].rotation), (2, 1, 0, "90"))
        different, selected = restore_source_selection(
            load_dxf_rul(BASE / "DENEME.DXF", BASE / "DENEME.RUL").pieces,
            previous, {1}, False)
        self.assertEqual(selected, set())
        self.assertEqual((*different[1].counts, different[1].rotation), (1, 0, 0, "None"))

    def test_dpe_loader_keeps_style_and_preview_fallback(self) -> None:
        source = BASE / "assyst-19.dpe"
        styled = load_dpe_source(source)
        self.assertTrue(styled.jobs)
        self.assertIsNone(styled.marker)
        with patch("pastal.sources.dpe.load_dpe_style_jobs", side_effect=ParseError("no style")):
            preview = load_dpe_source(source)
        self.assertEqual(preview.jobs, {})
        self.assertEqual(len(preview.marker.pieces), 19)

    def test_corrupt_dpe_member_falls_back_or_raises_parse_error(self) -> None:
        source = BASE / "assyst-19.dpe"
        with ZipFile(source) as archive:
            entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        with TemporaryDirectory() as temp:
            def corrupt(prefix: str) -> Path:
                entry = next(e for e in entries if e.filename.startswith(prefix))
                raw = bytearray(source.read_bytes())
                name_size, extra_size = struct.unpack_from("<HH", raw, entry.header_offset + 26)
                raw[entry.header_offset + 30 + name_size + extra_size] = 0x07  # invalid deflate block type
                changed = Path(temp) / "corrupt.dpe"
                changed.write_bytes(raw)
                return changed

            for prefix in ("styles/data/", "layY/data/"):
                with self.subTest(prefix):
                    loaded = load_dpe_source(corrupt(prefix))
                    self.assertEqual(loaded.jobs, {})
                    self.assertEqual(len(loaded.marker.pieces), 19)
            with self.assertRaises(ParseError):
                load_dpe_source(corrupt("layY/preview/"))

    def test_corrupt_lzma_dpe_member_falls_back_or_raises_parse_error(self) -> None:
        with TemporaryDirectory() as temp:
            packed = Path(temp) / "lzma.dpe"
            with ZipFile(BASE / "assyst-19.dpe") as source, ZipFile(packed, "w", ZIP_LZMA) as target:
                for entry in source.infolist():
                    if not entry.is_dir():
                        target.writestr(entry.filename, source.read(entry))
            with ZipFile(packed) as archive:
                entries = archive.infolist()

            def corrupt(prefix: str) -> Path:
                entry = next(e for e in entries if e.filename.startswith(prefix))
                raw = bytearray(packed.read_bytes())
                name_size, extra_size = struct.unpack_from("<HH", raw, entry.header_offset + 26)
                raw[entry.header_offset + 30 + name_size + extra_size + 4] = 0xFF  # invalid LZMA properties
                changed = Path(temp) / "corrupt.dpe"
                changed.write_bytes(raw)
                return changed

            self.assertTrue(load_dpe_source(packed).jobs)
            for prefix in ("styles/data/", "layY/data/"):
                with self.subTest(prefix):
                    loaded = load_dpe_source(corrupt(prefix))
                    self.assertEqual(loaded.jobs, {})
                    self.assertEqual(len(loaded.marker.pieces), 19)
            with self.assertRaises(ParseError):
                load_dpe_source(corrupt("layY/preview/"))

    def test_unusable_xml_encodings_are_reported_as_file_errors(self) -> None:
        for encoding in (b"utf-99", b"cp932"):
            with self.subTest(encoding), TemporaryDirectory() as temp:
                svg = Path(temp) / "bad.svg"
                content = (BASE / "deneme-8.svg").read_bytes()
                self.assertIn(b"encoding='utf-8'", content)
                svg.write_bytes(content.replace(b"encoding='utf-8'", b"encoding='" + encoding + b"'", 1))
                with self.assertRaises(ValueError):
                    read_reference(svg, self.pieces)
                dpe = Path(temp) / "bad.dpe"
                with ZipFile(BASE / "assyst-19.dpe") as source, ZipFile(dpe, "w") as target:
                    for entry in source.infolist():
                        data = source.read(entry)
                        if entry.filename.startswith("layY/preview/"):
                            self.assertIn(b'encoding="UTF-8"', data)
                            data = data.replace(b'encoding="UTF-8"', b'encoding="' + encoding + b'"', 1)
                        target.writestr(entry.filename, data)
                with self.assertRaises(ParseError):
                    load_dpe_source(dpe)

    def start_search(self, work: Any) -> tuple[Any, Any, Any, Mock]:
        """Open run_search without Tk; return the app, thread target, first tick, and window."""
        app = MarkerApp.__new__(MarkerApp)
        for name in ("root", "search_progress", "footer_progress", "draw_workspace"):
            setattr(app, name, Mock())
        app.root.winfo_rootx.return_value = app.root.winfo_rooty.return_value = 0
        app.root.winfo_width.return_value = 1000
        app.search_window = None
        window = Mock()
        window.winfo_reqwidth.return_value = 300
        with patch("pastal.ui.search_dialog.tk.Toplevel", return_value=window), \
             patch("pastal.ui.search_dialog.ttk"), patch("pastal.ui.search_dialog.Thread") as thread:
            app.show_result = Mock()
            app.run_search(work, app.show_result, "Title", 60)
        tick = app.root.after.call_args.args[1]
        app.root.after.reset_mock()
        return app, thread.call_args.kwargs["target"], tick, window

    def test_search_hides_unexpected_error_text_but_logs_the_trace(self) -> None:
        for error, shown in ((KeyError(("SAGX1", 40)), UNEXPECTED_ERROR), (MemoryError(), UNEXPECTED_ERROR),
                             (ValueError("No layout"), "No layout")):
            with self.subTest(type(error).__name__):
                app, compute, tick, window = self.start_search(Mock(side_effect=error))
                with self.assertLogs(level="ERROR") as logs:
                    compute()
                self.assertIn("Traceback", logs.output[0])
                self.assertIn(type(error).__name__, logs.output[0])
                with patch("pastal.ui.search_dialog.messagebox.showerror") as show_error:
                    tick()
                self.assertEqual(show_error.call_args.args, ("Title", shown))
                window.destroy.assert_called_once()

    def test_failed_preview_drawing_does_not_stop_the_search(self) -> None:
        control = SearchControl(60)
        control.best = SimpleNamespace(used_length=1000, utilization=0.5), ()
        with patch("pastal.ui.search_dialog.SearchControl", return_value=control):
            app, compute, tick, window = self.start_search(lambda _control: "result")
        app.draw_workspace.side_effect = KeyError("drawing")
        with self.assertLogs(level="ERROR"):
            tick()
        app.root.after.assert_called_once_with(200, tick)
        window.destroy.assert_not_called()
        self.assertFalse(control.stop.is_set())
        self.assertIsNone(app.search_preview)
        compute()
        tick()
        window.destroy.assert_called_once()
        app.show_result.assert_called_once_with("result")

    def test_failed_progress_update_closes_and_unlocks_the_search(self) -> None:
        control = SearchControl(60)
        with patch("pastal.ui.search_dialog.SearchControl", return_value=control):
            app, _, tick, window = self.start_search(Mock())
        app.search_progress.set.side_effect = RuntimeError("widget")
        with self.assertLogs(level="ERROR"), \
             patch("pastal.ui.search_dialog.messagebox.showerror") as show_error:
            tick()
        window.destroy.assert_called_once()
        app.root.after.assert_not_called()
        self.assertIsNone(app.search_window)
        self.assertEqual(show_error.call_args.args, ("Title", UNEXPECTED_ERROR))
        self.assertTrue(control.stop.is_set())

    def test_unexpected_callback_errors_are_logged_and_shown_once_at_a_time(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.root, app.error_open = Mock(), False
        error = KeyError("x")

        def nested(*_args: Any, **_kwargs: Any) -> None:
            app.report_unexpected_error(KeyError, error, None)

        with patch("pastal.ui.app.messagebox.showerror", side_effect=nested) as show_error, \
             self.assertLogs(level="ERROR") as logs:
            nested()
        self.assertEqual(len(logs.output), 2)
        show_error.assert_called_once()
        self.assertFalse(app.error_open)

    def test_log_file_is_written_and_unusable_folder_does_not_raise(self) -> None:
        logger = logging.getLogger()
        before = logger.handlers[:]
        with TemporaryDirectory() as temp:
            blocked = Path(temp) / "file"
            blocked.write_text("")
            for folder in (Path(temp) / "logs", blocked):
                logger.handlers = []
                try:
                    with patch("sys.stderr"):
                        configure_logging(folder)
                        logging.error("ölçü")
                finally:
                    for handler in logger.handlers:
                        handler.close()
                    logger.handlers = before[:]
            self.assertIn("ölçü", (Path(temp) / "logs" / "pastal.log").read_text(encoding="utf-8"))

    def test_reference_defaults_apply_only_without_existing_selection(self) -> None:
        settings = {(self.pieces[0].block_name, self.pieces[0].size): (2, 1, 0, "90")}
        pieces, selected = restore_reference_selection(self.pieces, set(), settings)
        self.assertEqual(selected, {0})
        self.assertEqual((*pieces[0].counts, pieces[0].rotation), (2, 1, 0, "90"))
        untouched = [replace(piece) for piece in self.source_pieces]
        _, selected = restore_reference_selection(untouched, {1}, settings)
        self.assertEqual(selected, {1})
        self.assertEqual(untouched[0].counts, (1, 0, 0))

    def test_failed_dxf_rul_load_keeps_current_ui_source(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.dxf_path, app.rul_path = BASE / "DENEME.DXF", BASE / "DENEME.RUL"
        app.pieces = self.pieces
        app.rul = self.rul
        app.file_status = Mock()
        with patch("pastal.ui.source_dialogs.load_dxf_rul", side_effect=ParseError("mismatch")), \
             patch("pastal.ui.source_dialogs.messagebox.showerror") as show_error:
            app.load_sources(show_errors=True, dxf_path=Path("other.dxf"), rul_path=Path("other.rul"))
        self.assertEqual(app.dxf_path, BASE / "DENEME.DXF")
        self.assertEqual(app.rul_path, BASE / "DENEME.RUL")
        self.assertIs(app.pieces, self.pieces)
        self.assertIs(app.rul, self.rul)
        show_error.assert_called_once()

    def test_unexpected_dxf_rul_error_is_logged_and_keeps_current_source(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.dxf_path, app.rul_path = BASE / "DENEME.DXF", BASE / "DENEME.RUL"
        app.file_status = Mock()
        for pieces in (self.pieces, []):  # An empty list is the state at startup.
            with self.subTest(pieces=len(pieces)):
                app.pieces = pieces
                with patch("pastal.ui.source_dialogs.load_dxf_rul", side_effect=KeyError("SAGX1")), \
                     patch("pastal.ui.source_dialogs.messagebox.showerror") as show_error, \
                     self.assertLogs(level="ERROR") as logs:
                    app.load_sources(show_errors=True, dxf_path=Path("other.dxf"), rul_path=Path("other.rul"))
                self.assertIn("Traceback", logs.output[0])
                self.assertEqual(show_error.call_args.args[1], UNEXPECTED_ERROR)
                self.assertIs(app.pieces, pieces)
                self.assertEqual(app.dxf_path, BASE / "DENEME.DXF")

    def test_plt_inspection_shows_file_errors_and_passes_on_unexpected_ones(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.plt_path = BASE / "missing.plt"
        with patch("pastal.ui.source_dialogs.filedialog.askopenfilename", return_value=str(app.plt_path)), \
             patch("pastal.ui.source_dialogs.messagebox.showerror") as show_error:
            app.inspect_plt()
            show_error.assert_called_once()
            with patch("pastal.ui.source_dialogs.parse_plt_summary", side_effect=KeyError("x")), \
                 self.assertRaises(KeyError):
                app.inspect_plt()
            show_error.assert_called_once()

    def test_choose_dpe_warns_only_when_preview_fallback_is_used(self) -> None:
        marker = SimpleNamespace(pieces=[], width=1500.0, length=1000.0, efficiency=80.0)
        for label, jobs, preview, warnings in (("fallback", {}, marker, 1), ("styles", {"A": Mock()}, None, 0)):
            with self.subTest(label):
                app = MarkerApp.__new__(MarkerApp)
                app.base_dir = BASE.parent
                for name in ("root", "width_var", "file_status", "reference_status", "validation_label",
                             "clear_layouts", "draw_cards", "draw_workspace"):
                    setattr(app, name, Mock())
                with patch("pastal.ui.source_dialogs.filedialog.askopenfilename", return_value="job.dpe"), \
                     patch("pastal.ui.source_dialogs.load_dpe_source",
                           return_value=SimpleNamespace(jobs=jobs, marker=preview)), \
                     patch("pastal.ui.source_dialogs.messagebox.showwarning") as show_warning:
                    app.choose_dpe()
                self.assertEqual(show_warning.call_count, warnings)

    def test_sample_size_deltas_are_zero(self) -> None:
        idx = self.rul.sizes.index(self.rul.sample_size)
        self.assertTrue(all(abs(v[2*idx]) < 1e-8 and abs(v[2*idx+1]) < 1e-8 for v in self.rul.rules.values()))

    def test_user_piece_quantities_do_not_inherit_dxf_quantity(self) -> None:
        self.assertTrue(all(p.dxf_quantity == 1 for p in self.pieces))
        other_quantity = replace(self.pieces[0], dxf_quantity=99)
        self.assertEqual(other_quantity.counts, (1, 0, 0))

    def test_geometry_is_nonzero(self) -> None:
        self.assertTrue(all(p.area > 0 for p in self.pieces))
        self.assertTrue(all(p.width > 0 and p.height > 0 for p in self.pieces))

    def test_baseline_layout_has_no_collisions(self) -> None:
        layout = create_layout(self.pieces, 1500.0, 5.0)
        self.assertEqual(len(layout.placements), 12)
        self.assertEqual(layout.collisions, [])
        self.assertGreater(layout.used_length, 0)
        self.assertGreater(layout.utilization, 0)

    def test_plt_is_plotter_output(self) -> None:
        info = parse_plt_summary(BASE / "WSTPRT_SS-E5B5_IMLT_147.plt")
        self.assertGreater(info["points"], 0)
        self.assertIn("PU", info["commands"])
        self.assertIn("PD", info["commands"])

    def test_polygon_overlap(self) -> None:
        a = [(0,0),(10,0),(10,10),(0,10)]
        b = [(5,5),(15,5),(15,15),(5,15)]
        c = [(11,0),(20,0),(20,10),(11,10)]
        self.assertTrue(polygons_overlap(a,b))
        self.assertFalse(polygons_overlap(a,c))

    def test_count_matrix(self) -> None:
        piece = self.pieces[0]
        for counts in ((0, 1, 0), (0, 0, 2), (0, 1, 1),
                       (1, 0, 0), (1, 1, 0), (1, 0, 1), (1, 1, 1),
                       (2, 1, 0), (2, 1, 1), (2, 2, 2)):
            piece.normal, piece.mirror_x, piece.mirror_y = counts
            with self.subTest(counts=counts):
                layout = create_layout([piece], 1500, 5)
                self.assertEqual(len(layout.placements), sum(counts))
                actual = Counter(pl.kind for pl in layout.placements)
                self.assertEqual(tuple(actual[k] for k in "SXY"), counts)
                self.assertEqual(piece.counts, counts)

    def test_zero_row_is_excluded_without_grainline_validation(self) -> None:
        excluded = replace(self.pieces[0], normal=0, grainline=None)
        included = self.pieces[1]
        layout = create_layout([excluded, included], 1500, 5)
        self.assertEqual([pl.piece for pl in layout.placements], [included])
        with self.assertRaisesRegex(ValueError, "There are no pieces to place"):
            create_layout([excluded], 1500, 5)

    def test_rotation_permissions_and_transformed_grainline(self) -> None:
        for step in (45, 90, 180):
            self.assertEqual({angle % 360 for angle in ROTATIONS[str(step)]},
                             set(range(0, 360, step)))
        self.assertEqual(ROTATIONS["None"], (0,))
        source = self.pieces[0]
        for mode, angles in ROTATIONS.items():
            piece = replace(source, rotation=mode, normal=2, mirror_x=2, mirror_y=2)
            baseline = create_layout([replace(piece, rotation="None")], 1500, 5)
            layout = create_layout([piece], 1500, 5)
            self.assertLessEqual(layout.used_length, baseline.used_length + 1e-8)
            self.assertFalse(layout.collisions)
            self.assertTrue(all(pl.angle in angles for pl in layout.placements))
            self.assertEqual((piece.counts, piece.rotation), ((2, 2, 2), mode))
        for angle, expected in ((45, 1), (-45, -1), (90, None), (-90, None), (180, 0)):
            pl = Placement(source, 1, 0, 0, "S", angle)
            (ax, ay), (bx, by) = map(pl.transform, source.grainline)
            if expected is None:
                self.assertAlmostEqual(ax, bx)
                self.assertNotEqual(ay, by)
            else:
                self.assertAlmostEqual((by - ay) / (bx - ax), expected)
            self.assertAlmostEqual(polygon_area(pl.contour), source.area)

    def test_180_can_improve_contour_packing(self) -> None:
        triangle = replace(self.pieces[0], normal=2, vertices=[(0, 0), (10, 0), (0, 10)],
                           grainline=((0, 1), (5, 1)))
        baseline = create_layout([triangle], 10, 0)
        rotated = create_layout([replace(triangle, rotation="180")], 10, 0)
        self.assertLess(rotated.used_length, baseline.used_length)
        self.assertEqual({pl.angle for pl in rotated.placements}, {0, 180})
        self.assertFalse(rotated.collisions)

    def test_90_can_enable_fit(self) -> None:
        piece = replace(self.pieces[0], vertices=[(0, 0), (10, 0), (10, 20), (0, 20)],
                        grainline=((1, 3), (5, 3)))
        with self.assertRaises(ValueError):
            create_layout([piece], 10, 0)
        layout = create_layout([replace(piece, rotation="90")], 10, 0)
        self.assertIn(layout.placements[0].angle, (90, -90))

    def test_intermediate_angle_is_rejected_even_if_it_would_fit(self) -> None:
        for sign in (-1, 1):
            angle = math.radians(sign * 31)
            vertices = [(x * math.cos(angle) - y * math.sin(angle),
                         x * math.sin(angle) + y * math.cos(angle))
                        for x, y in ((0, 0), (20, 0), (20, 3), (0, 3))]
            piece = replace(self.pieces[0], vertices=vertices, grainline=((0, 1), (5, 1)),
                            rotation="45")
            with self.assertRaisesRegex(ValueError, "Allowed angles require"):
                create_layout([piece], 3.1, 0)

    def test_sample_search_shortens_marker_without_relaxing_angle_limits(self) -> None:
        piece = self.pieces[0]
        piece.normal = piece.mirror_x = piece.mirror_y = 2
        piece.rotation = "90"
        layout = create_layout(self.pieces, 1500, 5)
        self.assertLess(layout.used_length, 1594.93)
        self.assertEqual(len(layout.placements), 17)
        self.assertFalse(layout.collisions)
        for pl in layout.placements:
            self.assertIn(pl.angle, ROTATIONS[pl.piece.rotation])
            for x, y in pl.contour:
                self.assertGreaterEqual(min(x, y), -1e-8)
                self.assertLessEqual(y, 1500 + 1e-8)
                self.assertLessEqual(x, layout.used_length + 1e-8)

    def test_bulk_edit_keeps_selection_and_applies_only_requested_field(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.pieces = self.pieces
        app.draft = [replace(piece) for piece in self.pieces]
        app.finish_cell = None
        app.picker = Mock()
        app.piece_tree = Mock()
        rows = tuple(str(i) for i in range(len(app.pieces)))
        app.piece_tree.get_children.return_value = rows
        app.piece_tree.selection.return_value = rows
        app.clear_layouts = Mock()
        app.on_piece_select = Mock()
        app.bulk_field = Mock()
        app.bulk_value = Mock()
        self.assertEqual(app.select_all_pieces(), "break")
        app.piece_tree.selection_set.assert_called_once_with(rows)
        app.bulk_field.get.return_value = "Rotation step"
        app.bulk_value.get.return_value = "180"
        app.apply_bulk_edit()
        self.assertTrue(all(p.rotation == "180" and p.counts == (1, 0, 0) for p in app.draft))
        self.assertTrue(all(p.rotation == "None" for p in app.pieces))
        app.piece_tree.selection.return_value = ("0", "1")
        app.bulk_field.get.return_value = "X"
        app.bulk_value.get.return_value = "2"
        app.apply_bulk_edit()
        self.assertEqual([p.mirror_x for p in app.draft], [2, 2] + [0] * 10)
        app.bulk_value.get.return_value = "-1"
        with patch("tkinter.messagebox.showwarning") as warning:
            app.apply_bulk_edit()
        warning.assert_called_once()
        self.assertEqual([p.mirror_x for p in app.draft], [2, 2] + [0] * 10)

    def test_card_columns_show_all_sizes_and_one_slot_per_selected_copy(self) -> None:
        pieces = [replace(self.pieces[0], name="Sleeve", size="M", normal=1, mirror_x=1),
                  replace(self.pieces[0], name="Sleeve", size="L", normal=2, mirror_y=1),
                  replace(self.pieces[1], name="Front", size="M", normal=1)]
        self.assertEqual(card_inventory(pieces, set()), [])
        columns = card_inventory(pieces, {0, 1})
        self.assertEqual(columns, [("Sleeve", "S", [(0, 0), (1, 0)]), ("Sleeve", "S", [(1, 1)]),
                                   ("Sleeve", "X", [(0, 0)]), ("Sleeve", "Y", [(1, 0)])])
        self.assertEqual(card_slot(columns, 0, 1), (1, "S", 0))
        self.assertEqual(card_slot(columns, 1, 0), (1, "S", 1))
        self.assertEqual(card_slot(columns, 3, 0), (1, "Y", 0))
        self.assertIsNone(card_slot(columns, 3, 1))
        self.assertIsNone(card_slot(columns, -1, 0))

    def test_card_slot_dispatches_exact_body_and_ignores_used_row(self) -> None:
        from assyst_marker_prototype import CARD_ROW, CARD_WIDTH

        first = replace(self.pieces[0], name="Sleeve", size="M")
        second = replace(first, size="L", normal=2)
        app = MarkerApp.__new__(MarkerApp)
        app.pieces = [first, second]
        app.card_columns = card_inventory(app.pieces, {0, 1})
        app.workspace = [Placement(second, 1, 0, 0, "S")]
        app.card_canvas = Mock(canvasx=lambda x: x, canvasy=lambda y: y)
        app.show_copy = Mock()
        app.open_card_slot(SimpleNamespace(x=30, y=CARD_ROW + 2))
        app.show_copy.assert_not_called()
        app.open_card_slot(SimpleNamespace(x=CARD_WIDTH + 30, y=2))
        app.show_copy.assert_called_once_with(1, "S")

    def test_star_marks_only_grouped_card_copies_even_after_return(self) -> None:
        piece = replace(self.pieces[0], size="L", normal=2, mirror_y=1)
        copies = [Placement(piece, i, i * 10, 0, kind) for i, kind in enumerate(("S", "S", "Y"), 1)]
        keys = {(inventory_key(piece, "S"), 1), (inventory_key(piece, "Y"), 0)}
        self.assertEqual(card_group_marks(copies, [frozenset({2, 3})], []), keys)
        self.assertEqual(card_group_marks(copies[:1], [], [tuple(copies[1:])]), keys)
        self.assertFalse(card_group_marks(copies, [], []))

    def test_copy_preview_keeps_each_piece_and_stops_at_card_quota(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.pieces = self.pieces
        app.pieces[1].mirror_x = 1
        app.workspace = []
        app.returned_groups = []
        app.canvases = [Mock()]
        app.canvases[0].canvasx.side_effect = lambda x: x
        app.canvases[0].canvasy.side_effect = lambda y: y
        app.canvases[0].winfo_width.return_value = 1000
        app.canvases[0].winfo_height.return_value = 600
        app.workspace_scale = 0.25
        app.layout_stat_labels = [Mock()]
        app.draw_workspace = Mock()
        app.fabric = Mock(return_value=(50_000, 1500, 5))
        app.show_copy(0, "S")
        app.show_copy(1, "X")
        app.show_copy(1, "X")
        self.assertEqual([(pl.piece, pl.kind) for pl in app.workspace],
                         [(self.pieces[0], "S"), (self.pieces[1], "X")])
        self.assertFalse(find_collisions(app.workspace))

    def test_marker_generation_uses_only_confirmed_rows(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.pieces = self.pieces
        app.rul = self.rul
        app.reference = None
        app.links = []
        app.returned_groups = []
        app.search_seconds = Mock(return_value=0.05)
        app.run_search = lambda work, done, _heading, seconds: done(work(SearchControl(seconds)))
        app.locked = set()
        app.included_rows = {1}
        app.workspace = []
        app.clear_layouts = Mock()
        app.draw_workspace = Mock()
        app.canvases = [Mock()]
        app.length_var = Mock()
        app.length_var.get.return_value = "50"
        app.width_var = Mock()
        app.width_var.get.return_value = "1500"
        app.gap_var = Mock()
        app.gap_var.get.return_value = "5"
        app.generate_layouts()
        self.assertEqual([pl.piece for pl in app.workspace], [self.pieces[1]])

    def test_reference_job_is_shortened_without_changing_constraints(self) -> None:
        pieces = [unfold_piece(piece) for piece in self.pieces]
        reference = read_reference(BASE / "deneme-8.svg", pieces)
        settings = example_settings(reference[1])
        selected = []
        for piece in pieces:
            key = piece.block_name, piece.size
            if key in settings:
                piece.normal, piece.mirror_x, piece.mirror_y, piece.rotation = settings[key]
                selected.append(piece)
        self.assertEqual(reference[0], 1500)
        seed = matching_reference(reference[1], selected, 50_000, 1500, 0)
        self.assertEqual(len(seed), 19)
        self.assertIsNone(matching_reference(reference[1], selected, 50_000, 1500, 5))
        before = [(piece.counts, piece.rotation) for piece in selected]
        layout, used_reference = create_benchmarked_layout(selected, 50_000, 1500, 0, reference)
        self.assertTrue(used_reference)
        self.assertLess(layout.used_length, 1518.74)
        self.assertEqual(Counter((pl.piece.block_name, pl.kind) for pl in layout.placements),
                         Counter((pl.piece.block_name, pl.kind) for pl in seed))
        self.assertTrue(all(pl.angle % 360 in {a % 360 for a in ROTATIONS[pl.piece.rotation]}
                            and can_place(pl, layout.placements, 50_000, 1500, 0)
                            for pl in layout.placements))
        self.assertFalse(layout.collisions)
        self.assertEqual([(piece.counts, piece.rotation) for piece in selected], before)
        with TemporaryDirectory() as temp:
            out = Path(temp) / "result.svg"
            save_svg(layout, out, gap=0)
            self.assertEqual(example_settings(read_reference(out, pieces)[1]), settings)

    def test_reference_rejects_changed_geometry(self) -> None:
        pieces = [unfold_piece(piece) for piece in self.pieces]
        with TemporaryDirectory() as temp:
            target = Path(temp) / "changed.svg"
            root = ElementTree.parse(BASE / "deneme-8.svg")
            polygon = root.find(".//{*}polygon")
            points = polygon.get("points").split()
            points[0] = "999,999"
            polygon.set("points", " ".join(points))
            root.write(target, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "contour does not match the loaded DXF"):
                read_reference(target, pieces)

    def test_dpe_reads_codes_and_rebuilds_without_source_coordinates(self) -> None:
        svg = """<svg xmlns="http://www.w3.org/2000/svg" xmlns:i="internalinfo" viewBox="0 0 100 60">
          <i:markerinfo total="2" placed="2" wid="60" len="100" eff="20"/>
          <g class="cpc0001 csz0003 cbu0000 cst0000">
            <polyline points="70,20 90,20 90,30 70,30 70,20"/>
          </g>
          <g class="cpc0001 csz0004 cbu0001 cst0000">
            <polyline points="30,40 40,40 40,50 30,50 30,40"/>
          </g></svg>"""
        with TemporaryDirectory() as temp:
            archive = Path(temp) / "marker.dpe"
            with ZipFile(archive, "w") as file:
                file.writestr("layY/preview/job", svg)
            result = read_dpe_marker(archive)
            self.assertEqual((result.name, result.width, result.length), ("job", 60, 100))
            self.assertEqual([p.size for p in result.pieces], ["csz0003", "csz0004"])
            self.assertEqual(result.pieces[0].source_classes, ("cpc0001", "csz0003", "cbu0000", "cst0000"))
            self.assertEqual(result.pieces[0].bbox, (0, 0, 20, 10))
            self.assertTrue(all(p.rotation == "None" and p.grainline is None for p in result.pieces))
            result.pieces[1].mirror_x = 1
            result.pieces[1].rotation = "180"
            layout, seeded = create_benchmarked_layout(result.pieces, 100, 60, 0)
            self.assertFalse(seeded)
            self.assertEqual(len(layout.placements), 3)
            self.assertFalse(layout.collisions)
            output = Path(temp) / "result.svg"
            save_svg(layout, output)
            self.assertEqual(len(read_reference(output, result.pieces)[1]), 3)
            with ZipFile(archive, "w") as file:
                file.writestr("layY/preview/job", svg.replace('placed="2"', 'placed="1"'))
            with self.assertRaisesRegex(ParseError, "an incomplete layout"):
                read_dpe_marker(archive)

    def test_dpe_style_first_count_is_s_and_second_count_is_y(self) -> None:
        def record(part: Any, fields: Any) -> Any:
            return f"+\n{part}\nDESIGN-PATH\n{fields}\n"

        with TemporaryDirectory() as temp:
            archive = Path(temp) / "sample.dpe"
            with ZipFile(archive, "w") as file:
                file.writestr("styles/data/MAIN", "%22\n"
                              + record("Manset", "2 2 0 0") + record("Arka", "1 0 0 0") + "-\n")
                file.writestr("styles/data/TELA", "%22\n" + record("Tela", "1 0 0 0") + "-\n")
            result = read_dpe_styles(archive)
            self.assertEqual([(p.name, p.counts) for p in result["MAIN"]],
                             [("Manset", (2, 0, 2)), ("Arka", (1, 0, 0))])
            self.assertEqual(result["TELA"][0].counts, (1, 0, 0))
            with ZipFile(archive, "w") as file:
                file.writestr("styles/data/MAIN", "%22\n" + record("Manset", "2 -2") + "-\n")
            with self.assertRaises(ParseError):
                read_dpe_styles(archive)

    def test_style_assortment_and_group_blocks(self) -> None:
        sizes = ("csz0000", "csz0001", "csz0002")
        parts = [StylePart("Sleeve", 1, 1), StylePart("Cuff", 2, 2), StylePart("Body", 1, 0)]
        source = replace(self.pieces[0], vertices=[(0, 0), (20, 0), (20, 10), (0, 10)])
        templates = {(part.name, size): source for part in parts for size in sizes[:2]}
        job = DpeStyleJob(parts, templates, sizes, 100)
        rows = {"Sleeve": (1, 0, 1, "180", "Sleeve and cuff"), "Cuff": (2, 0, 2, "None", "Sleeve and cuff"),
                "Body": (1, 0, 0, "None", "")}
        pieces = build_style_pieces(job, rows, {sizes[0]: (1, "A"), sizes[1]: (2, "B"), sizes[2]: (0, "")})
        self.assertEqual(len(pieces), 6)
        self.assertEqual(next(piece.counts for piece in pieces
                              if piece.name == "Cuff" and piece.size == sizes[1]), (4, 0, 4))
        candidates = []
        layout, seeded = create_grouped_layout(pieces, 5000, 100, 3, on_best=candidates.append)
        self.assertFalse(seeded)
        self.assertTrue(candidates)
        self.assertTrue(all(len(item.placements) == 21 and not item.collisions for item in candidates))
        self.assertEqual(Counter(pl.kind for pl in layout.placements), {"S": 12, "Y": 9})
        self.assertEqual(len({pl.instance_no for pl in layout.placements}), 21)
        self.assertTrue(all(can_place(pl, layout.placements, 5000, 100, 3) for pl in layout.placements))
        last_a = max(pl.x + pl.shape.width for pl in layout.placements if pl.piece.size_group == "A")
        first_b = min(pl.x for pl in layout.placements if pl.piece.size_group == "B")
        self.assertGreaterEqual(first_b, last_a + 3)
        first_part_block = [pl for pl in layout.placements
                            if pl.piece.size_group == "A" and pl.piece.part_group == "Sleeve and cuff"]
        ungrouped_in_a = [pl for pl in layout.placements if pl.piece.size_group == "A" and not pl.piece.part_group]
        self.assertGreaterEqual(min(pl.x for pl in ungrouped_in_a),
                                max(pl.x + pl.shape.width for pl in first_part_block) + 3)
        with self.assertRaisesRegex(ValueError, "no contour for this size"):
            build_style_pieces(job, rows, {sizes[2]: (1, "A")})

    def test_independent_and_locked_search_on_deneme_8(self) -> None:
        pieces = [unfold_piece(piece) for piece in self.pieces]
        reference = read_reference(BASE / "deneme-8.svg", pieces)
        settings = example_settings(reference[1])
        selected = []
        for piece in pieces:
            key = piece.block_name, piece.size
            if key in settings:
                piece.normal, piece.mirror_x, piece.mirror_y, piece.rotation = settings[key]
                selected.append(piece)
        original = matching_reference(reference[1], selected, 50_000, 1500, 0)
        before = layout_from_placements("Manual layout", original, 1500)
        independent, used_reference = create_benchmarked_layout(selected, 50_000, 1500, 0,
                                                                 search_seconds=4)
        self.assertFalse(used_reference)
        self.assertLess(independent.used_length, before.used_length)
        self.assertEqual(Counter((pl.piece.name, pl.kind) for pl in independent.placements),
                         Counter((pl.piece.name, pl.kind) for pl in original))
        self.assertTrue(all(pl.angle % 360 in {a % 360 for a in ROTATIONS[pl.piece.rotation]}
                            for pl in independent.placements))
        locked = {1, 2, 3}
        shorter = search_independent(original, 50_000, 1500, 0, 4, before, locked, True)
        self.assertLess(shorter.used_length, before.used_length)
        previous = {pl.instance_no: pl for pl in original}
        for pl in shorter.placements:
            self.assertEqual(pl.angle, previous[pl.instance_no].angle)
            if pl.instance_no in locked:
                self.assertIs(pl, previous[pl.instance_no])
            self.assertTrue(can_place(pl, shorter.placements, 50_000, 1500, 0))

    def test_picker_cancel_and_confirm_have_separate_effects(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.pieces = self.pieces
        app.included_rows = set()
        app.draft = [replace(piece) for piece in self.pieces]
        app.draft[1].normal = app.draft[1].mirror_x = 2
        app.draft_rows = {1}
        app.picker = Mock()
        app.clear_layouts = Mock()
        app.draw_cards = Mock()
        app.finish_cell = None
        app.close_picker()
        self.assertEqual(app.included_rows, set())
        self.assertEqual(app.pieces[1].counts, (1, 0, 0))
        app.picker.destroy.assert_called_once()
        app.draw_cards.assert_not_called()
        app.picker = Mock()
        app.confirm_picker()
        self.assertEqual(app.included_rows, {1})
        self.assertEqual(app.pieces[1].counts, (2, 2, 0))
        app.draw_cards.assert_called_once()

    def test_fold_connects_and_doubles_the_six_sample_halves(self) -> None:
        folds = [piece for piece in self.pieces if piece.guides]
        self.assertEqual(len(folds), 6)
        for piece in folds:
            full = unfold_piece(piece)
            self.assertAlmostEqual(full.area, 2 * piece.area)
            self.assertTrue(simple_contour(full.vertices))
            self.assertEqual(full.grainline, piece.grainline)
            self.assertFalse(full.guides)
        self.assertIs(unfold_piece(self.pieces[3]), self.pieces[3])

    def test_layer_11_and_15_sample_and_layer_13_svg_ring(self) -> None:
        self.assertEqual(sum(len(piece.inner_paths) for piece in self.pieces), 1)
        self.assertEqual(sum(len(piece.markings) for piece in self.pieces), 13)
        self.assertFalse(any(piece.drill_points for piece in self.pieces))
        with TemporaryDirectory() as temp:
            dxf = Path(temp) / "drill.dxf"
            source = (BASE / "DENEME.DXF").read_text()
            source = source.replace("  0\nENDBLK", "  0\nPOINT\n  8\n13\n 10\n20\n 20\n40\n  0\nENDBLK", 1)
            dxf.write_text(source)
            raw = parse_dxf(dxf)[0][0]
            self.assertEqual(raw.drill_points, ((20.0, 40.0),))
            piece = unfold_piece(raw)
            self.assertEqual(len(piece.drill_points), 2)
            svg = Path(temp) / "layer.svg"
            save_svg(create_layout([piece, self.pieces[8]], 1500, 5), svg)
            root = ElementTree.parse(svg).getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertEqual([circle.get("r") for circle in root.findall(".//s:circle", ns)], ["1", "1"])
        self.assertTrue(root.findall(".//s:polyline", ns))
        self.assertIn("NEW-REDLINE-2026", [label.text for label in root.findall(".//s:text", ns)])

    def test_fabric_length_is_only_in_metres_and_bounded(self) -> None:
        for raw, mm in (("1", 1000), ("50", 50_000), ("100", 100_000), ("10,5", 10_500)):
            self.assertEqual(fabric_length_mm(raw), mm)
        for raw in ("0.99", "100.01", "50 m", "1000", "inf"):
            with self.assertRaises(ValueError):
                fabric_length_mm(raw)

    def test_manual_movement_and_rotation_respect_constraints(self) -> None:
        piece = replace(self.pieces[0], rotation="90",
                        vertices=[(0, 0), (20, 0), (20, 10), (0, 10)])
        first = find_copy_position(piece, "S", [], 1000, 100, 5)
        second = find_copy_position(piece, "S", [first], 1000, 100, 5)
        self.assertEqual((second.x, second.y), (25, 0))
        self.assertFalse(can_place(replace(second, x=19), [first, second], 1000, 100, 5))
        self.assertFalse(can_place(replace(second, x=22), [first, second], 1000, 100, 5))
        self.assertFalse(can_place(replace(second, x=995), [first, second], 1000, 100, 5))
        self.assertTrue(can_place(replace(second, y=30), [first, second], 1000, 100, 5))
        turned = second
        for expected in (90, 180, 270, 0):
            turned = rotated_copy(turned)
            self.assertEqual(turned.angle, expected)
        locked = replace(second, piece=replace(piece, rotation="None"))
        self.assertIs(rotated_copy(locked), locked)

    def test_manual_pointer_callbacks_rotate_drag_and_remove_only_the_target(self) -> None:
        piece = replace(self.pieces[0], rotation="180",
                        vertices=[(0, 0), (20, 0), (20, 10), (0, 10)])
        app = MarkerApp.__new__(MarkerApp)
        app.workspace = [Placement(piece, 1, 5, 10, "S"), Placement(piece, 2, 40, 10, "S")]
        app.locked = set()
        app.links = []
        app.selected_copies = set()
        app.returned_groups = []
        app.pointer = None
        app.drag_preview = None
        app.fabric = Mock(return_value=(1000, 100, 5))
        app.root = Mock()
        app.canvases = [Mock()]
        app.canvases[0].canvasx.side_effect = lambda x: x
        app.canvases[0].canvasy.side_effect = lambda y: y
        app.workspace_scale = 1
        app.draw_workspace = Mock()
        app.draw_drag_preview = Mock()
        app.layout_stat_labels = [Mock()]
        app.hit_piece = Mock(return_value=1)
        click = SimpleNamespace(x=5, y=50)
        app.press_piece(click)
        app.release_piece(click)
        self.assertEqual([pl.angle for pl in app.workspace], [0, 0])
        app.root.after.assert_not_called()
        app.rotate_piece(1)
        self.assertEqual([pl.angle for pl in app.workspace], [180, 0])
        app.press_piece(click)
        app.drag_piece(SimpleNamespace(x=40, y=50))
        self.assertEqual(app.workspace[0].x, 5)
        self.assertEqual(app.drag_preview.x, 40)
        app.drag_piece(SimpleNamespace(x=5, y=30))
        self.assertEqual(app.workspace[0].y, 10)
        app.release_piece(SimpleNamespace(x=5, y=30))
        self.assertEqual(app.workspace[0].y, 30)
        app.press_piece(click)
        app.release_piece(click)
        app.remove_piece(click)
        self.assertEqual([pl.instance_no for pl in app.workspace], [2])
        app.root.after_cancel.assert_not_called()

    def test_group_rotation_uses_common_angle_and_preserves_geometry(self) -> None:
        shape = [(0, 0), (20, 0), (17, 9), (0, 10)]
        first = replace(self.pieces[0], rotation="45", vertices=shape)
        second = replace(first, rotation="90")
        copies = [Placement(first, 1, 30, 30, "S"), Placement(second, 2, 55, 30, "Y")]
        turned = rotated_group(copies)
        self.assertEqual([p.angle for p in turned], [90, 270])
        old_distance = math.dist(copies[0].contour[1], copies[1].contour[2])
        self.assertAlmostEqual(math.dist(turned[0].contour[1], turned[1].contour[2]), old_distance)
        self.assertTrue(all(can_place(p, turned, 100, 100, 5) for p in turned))
        with self.assertRaisesRegex(ValueError, "does not allow rotation"):
            rotated_group([copies[0], replace(copies[1], piece=replace(second, rotation="None"))])

    def test_live_search_publishes_only_changed_valid_complete_candidates(self) -> None:
        piece = replace(self.pieces[0], vertices=[(0, 0), (10, 0), (10, 4), (0, 4)])
        base = layout_from_placements("Taslak", [Placement(piece, 1, 20, 0, "S")], 15)
        shorter = layout_from_placements("Shorter", [Placement(piece, 1, 10, 0, "S")], 15)
        control = SearchControl(60)
        control.publish(base)
        original = control.best
        control.publish(replace(base, name="Same dimensions"))
        self.assertIs(control.best, original)
        control.publish(replace(shorter, collisions=[("a", "b")]))
        self.assertIs(control.best, original)
        control.publish(shorter)
        self.assertIs(control.best[0], shorter)
        self.assertEqual(MarkerApp.clock_text(3600), "60:00")
        self.assertEqual(MarkerApp.clock_text(0.05), "00:01")

    def test_drop_over_piece_snaps_to_nearest_tested_edge_with_gap(self) -> None:
        piece = replace(self.pieces[0], vertices=[(0, 0), (20, 0), (20, 10), (0, 10)])
        other = Placement(piece, 1, 60, 40, "S")
        candidate = Placement(piece, 2, 77, 40, "S")
        target = snap_drop(candidate, [other], 1000, 100, 5)
        self.assertEqual((target.x, target.y), (85, 40))
        self.assertTrue(can_place(target, [other], 1000, 100, 5))
        free = replace(candidate, x=90)
        self.assertEqual(snap_drop(free, [other], 1000, 100, 5).x, 90)

    def test_compound_group_keeps_offsets_and_angles_through_snap_and_automatic(self) -> None:
        piece = replace(self.pieces[0], normal=1, mirror_y=1, rotation="180",
                        vertices=[(0, 0), (20, 0), (20, 10), (0, 10)])
        members = [Placement(piece, 1, 40, 10, "S"), Placement(piece, 2, 65, 12, "Y", 180)]
        moved = snap_group(members, [], 12, 20, 500, 100, 4)
        self.assertEqual([(p.x, p.y, p.angle) for p in moved], [(52, 30, 0), (77, 32, 180)])
        copies, links = rebuild_inventory([piece], [tuple(members)])
        candidates = []
        layout = compound_search(copies, links, 500, 100, 4, 0, rebuild=True, on_best=candidates.append)
        self.assertTrue(candidates)
        self.assertTrue(all(len(item.placements) == 2 for item in candidates))
        left, right = sorted(layout.placements, key=lambda p: p.instance_no)
        self.assertEqual((right.x - left.x, right.y - left.y, right.angle), (25, 2, 180))
        self.assertLess(left.x, members[0].x)
        self.assertFalse(layout.collisions)

    def test_linking_clears_selection_and_next_groups_are_independent(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.workspace = [Placement(self.pieces[0], i, i * 400, 0, "S") for i in range(1, 7)]
        app.links = []
        app.selected_copies = set()
        app.draw_workspace = Mock()
        for a, b in ((1, 2), (3, 4), (5, 6)):
            app.selected_copies.update((a, b))
            app.link_selected()
            self.assertFalse(app.selected_copies)
        self.assertEqual(app.links, [frozenset({1, 2}), frozenset({3, 4}), frozenset({5, 6})])
        app.selected_copies.update((2, 3))
        with patch("tkinter.messagebox.showwarning") as notice:
            app.link_selected()
        notice.assert_called_once()
        self.assertEqual(app.group_for(3), frozenset({3, 4}))

    def test_duration_and_repeated_search_until_deadline(self) -> None:
        self.assertEqual(duration_from_minutes("1"), 60)
        self.assertEqual(duration_from_minutes("60"), 3600)
        for value in ("0", "61", "1.5", "NaN", ""):
            with self.assertRaises(ValueError):
                duration_from_minutes(value)
        piece = replace(self.pieces[0], vertices=[(0, 0), (11, 0), (11, 6), (0, 6)])
        copies = [Placement(piece, i, (i - 1) * 12, 0, "S") for i in range(1, 4)]
        baseline = layout_from_placements("Taslak", copies, 10)
        with patch("assyst_marker_prototype.time.monotonic",
                   side_effect=(i / 10000 for i in range(50000))):
            control = SearchControl(2)
            best = search_independent(copies, 100, 10, 0, 2, baseline, control=control)
            self.assertGreater(control.attempts, 80)
            self.assertEqual(control.remaining(), 0)
        self.assertLessEqual(best.used_length, baseline.used_length)
        self.assertFalse(best.collisions)
        stopped = SearchControl(60)
        stopped.stop.set()
        self.assertIs(search_independent(copies, 100, 10, 0, 60, best, control=stopped), best)

    def test_svg_sizes_share_color_and_have_finish_and_group_lines(self) -> None:
        first = replace(self.pieces[0], size="A", size_group="Bir", rotation="None",
                        vertices=[(0, 0), (20, 0), (20, 10), (0, 10)])
        second = replace(first, size="B", size_group="Two")
        placements = [Placement(first, 1, 0, 0, "S"), Placement(first, 2, 0, 12, "Y"),
                      Placement(second, 3, 24, 0, "S")]
        self.assertEqual(size_dividers(placements), [22])
        self.assertEqual(size_dividers([*placements, Placement(second, 4, 0, 25, "S")]), [])
        with TemporaryDirectory() as temp:
            path = Path(temp) / "pastal.svg"
            save_svg(layout_from_placements("Reference", placements, 100), path)
            root = ElementTree.parse(path).getroot()
        fills = [polygon.get("fill") for polygon in root.findall(".//{*}polygon")]
        self.assertEqual(fills[0], fills[1])
        self.assertNotEqual(fills[1], fills[2])
        self.assertEqual(root.find("./{*}line[@id='marker-end']").get("x1"), "44.0")
        self.assertIsNotNone(root.find("./{*}line[@id='size-divider-22']"))

    def test_small_return_preserves_linked_main_piece_and_group_can_be_readded(self) -> None:
        primary = replace(self.pieces[0], name="ARKAX1")
        small = replace(self.pieces[1], name="Cep", normal=2,
                        vertices=[(0, 0), (10, 0), (10, 10), (0, 10)])
        app = MarkerApp.__new__(MarkerApp)
        app.workspace = [Placement(primary, 1, 0, 0, "S"), Placement(small, 2, 600, 0, "S"),
                         Placement(small, 3, 700, 0, "S")]
        app.links = [frozenset({1, 2})]
        app.returned_groups = []
        app.selected_copies = set()
        app.locked = set()
        app.draw_workspace = Mock()
        app.fabric = Mock(return_value=(5000, 1500, 0))
        app.pieces = [primary, small]
        app.included_rows = {0, 1}
        self.assertEqual(small_copy_ids(app.workspace), {2, 3})
        app.return_small()
        self.assertEqual([p.instance_no for p in app.workspace], [1, 2])
        app.return_copies({1, 2})
        self.assertEqual(len(app.workspace), 0)
        self.assertEqual(len(app.returned_groups), 1)
        app.restore_group(app.returned_groups[0])
        self.assertEqual(app.links, [frozenset({1, 2})])
        self.assertEqual([p.x for p in app.workspace], [0, 600])

    def test_mouse_wheel_zoom_is_anchored_and_clamped(self) -> None:
        app = MarkerApp.__new__(MarkerApp)
        app.pointer = None
        app.zoom = app.workspace_scale = 1.0
        app.fabric = Mock(return_value=(1000, 100, 5))
        canvas = Mock()
        canvas.canvasx.side_effect = lambda x: 100 + x
        canvas.canvasy.side_effect = lambda y: 50 + y
        app.canvases = [canvas]
        app.workspace_scroll_size = (1000, 500)
        def redraw() -> None:
            app.workspace_scale = app.zoom
        app.draw_workspace = redraw
        self.assertEqual(app.zoom_workspace(SimpleNamespace(delta=120, x=50, y=70)), "break")
        self.assertAlmostEqual(app.zoom, 1.2)
        self.assertAlmostEqual(canvas.xview_moveto.call_args.args[0], 0.1244)
        self.assertAlmostEqual(canvas.yview_moveto.call_args.args[0], 0.1304)
        app.zoom_workspace(SimpleNamespace(delta=12000, x=50, y=70))
        self.assertEqual(app.zoom, 3)
        app.zoom_workspace(SimpleNamespace(delta=-12000, x=50, y=70))
        self.assertEqual(app.zoom, 0.25)

    def test_all_strategies_use_real_reflected_contours(self) -> None:
        piece = self.pieces[0]
        piece.normal = piece.mirror_x = piece.mirror_y = 2
        before = list(piece.vertices)
        for width in (1500, 1400, 1300):
            layout = create_layout(self.pieces, width, 5)
            self.assertEqual(Counter(pl.kind for pl in layout.placements), {"S": 13, "X": 2, "Y": 2})
            self.assertFalse(layout.collisions)
            anchor, *copies = [p for p in layout.placements if p.piece is piece]
            for pl in copies:
                if pl.kind == "X":
                    self.assertGreater(pl.x, anchor.x)
                    self.assertEqual(pl.y, anchor.y)
                elif pl.kind == "Y":
                    self.assertGreater(pl.y, anchor.y)
                    self.assertEqual(pl.x, anchor.x)
                for (ox, oy), (x, y) in zip(anchor.contour, pl.contour):
                    self.assertAlmostEqual(x - pl.x, piece.width - (ox - anchor.x)
                                           if pl.kind == "X" else ox - anchor.x)
                    self.assertAlmostEqual(y - pl.y, piece.height - (oy - anchor.y)
                                           if pl.kind == "Y" else oy - anchor.y)
                self.assertAlmostEqual(polygon_area(pl.contour), piece.area)
                (a, b), (c, d) = map(pl.transform, piece.grainline)
                self.assertAlmostEqual(b, d)
                source_dx = piece.grainline[1][0] - piece.grainline[0][0]
                self.assertAlmostEqual(c - a, -source_dx if pl.kind == "X" else source_dx)
            for pl in layout.placements:
                for x, y in pl.contour:
                    self.assertGreaterEqual(x, 0)
                    self.assertGreaterEqual(y, 0)
                    self.assertLessEqual(x, layout.used_length + 1e-8)
                    self.assertLessEqual(y, layout.fabric_width + 1e-8)
        self.assertEqual(piece.vertices, before)

    def test_wrong_inputs_preserve_quantities(self) -> None:
        piece = self.pieces[0]
        for changes in (dict(normal=-1), dict(mirror_x=-1), dict(mirror_y=1.5),
                        dict(grainline=None), dict(grainline=((0, 0), (0, 1))),
                        dict(mirror_y=5)):
            with self.subTest(changes=changes):
                invalid = replace(piece, **changes)
                before = invalid.counts
                width = piece.height + 1
                with self.assertRaises(ValueError):
                    create_layout([invalid], width, 5)
                self.assertEqual(invalid.counts, before)
        for width, gap in ((float("nan"), 5), (1500, float("inf")), (1500, -1)):
            with self.assertRaises(ValueError):
                create_layout([piece], width, gap)

    def test_collision_edge_cases(self) -> None:
        rect = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertTrue(polygons_overlap(rect, rect[::-1]))
        self.assertTrue(polygons_overlap(rect, [(x + 5, y) for x, y in rect]))
        self.assertTrue(polygons_overlap(rect, [(x / 2 + 1, y / 2 + 1) for x, y in rect]))
        self.assertFalse(polygons_overlap(rect, [(x + 10, y) for x, y in rect]))
        self.assertFalse(polygons_overlap(rect, [(x + 10, y + 10) for x, y in rect]))
        concave = [(0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10)]
        notch = [(3, 3), (6, 3), (6, 6), (3, 6)]
        self.assertFalse(polygons_overlap(concave, notch))
        self.assertFalse(simple_contour([(0, 0), (10, 10), (0, 10), (10, 0)]))
        piece = replace(self.pieces[0], vertices=rect)
        overlapping = [Placement(piece, 1, 0, 0, "S"), Placement(piece, 2, 4, 0, "X")]
        self.assertEqual(len(find_collisions(overlapping)), 1)

    def test_svg_exports_shared_contours_and_fabric_axes(self) -> None:
        piece = replace(self.pieces[0], mirror_x=1, mirror_y=1)
        layout = create_layout([piece], 1500, 5)
        with TemporaryDirectory() as temp:
            path = Path(temp) / "test.svg"
            save_svg(layout, path)
            root = ElementTree.parse(path).getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertEqual(root.get("viewBox"), f"0 0 {layout.used_length} {layout.fabric_width}")
        groups = root.findall("s:g", ns)
        self.assertEqual([group.get("id") for group in groups], ["S1", "X2", "Y3"])
        for group, pl in zip(groups, layout.placements):
            points = group.find("s:polygon", ns).get("points").split()
            self.assertEqual(points, [f"{x:.6f},{1500 - y:.6f}" for x, y in pl.contour])

    def test_reference_accepts_legacy_no_rotation_step(self) -> None:
        piece = self.pieces[0]
        layout = create_layout([piece], 1500, 5)
        with TemporaryDirectory() as temp:
            path = Path(temp) / "legacy.svg"
            save_svg(layout, path)
            root = ElementTree.parse(path).getroot()
            root.find("{*}g").set("data-rotation-step", "\u0059\u006f\u006b")
            ElementTree.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
            _, rows = read_reference(path, [piece])
        self.assertEqual(rows[0][1], "None")

if __name__ == "__main__":
    unittest.main(verbosity=2)

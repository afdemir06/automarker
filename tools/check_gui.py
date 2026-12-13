from __future__ import annotations
from typing import Any
import tkinter as tk
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from assyst_marker_prototype import CARD_WIDTH, MarkerApp

root = tk.Tk()
try:
    with patch("tkinter.messagebox.showerror", side_effect=AssertionError), \
         patch("tkinter.messagebox.askyesno", return_value=True), \
         patch("tkinter.messagebox.showwarning") as warning:
        app = MarkerApp(root)
        root.update()
        assert not app.included_rows
        assert app.length_var.get() == "50"
        assert not app.card_columns
        assert not app.card_panel.winfo_ismapped()
        assert app.canvases[0].find_withtag("fabric")
        assert app.top_ruler.find_all() and app.left_ruler.find_all()
        assert app.marker_values["Y/T"].get() == "Y/T  0 / 0"

        app.open_piece_picker()
        root.update()
        app.picker.focus_force()
        app.piece_tree.focus_set()
        root.update()
        assert len(app.piece_tree.get_children()) == 12
        assert app.piece_tree.item("0", "text") == app.pieces[0].name
        assert app.piece_tree.item("0", "values") == ("□", "1", "0", "0", "None")

        def open_editor(row: int, column: int) -> Any:
            x, y, w, h = app.piece_tree.bbox(row, column)
            app.edit_piece_quantity(SimpleNamespace(x=x + w // 2, y=y + h // 2))
            root.update()
            return app.piece_tree.winfo_children()[0]

        def edit(row: int, column: int, value: Any) -> None:
            entry = open_editor(row, column)
            entry.delete(0, "end")
            entry.insert(0, value)
            entry.event_generate("<Return>")
            root.update()

        app.piece_tree.event_generate("<Control-a>")
        root.update()
        assert len(app.piece_tree.selection()) == 12
        app.bulk_value.set("180")
        app.apply_bulk_edit()
        assert all(p.rotation == "180" for p in app.draft)
        assert all(p.rotation == "None" for p in app.pieces)

        for row in ("0", "1"):
            x, y, w, h = app.piece_tree.bbox(row, "#1")
            app.piece_tree.event_generate("<Button-1>", x=x + w // 2, y=y + h // 2)
            root.update()
        assert app.draft_rows == {0, 1}
        edit("0", "#2", "-1")
        assert warning.call_count == 1
        assert app.draft[0].counts == (1, 0, 0)
        edit("1", "#2", "2")
        edit("1", "#3", "2")
        app.confirm_picker()
        root.update()
        assert not app.picker.winfo_exists()
        assert app.included_rows == {0, 1}
        assert len(app.card_columns) == 5
        assert [len(slots) for _, _, slots in app.card_columns] == [1, 1, 1, 1, 1]
        assert len(app.card_items) == 5
        assert not app.workspace
        assert app.marker_values["Y/T"].get() == "Y/T  0 / 5"
        assert [button.cget("text") for button in app.filter_buttons.winfo_children()] == ["Tümü", "40"]
        app.filter_buttons.winfo_children()[1].invoke()
        assert app.size_filter == "40" and len(app.card_columns) == 5
        app.set_size_filter(None)

        for placed, index in enumerate((0, 1, 3), 1):
            time = 1000 + 1000 * index
            x, y = index * CARD_WIDTH + 25, 8
            if index == 3:
                app.card_canvas.event_generate("<ButtonPress-3>", x=x, y=y, time=time)
                app.add_active_card()
            else:
                app.card_canvas.event_generate("<ButtonPress-1>", x=x, y=y, time=time)
                app.card_canvas.event_generate("<ButtonRelease-1>", x=x, y=y, time=time + 10)
            root.update()
            assert sum(app.canvases[0].type(item) == "polygon"
                       for item in app.canvases[0].find_all()) == placed
        assert app.card_canvas.itemcget(app.card_items[0][5], "text") == "✓"
        assert Counter(p.kind for p in app.workspace) == {"S": 2, "X": 1}
        first = app.workspace[0]
        canvas = app.canvases[0]
        (x1, y1, x2, y2) = canvas.bbox(f"copy:{first.instance_no}")
        x = int((x1 + x2) / 2 - canvas.canvasx(0))
        y = int((y1 + y2) / 2 - canvas.canvasy(0))
        app.hit_piece = lambda _event: first.instance_no
        canvas.event_generate("<ButtonPress-1>", x=x, y=y, time=5000)
        canvas.event_generate("<ButtonRelease-1>", x=x, y=y, time=5010)
        assert app.workspace[0].angle == 0
        app.rotate_selection(90)
        assert app.workspace[0].angle == 0
        app.rotate_selection(180)
        assert app.workspace[0].angle == 180
        canvas.event_generate("<ButtonPress-1>", x=x, y=y, time=7000)
        canvas.event_generate("<B1-Motion>", x=x, y=y - 50, time=7100)
        assert app.workspace[0].y == first.y
        assert canvas.find_withtag("drag-preview")
        canvas.event_generate("<ButtonRelease-1>", x=x, y=y - 50, time=7110)
        assert app.workspace[0].y > first.y
        assert not canvas.find_withtag("drag-preview")
        canvas.event_generate("<MouseWheel>", x=x, y=y, delta=120)
        assert app.zoom > 1
        for time in (9000, 9100):
            canvas.event_generate("<ButtonPress-1>", x=x, y=y, time=time)
            canvas.event_generate("<ButtonRelease-1>", x=x, y=y, time=time + 10)
        assert len(app.workspace) == 2
        app.select_all_placed()
        app.link_selected()
        app.select_all_placed()
        app.lock_selection()
        app.return_unlocked()
        assert len(app.workspace) == 2 and len(app.links) == 1
        app.lock_selection()
        app.unlink_selected()
        app.generate_layouts(draft=True)
        if app.search_window is not None:
            root.wait_window(app.search_window)
        assert Counter(p.kind for p in app.workspace) == {"S": 3, "X": 2}
        assert app.search_var.get() == "1" and app.search_seconds() == 60
        app.search_seconds = lambda: 0.05
        app.generate_layouts()
        if app.search_window is not None:
            root.wait_window(app.search_window)
        assert Counter(p.kind for p in app.workspace) == {"S": 3, "X": 2}
        assert not app.footer_progress.winfo_ismapped()
        assert app.marker_values["Y/T"].get() == "Y/T  5 / 5"
        previous = list(app.workspace)
        app.apply_fabric_settings("20", "1500", "5")
        assert app.workspace == previous and app.fabric()[0] == 20_000
        try:
            app.apply_fabric_settings("20", "1", "5")
        except ValueError:
            assert app.workspace == previous and app.fabric()[1] == 1500
        else:
            raise AssertionError("Invalid fabric dimensions were applied")
        with TemporaryDirectory() as directory:
            svg = Path(directory) / "marker.svg"
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(svg)), \
                 patch("tkinter.messagebox.showinfo"):
                app.export_svg()
            assert svg.is_file() and "<svg" in svg.read_text(encoding="utf-8")

        app.open_piece_picker()
        app.set_pick("1", False)
        app.close_picker()
        assert app.included_rows == {0, 1}
        assert len(app.card_columns) == 5
        print(f"Tk {root.tk.call('info', 'patchlevel')}: GUI OK")
finally:
    root.destroy()

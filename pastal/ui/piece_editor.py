from __future__ import annotations
from typing import Any

import re
from dataclasses import replace
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox
from pastal.config import EDITABLE_FIELDS, ROTATIONS
from pastal.sources.dpe import build_style_pieces


class PieceEditorMixin:
    def open_piece_picker(self) -> None:
        if self.dpe_jobs:
            self.open_dpe_job_editor()
            return
        if not self.pieces:
            messagebox.showwarning("Piece file missing", "Load DXF/RUL or Assyst DPE first.")
            return
        self.draft = [replace(piece) for piece in self.pieces]
        self.draft_rows = set(self.included_rows)
        self.finish_cell = None
        dialog = tk.Toplevel(self.root)
        self.picker = dialog
        dialog.title("Kalıp Seç")
        dialog.transient(self.root)
        dialog.geometry("680x530")
        dialog.minsize(620, 400)
        dialog.protocol("WM_DELETE_WINDOW", self.close_picker)
        dialog.bind("<Escape>", lambda _event: self.close_picker())
        content = ttk.Frame(dialog, padding=12)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="Satırı kullanmak için işaretleyin. Adet veya açı hücresini çift tıklayarak düzenleyin.").pack(anchor="w")
        table = ttk.Frame(content)
        table.pack(fill="both", expand=True, pady=8)
        columns = ("pick", *EDITABLE_FIELDS.values())
        self.piece_tree = ttk.Treeview(table, columns=columns, show="tree headings", selectmode="extended")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.piece_tree.yview)
        self.piece_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.piece_tree.pack(side="left", fill="both", expand=True)
        self.piece_tree.heading("#0", text="Kalıp")
        self.piece_tree.column("#0", width=200)
        self.piece_tree.heading("pick", text="Kullan")
        self.piece_tree.column("pick", width=60, stretch=False, anchor="center")
        for label, key in EDITABLE_FIELDS.items():
            self.piece_tree.heading(key, text="Dönüş Adımı" if key == "rotation" else label)
            self.piece_tree.column(key, width=95 if key == "rotation" else 55,
                                   anchor="center", stretch=False)
        for row, piece in enumerate(self.draft):
            self.piece_tree.insert("", "end", iid=str(row), text=piece.name,
                                   values=(self.pick_mark(row), *piece.counts, piece.rotation))
        for shortcut in ("<Control-a>", "<Control-A>"):
            self.piece_tree.bind(shortcut, self.select_all_pieces)
        self.piece_tree.bind("<Button-1>", self.toggle_pick)
        self.piece_tree.bind("<Double-1>", self.edit_piece_quantity)

        bulk = ttk.Frame(content)
        bulk.pack(fill="x", pady=(0, 8))
        ttk.Button(bulk, text="İşaretle", command=lambda: self.mark_rows(True)).pack(side="left")
        ttk.Button(bulk, text="İşareti Kaldır", command=lambda: self.mark_rows(False)).pack(side="left", padx=4)
        self.bulk_field = ttk.Combobox(bulk, values=tuple(EDITABLE_FIELDS), state="readonly", width=12)
        self.bulk_field.set("Rotation step")
        self.bulk_field.pack(side="left", padx=(10, 0))
        self.bulk_value = ttk.Combobox(bulk, width=6)
        self.bulk_value.pack(side="left", padx=4)
        self.bulk_field.bind("<<ComboboxSelected>>", self.update_bulk_value)
        self.update_bulk_value()
        ttk.Button(bulk, text="Seçilenlere Uygula", command=self.apply_bulk_edit).pack(side="left")

        footer = ttk.Frame(content)
        footer.pack(fill="x")
        ttk.Label(footer, text="Ctrl+A tüm satırları seçer.").pack(side="left")
        ttk.Button(footer, text="Seçimi Uygula", command=self.confirm_picker).pack(side="right")
        ttk.Button(footer, text="İptal", command=self.close_picker).pack(side="right", padx=4)
        dialog.grab_set()
        self.piece_tree.focus_set()

    def open_dpe_job_editor(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Assyst DPE · Kalıp ve Beden Adetleri")
        dialog.transient(self.root)
        dialog.geometry("1020x570")
        dialog.minsize(850, 440)
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        main = ttk.Frame(dialog, padding=12)
        main.pack(fill="both", expand=True)
        selector = ttk.Frame(main)
        selector.pack(fill="x")
        ttk.Label(selector, text="Assyst stili").pack(side="left")
        style = ttk.Combobox(selector, values=tuple(self.dpe_jobs), state="readonly", width=38)
        style.pack(side="left", padx=8)
        ttk.Label(selector, text="Use arrow keys to navigate the tables.").pack(side="left")
        editor = ttk.Frame(main)
        editor.pack(fill="both", expand=True, pady=8)
        panels = {}
        totals = ttk.Label(main)
        totals.pack(anchor="w")

        def table(parent: ttk.Frame, headings: tuple[str, ...]) -> tuple[ttk.Frame, tk.Canvas]:
            frame = ttk.Frame(parent)
            frame.pack(side="left", fill="both", expand=True, padx=(0, 8))
            canvas = tk.Canvas(frame, background="#f6f6f6", highlightthickness=0)
            scroll = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
            scroll.pack(side="right", fill="y")
            canvas.pack(side="left", expand=True, fill="both")
            canvas.configure(yscrollcommand=scroll.set)
            grid = ttk.Frame(canvas, padding=5)
            window = canvas.create_window(0, 0, window=grid, anchor="nw")
            grid.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
            grid.columnconfigure(0, weight=1)
            for col, title in enumerate(headings):
                ttk.Label(grid, text=title, font=("Segoe UI", 9, "bold")).grid(
                    row=0, column=col, sticky="w", padx=4, pady=4)
            return grid, canvas

        def bind_table_arrows(tables: tuple[tuple[dict[tuple[int, int], tk.Widget], tk.Canvas], ...]) -> None:
            for column_table, (cells, canvas) in enumerate(tables):
                for (row, col), widget in cells.items():
                    for key, (dr, dc) in {"Up": (-1, 0), "Down": (1, 0),
                                          "Left": (0, -1), "Right": (0, 1)}.items():
                        def move(_event: tk.Event | None, t: int=column_table, r: int=row,
                                 c: int=col, dy: int=dr, dx: int=dc) -> str:
                            target = tables[t][0].get((r + dy, c + dx))
                            view = tables[t][1]
                            if target is None and dx and 0 <= t + dx < len(tables):
                                candidates, view = tables[t + dx]
                                boundary = min(k[1] for k in candidates) if dx > 0 else max(k[1] for k in candidates)
                                nearest = min((k for k in candidates if k[1] == boundary),
                                              key=lambda k: abs(k[0] - r))
                                target = candidates[nearest]
                            if target is not None:
                                target.focus_set()
                                y = target.winfo_y()
                                start = view.canvasy(0)
                                end = start + view.winfo_height()
                                region = view.bbox("all")
                                if region and region[3]:
                                    if y < start:
                                        view.yview_moveto(y / region[3])
                                    elif y + target.winfo_height() > end:
                                        view.yview_moveto((y + target.winfo_height() - view.winfo_height()) / region[3])
                            return "break"
                        widget.bind(f"<{key}>", move)

        def show_style(_event: tk.Event | None=None) -> None:
            selected = style.get()
            for panel, _, _ in panels.values():
                panel.pack_forget()
            if selected not in panels:
                job = self.dpe_jobs[selected]
                panel = ttk.Frame(editor)
                parts, part_canvas = table(panel, ("Piece", "S", "X", "Y", "Rotation"))
                sizes, size_canvas = table(panel, ("Size code", "Size ratio", "Size group"))
                part_values = {}
                size_values = {}
                part_cells, size_cells = {}, {}
                saved = self.dpe_recipe if self.dpe_recipe and self.dpe_recipe[0] == selected else None
                for row, part in enumerate(job.parts, 1):
                    defaults = saved[1][part.name][:4] if saved else (*part.counts, "None")
                    values = [tk.StringVar(master=dialog, value=str(value)) for value in defaults]
                    part_values[part.name] = values
                    ttk.Label(parts, text=part.name).grid(row=row, column=0, sticky="w", padx=4, pady=3)
                    for col, var in enumerate(values[:3], 1):
                        widget = ttk.Spinbox(parts, from_=0, to=2000, textvariable=var, width=4)
                        widget.grid(row=row, column=col, padx=3)
                        part_cells[row, col] = widget
                    turn = ttk.Combobox(parts, values=tuple(ROTATIONS), textvariable=values[3],
                                        state="readonly", width=6)
                    turn.grid(row=row, column=4, padx=3)
                    part_cells[row, 4] = turn
                for row, size in enumerate(job.sizes, 1):
                    defaults = saved[2][size] if saved else (int(row == 1), "")
                    ratio, group = [tk.StringVar(master=dialog, value=str(value)) for value in defaults]
                    size_values[size] = ratio, group
                    ttk.Label(sizes, text=size).grid(row=row, column=0, sticky="w", padx=4, pady=3)
                    ratio_box = ttk.Spinbox(sizes, from_=0, to=2000, textvariable=ratio, width=6)
                    group_box = ttk.Entry(sizes, textvariable=group, width=12)
                    ratio_box.grid(row=row, column=1, padx=3)
                    group_box.grid(row=row, column=2, padx=3)
                    size_cells[row, 1], size_cells[row, 2] = ratio_box, group_box
                bind_table_arrows(((part_cells, part_canvas), (size_cells, size_canvas)))
                panels[selected] = panel, part_values, size_values
                for values in (*part_values.values(), *size_values.values()):
                    for var in values:
                        var.trace_add("write", refresh_totals)
            panels[selected][0].pack(fill="both", expand=True)
            refresh_totals()

        def count(var: tk.StringVar) -> int:
            value = var.get().strip()
            if not re.fullmatch(r"[0-9]{1,4}", value) or int(value) > 2000:
                raise ValueError("Enter an integer from 0 to 2000 for quantities and size ratios.")
            return int(value)

        def read_inputs() -> tuple[dict[str, tuple[int, int, int, str, str]], dict[str, tuple[int, str]]]:
            _, part_values, size_values = panels[style.get()]
            parts = {name: (*(count(var) for var in values[:3]), values[3].get(), "")
                     for name, values in part_values.items()}
            sizes = {size: (count(values[0]), values[1].get().strip()) for size, values in size_values.items()}
            return parts, sizes

        def refresh_totals(*_args: Any) -> None:
            try:
                parts, sizes = read_inputs()
            except ValueError:
                totals.config(text="Check quantity and size-ratio fields.")
                return
            per_set = sum(sum(values[:3]) for values in parts.values())
            sets = sum(ratio for ratio, _ in sizes.values())
            totals.config(text=f"Pieces per size set: {per_set} pieces   ·   Total size sets: {sets}   ·   To place: {per_set * sets}")

        def apply() -> None:
            selected = style.get()
            job = self.dpe_jobs[selected]
            try:
                parts, sizes = read_inputs()
                pieces = build_style_pieces(job, parts, sizes)
            except ValueError as exc:
                messagebox.showwarning("DPE marker settings", str(exc), parent=dialog)
                return
            previous_style = self.dpe_recipe[0] if self.dpe_recipe else None
            if not self.workspace and previous_style != selected:
                self.width_var.set(f"{job.width:g}")
            self.pieces = pieces
            self.included_rows = set(range(len(pieces)))
            self.dpe_recipe = selected, parts, sizes
            self.reference = None
            self.reference_status.config(text=f"Style: {selected} · {sum(sum(p.counts) for p in pieces)} pieces")
            dialog.destroy()
            self.draw_cards()
            self.draw_workspace()

        footer = ttk.Frame(main)
        footer.pack(fill="x", pady=(8, 0))
        ttk.Label(footer, text="A size ratio of 0 excludes that size. Create piece groups in the marker preview.").pack(side="left")
        ttk.Button(footer, text="Uygula", command=apply).pack(side="right")
        ttk.Button(footer, text="İptal", command=dialog.destroy).pack(side="right", padx=6)
        style.set(self.dpe_recipe[0] if self.dpe_recipe else next(iter(self.dpe_jobs)))
        style.bind("<<ComboboxSelected>>", show_style)
        show_style()

    def pick_mark(self, row: int) -> str:
        return "✓" if row in self.draft_rows else "□"

    def toggle_pick(self, event: tk.Event) -> str | None:
        row = self.piece_tree.identify_row(event.y)
        if row and self.piece_tree.identify_column(event.x) == "#1":
            if self.validate_open_cell():
                self.set_pick(row, int(row) not in self.draft_rows)
            self.piece_tree.focus_set()
            return "break"

    def set_pick(self, row: int | str, enabled: bool) -> None:
        if enabled:
            self.draft_rows.add(int(row))
        else:
            self.draft_rows.discard(int(row))
        self.piece_tree.set(row, "pick", self.pick_mark(int(row)))

    def mark_rows(self, enabled: bool) -> None:
        if self.validate_open_cell():
            for row in self.piece_tree.selection():
                self.set_pick(row, enabled)

    def validate_open_cell(self) -> bool:
        return self.finish_cell is None or self.finish_cell()

    def close_picker(self) -> None:
        self.finish_cell = None
        self.picker.destroy()

    def confirm_picker(self) -> None:
        if not self.validate_open_cell():
            return
        if sum(sum(self.draft[row].counts) for row in self.draft_rows) > 2000:
            messagebox.showwarning("Kalıp sınırı", "Bir pastal için en fazla 2.000 kalıp kopyası seçilebilir.",
                                   parent=self.picker)
            return
        self.pieces = self.draft
        self.included_rows = self.draft_rows
        self.close_picker()
        self.draw_cards()

    def select_all_pieces(self, _event: tk.Event | None=None) -> str:
        self.piece_tree.selection_set(self.piece_tree.get_children())
        return "break"

    def update_bulk_value(self, _event: tk.Event | None=None) -> None:
        rotation = self.bulk_field.get() == "Rotation step"
        self.bulk_value.configure(state="readonly" if rotation else "normal",
                                  values=tuple(ROTATIONS) if rotation else ())
        self.bulk_value.set("None" if rotation else "")

    def apply_bulk_edit(self) -> None:
        if not self.validate_open_cell():
            return
        selected = self.piece_tree.selection()
        if not selected:
            messagebox.showwarning("No piece selected", "Select a piece row for bulk editing.")
            return
        self.apply_piece_value(selected, EDITABLE_FIELDS[self.bulk_field.get()], self.bulk_value.get())

    def apply_piece_value(self, rows: tuple[str, ...] | list[str], field: str,
                          value: str) -> bool:
        if field == "rotation":
            if value not in ROTATIONS:
                messagebox.showwarning("Invalid rotation", "Choose a rotation step from the list.", parent=self.picker)
                return False
        else:
            try:
                value = int(value)
                if value < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Invalid quantity", "Enter nonnegative integers for S, X, and Y.",
                                       parent=self.picker)
                return False
        for row in rows:
            piece = self.draft[int(row)]
            setattr(piece, field, value)
            self.piece_tree.set(row, field, value)
        return True

    def edit_piece_quantity(self, event: tk.Event) -> str | None:
        item = self.piece_tree.identify_row(event.y)
        column = self.piece_tree.identify_column(event.x)
        if not item or column not in ("#2", "#3", "#4", "#5"):
            return "break" if column == "#1" else None
        box = self.piece_tree.bbox(item, column)
        if not box or not self.validate_open_cell():
            return "break"
        field = self.piece_tree["columns"][int(column[1:]) - 1]
        x, y, w, h = box
        if field == "rotation":
            entry = ttk.Combobox(self.piece_tree, values=tuple(ROTATIONS), state="readonly")
            entry.set(self.draft[int(item)].rotation)
        else:
            entry = ttk.Entry(self.piece_tree)
            entry.insert(0, self.piece_tree.set(item, field))
            entry.selection_range(0, "end")
        entry.place(x=x, y=y, width=w, height=h)
        entry.focus_set()

        def cancel(_event: tk.Event | None=None) -> str:
            self.finish_cell = None
            entry.unbind("<FocusOut>")
            entry.destroy()
            return "break"

        def commit() -> bool:
            value = entry.get().strip()
            cancel()
            return self.apply_piece_value((item,), field, value)

        def commit_event(_event: tk.Event | None=None) -> str:
            commit()
            return "break"

        self.finish_cell = commit
        entry.bind("<Return>", commit_event)
        entry.bind("<Escape>", cancel)
        if field == "rotation":
            entry.bind("<<ComboboxSelected>>", commit_event)
        else:
            entry.bind("<FocusOut>", commit_event)
        return "break"

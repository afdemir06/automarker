from __future__ import annotations
import math
import tkinter as tk
from typing import Any
from tkinter import ttk

from collections import Counter
from pastal.config import CARD_HEADER, CARD_ROW, CARD_WIDTH, PALETTE
from pastal.geometry.transforms import ink_angle
from pastal.models import Piece, Placement
from pastal.ui.controls import ACCENT, INK
from pastal.visuals import size_colors, size_dividers
from pastal.workspace.inventory import card_group_marks, card_inventory, card_slot, inventory_key


class RenderingMixin:
    def set_size_filter(self, size: str | None) -> None:
        self.size_filter = size
        self.draw_cards()

    def draw_size_filters(self, sizes: list[str], colors: dict[str, str]) -> None:
        for widget in self.filter_buttons.winfo_children():
            widget.destroy()
        if len(sizes) > 7:
            choices = ttk.Combobox(self.filter_buttons, values=("Tümü", *sizes),
                                   state="readonly", width=14)
            choices.current(sizes.index(self.size_filter) + 1 if self.size_filter in sizes else 0)
            choices.bind("<<ComboboxSelected>>", lambda _event: self.set_size_filter(
                sizes[choices.current() - 1] if choices.current() else None))
            choices.pack(fill="x")
            return
        for index, size in enumerate((None, *sizes)):
            selected = self.size_filter == size
            tk.Button(self.filter_buttons, text="Tümü" if size is None else size,
                      command=lambda value=size: self.set_size_filter(value),
                      font=("Segoe UI", 9, "bold" if selected else "normal"),
                      relief="flat", borderwidth=0, padx=5, pady=2,
                      background=ACCENT if selected else colors.get(size, "#edf1f5"),
                      foreground="white" if selected else INK, activebackground="#d6e9fa").grid(
                          row=index // 2, column=index % 2, sticky="ew", padx=2, pady=1)

    def draw_cards(self) -> None:
        self.card_header.delete("all")
        self.card_canvas.delete("all")
        self.card_items = []
        self.active_card = None
        rows = {row for row in self.included_rows if any(self.pieces[row].counts)}
        sizes = sorted({str(self.pieces[row].size) for row in rows})
        if self.size_filter not in sizes:
            self.size_filter = None
        colors = size_colors((), sizes)
        self.draw_size_filters(sizes, colors)
        self.card_columns = card_inventory(self.pieces, {
            row for row in rows if self.size_filter is None or str(self.pieces[row].size) == self.size_filter
        })
        self.card_badges = []
        self.refresh_workspace_status(self.workspace)
        if not self.card_columns:
            self.card_panel.pack_forget()
            self.gallery_title.config(text="Kalıp Seç ile kullanılacak parçaları ve adetleri belirleyin.")
            return
        self.gallery_title.config(text="Tıkla: masaya indir  •  Sağ tık: aşağı ok için seç")
        self.card_panel.pack(fill="x", pady=(3, 0))
        width = len(self.card_columns) * CARD_WIDTH
        body_height = max(len(slots) for _, _, slots in self.card_columns) * CARD_ROW
        for column, (name, kind, slots) in enumerate(self.card_columns):
            x = column * CARD_WIDTH
            self.card_header.create_rectangle(x + 2, 1, x + CARD_WIDTH - 2, CARD_HEADER - 1,
                                              fill="#fff", outline="#c6d1da")
            self.card_header.create_rectangle(x + 5, 5, x + 23, 20, fill="#edf0f7", outline="")
            self.card_header.create_text(x + 14, 12, text=kind, fill="#33415b", font=("Segoe UI", 8, "bold"))
            piece = self.pieces[slots[0][0]]
            badge = self.card_header.create_text(x + CARD_WIDTH - 8, 12, anchor="e", fill=INK,
                                                 font=("Consolas", 9))
            self.card_badges.append(badge)
            self.card_header.create_rectangle(x + 8, 25, x + CARD_WIDTH - 8, 61,
                                              fill="#f3f6f9", outline="#e2e8f0")
            self.draw_card_outline(piece, kind, (x + 11, 27, x + CARD_WIDTH - 11, 58))
            self.card_header.create_text(x + CARD_WIDTH / 2, 73, text=name, width=CARD_WIDTH - 9,
                                         justify="center", fill="#243447", font=("Segoe UI", 8))
            self.card_canvas.create_line(x, 0, x, body_height, fill="#d1dae3")
            for line, (row, ordinal) in enumerate(slots):
                item_piece = self.pieces[row]
                y = line * CARD_ROW + CARD_ROW / 2
                if line % 2:
                    self.card_canvas.create_rectangle(x + 1, y - CARD_ROW / 2, x + CARD_WIDTH,
                                                      y + CARD_ROW / 2, fill="#f7f9fc", outline="")
                color = colors[str(item_piece.size)]
                dot = self.card_canvas.create_oval(x + 7, y - 4, x + 15, y + 4, fill=color, outline="#617083")
                label = self.card_canvas.create_text(x + 21, y, text=item_piece.size, anchor="w",
                                                     font=("Segoe UI", 8), fill="#243447")
                detail = self.card_canvas.create_text(x + CARD_WIDTH - 7, y, text="", anchor="e",
                                                      font=("Segoe UI", 8), fill="#536277")
                self.card_items.append((inventory_key(item_piece, kind), ordinal, color, dot, label, detail,
                                        item_piece.rotation, str(item_piece.size)))
        self.card_canvas.create_line(width - 1, 0, width - 1, body_height, fill="#d1dae3")
        self.card_header.configure(scrollregion=(0, 0, width, CARD_HEADER))
        self.card_canvas.configure(height=min(9 * CARD_ROW, body_height),
                                   scrollregion=(0, 0, width, body_height))
        self.card_canvas.xview_moveto(0)
        self.card_canvas.yview_moveto(0)
        self.refresh_card_inventory()

    def sync_card_header(self, scrollbar: Any, first: str, last: str) -> None:
        scrollbar.set(first, last)
        self.card_header.xview_moveto(first)

    def placed_card_counts(self) -> dict:
        return Counter(inventory_key(pl.piece, pl.kind) for pl in self.workspace)

    def refresh_card_inventory(self) -> None:
        if not self.card_items:
            return
        placed = self.placed_card_counts()
        marks = card_group_marks(self.workspace, self.links, self.returned_groups)
        for badge, (_, kind, slots) in zip(self.card_badges, self.card_columns):
            used = sum(ordinal < placed[inventory_key(self.pieces[row], kind)] for row, ordinal in slots)
            self.card_header.itemconfigure(badge, text=f"{used}/{len(slots)}",
                                           fill="#166534" if used == len(slots) else INK)
        for key, ordinal, color, dot, label, detail, rotation, size in self.card_items:
            used = ordinal < placed[key]
            self.card_canvas.itemconfigure(dot, fill="#cbd3db" if used else color)
            self.card_canvas.itemconfigure(label, text=size + ("*" if (key, ordinal) in marks else ""),
                                           fill="#627183" if used else "#243447")
            self.card_canvas.itemconfigure(detail, text="✓" if used else "" if rotation == "None" else f"{rotation}°")

    def open_card_slot(self, event: tk.Event, *, place: bool = True) -> None:
        column = int(self.card_canvas.canvasx(event.x) // CARD_WIDTH)
        line = int(self.card_canvas.canvasy(event.y) // CARD_ROW)
        slot = card_slot(self.card_columns, column, line)
        if slot is not None:
            self.activate_card(slot, place)

    def open_card_heading(self, event: tk.Event, *, place: bool = True) -> None:
        column = int(self.card_header.canvasx(event.x) // CARD_WIDTH)
        if not 0 <= column < len(self.card_columns):
            return
        _, kind, slots = self.card_columns[column]
        placed = self.placed_card_counts()
        for row, ordinal in slots:
            if ordinal >= placed[inventory_key(self.pieces[row], kind)]:
                self.activate_card((row, kind, ordinal), place)
                return
        self.layout_stat_labels[0].config(text="Bu kartın tüm kopyaları masada.")

    def activate_card(self, slot: tuple[int, str, int], place: bool) -> None:
        row, kind, ordinal = slot
        if ordinal < self.placed_card_counts()[inventory_key(self.pieces[row], kind)]:
            return
        self.active_card = slot
        if place:
            self.show_copy(row, kind)
        else:
            self.layout_stat_labels[0].config(text=f"Kart seçildi: {self.pieces[row].name} · {kind}")

    def add_active_card(self) -> None:
        if self.active_card is None:
            self.layout_stat_labels[0].config(text="Önce şeritteki bir karta sağ tıklayın.")
            return
        row, kind, ordinal = self.active_card
        if ordinal < self.placed_card_counts()[inventory_key(self.pieces[row], kind)]:
            self.layout_stat_labels[0].config(text="Seçili kopya zaten masada.")
            return
        self.show_copy(row, kind)

    def draw_card_outline(self, piece: Piece, kind: str, area: tuple[float, float, float, float]) -> None:
        x1, y1, x2, y2 = area
        scale = min((x2 - x1) / piece.width, (y2 - y1) / piece.height)
        offset_x = (x1 + x2 - piece.width * scale) / 2
        offset_y = (y1 + y2 + piece.height * scale) / 2
        copy = Placement(piece, 1, 0, 0, kind)

        def screen(point: tuple[float, float]) -> tuple[float, float]:
            x, y = point
            return offset_x + x * scale, offset_y - y * scale

        points = [coord for point in copy.contour for coord in screen(point)]
        self.card_header.create_polygon(points, fill="#dbe5ef", outline="#293647")

    def draw_placement(self, canvas: tk.Canvas, placement: Placement, screen: Any, scale: float, tags: tuple[str, ...]=(), color: str | None=None, selected: bool=False) -> None:
        piece = placement.piece
        points = [coord for point in placement.contour for coord in screen(point)]
        canvas.create_polygon(points, fill=color or PALETTE[placement.kind],
                              outline="#0759c5" if selected else "#324a5e",
                              width=3 if selected else 1, tags=tags)
        for path in (*piece.guides, *piece.inner_paths):
            canvas.create_line(*(screen(placement.transform(p)) for p in path),
                               fill="#596b7a", tags=tags)
        if piece.grainline:
            canvas.create_line(*(screen(placement.transform(p)) for p in piece.grainline),
                               fill="#234f42", arrow="last", tags=tags)
        for point in piece.drill_points:
            x, y = screen(placement.transform(point))
            canvas.create_oval(x - scale, y - scale, x + scale, y + scale,
                               outline="#893d24", tags=tags)
        for text, point, height, angle in piece.markings:
            if height * scale >= 2:
                canvas.create_text(*screen(placement.transform(point)), text=text, anchor="w",
                                   angle=ink_angle(placement, point, angle), fill="#203447",
                                   font=("Segoe UI", -max(2, round(height * scale))), tags=tags)

    def draw_workspace(self) -> None:
        canvas = self.canvases[0]
        if self.search_preview:
            layout, links = self.search_preview
            placements = layout.placements
        else:
            placements, links = self.workspace, self.links
            self.refresh_card_inventory()
        try:
            length, width, gap = self.fabric()
        except ValueError:
            return
        canvas.delete("all")
        scale = min(4, (max(110, canvas.winfo_height()) - 72) / width) * self.zoom
        self.workspace_scale = scale
        extent = max((pl.x + pl.shape.width for pl in placements), default=0)
        high = max((pl.y + pl.shape.height for pl in placements), default=0)
        self.workspace_scroll_size = (max(canvas.winfo_width(), 56 + max(length, extent) * scale),
                                      max(canvas.winfo_height(), 72 + width * scale))
        canvas.configure(scrollregion=(0, 0, *self.workspace_scroll_size))

        def screen(point: tuple[float, float]) -> tuple[float, float]:
            return self.workspace_point(point, width)

        canvas.create_rectangle(*screen((0, width)), *screen((length, 0)),
                                outline="#94a3b8", fill="white", tags=("fabric",))
        grid = max(100, self.ruler_step(scale), math.ceil(max(length, width) / 250 / 100) * 100)
        for x in range(grid, math.ceil(length), grid):
            canvas.create_line(*screen((x, 0)), *screen((x, width)), fill="#edf2f7", tags=("fabric",))
        for y in range(grid, math.ceil(width), grid):
            canvas.create_line(*screen((0, width - y)), *screen((length, width - y)),
                               fill="#edf2f7", tags=("fabric",))
        self.draw_rulers()
        self.refresh_workspace_status(placements)
        if not placements:
            return
        colors = self.workspace_colors()
        group_numbers = {number: i for i, group in enumerate(links, 1) for number in group}
        for pl in placements:
            number = pl.instance_no
            self.draw_placement(canvas, pl, screen, scale, (f"copy:{number}",),
                                colors[str(pl.piece.size)], number in self.selected_copies)
            mark = "Kilitli" if number in self.locked else ""
            if number in group_numbers:
                mark = f"G{group_numbers[number]}" + (f" · {mark}" if mark else "")
            if mark:
                center = screen((pl.x + pl.shape.width / 2, pl.y + pl.shape.height / 2))
                canvas.create_text(*center, text=mark, fill="#203447",
                                   font=("Segoe UI", 9, "bold"))
        for x in size_dividers(placements):
            canvas.create_line(*screen((x, width)), *screen((x, 0)), fill="#52677c",
                               dash=(4, 3), width=2)
        canvas.create_line(*screen((extent, width)), *screen((extent, 0)), fill="#0284c7",
                           width=2, dash=(5, 3))
        canvas.create_text(*screen((extent, width + 12 / scale)), text=f"{self.format_decimal(extent / 10)} cm",
                           fill="#036787", anchor="e", font=("Consolas", 9, "bold"))
        if not self.search_preview:
            self.draw_drag_preview()
        if extent > length + 1e-8 or high > width + 1e-8:
            self.layout_stat_labels[0].config(text="Kumaş sınırı aşıldı.")

    @staticmethod
    def format_decimal(value: float, places: int = 2) -> str:
        return f"{value:.{places}f}".replace(".", ",")

    def refresh_workspace_status(self, placements: list[Placement]) -> None:
        _, width, _ = self.fabric()
        extent = max((pl.x + pl.shape.width for pl in placements), default=0)
        area = sum(pl.piece.area for pl in placements)
        efficiency = area / (width * extent) * 100 if extent else 0
        total = sum(sum(self.pieces[row].counts) for row in self.included_rows)
        for key, value in (("Boy", f"{self.format_decimal(extent / 10)} cm"),
                           ("En", f"{self.format_decimal(width / 10)} cm"),
                           ("Vrm", f"%{self.format_decimal(efficiency)}"),
                           ("Y/T", f"{len(placements)} / {total}")):
            self.marker_values[key].set(f"{key}  {value}")
        selected = [pl for pl in placements if pl.instance_no in self.selected_copies] if not self.search_preview else []
        status = f"Ölçek %{self.zoom * 100:.0f}"
        if len(selected) == 1:
            pl = selected[0]
            status = f"{pl.piece.name} · {pl.piece.size} · {pl.angle:g}°   |   {status}"
        elif selected:
            status = f"{len(selected)} kalıp seçili   |   {status}"
        elif not self.included_rows:
            status = "Kalıp Seç ile başlayın."
        self.layout_stat_labels[0].config(text=status)

    def sync_workspace_scroll(self, bar: ttk.Scrollbar, first: str, last: str) -> None:
        bar.set(first, last)
        self.draw_rulers()

    @staticmethod
    def ruler_step(scale: float) -> int:
        minimum = max(10, math.ceil(10 / scale))
        magnitude = 10 ** (len(str(minimum)) - 1)
        return next(magnitude * factor for factor in (1, 2, 5, 10) if magnitude * factor >= minimum)

    def draw_rulers(self) -> None:
        if not self.canvases:
            return
        canvas = self.canvases[0]
        try:
            length, width, _ = self.fabric()
        except ValueError:
            return
        scale = self.workspace_scale
        step = self.ruler_step(scale)
        for ruler, origin, limit, span, horizontal in (
            (self.top_ruler, 28 - canvas.canvasx(0), length, canvas.winfo_width(), True),
            (self.left_ruler, 44 - canvas.canvasy(0), width, canvas.winfo_height(), False),
        ):
            ruler.delete("all")
            start = max(0, math.ceil(-origin / scale / step))
            end = min(math.floor(limit / step), math.floor((span - origin) / scale / step))
            for index in range(start, end + 1):
                position = origin + index * step * scale
                major = index % 5 == 0
                if horizontal:
                    ruler.create_line(position, 13 if major else 18, position, 24, fill="#64748b")
                    if major:
                        ruler.create_text(position + 3, 8, text=str(index * step // 10),
                                          anchor="w", fill=INK, font=("Consolas", 8))
                else:
                    ruler.create_line(29 if major else 34, position, 40, position, fill="#64748b")
                    if major:
                        ruler.create_text(27, position, text=str(index * step // 10),
                                          anchor="e", fill=INK, font=("Consolas", 8))

    def update_pointer_coordinates(self, event: tk.Event) -> None:
        canvas = self.canvases[0]
        length, width, _ = self.fabric()
        x = (canvas.canvasx(event.x) - 28) / self.workspace_scale
        y = (canvas.canvasy(event.y) - 44) / self.workspace_scale
        if 0 <= x <= length and 0 <= y <= width:
            self.pointer_text.set(f"X {self.format_decimal(x / 10)}  Y {self.format_decimal(y / 10)} cm")
        else:
            self.pointer_text.set("X —    Y — cm")

    def workspace_point(self, point: tuple[float, float], width: float) -> tuple[float, float]:
        x, y = point
        return 28 + x * self.workspace_scale, 44 + (width - y) * self.workspace_scale

    def workspace_colors(self) -> dict:
        return size_colors(self.workspace, (self.pieces[row].size for row in self.included_rows))

    def resize_canvas(self, index: int) -> None:
        self.draw_workspace()

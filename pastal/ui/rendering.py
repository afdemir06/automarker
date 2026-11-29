from __future__ import annotations
import tkinter as tk
from typing import Any

from collections import Counter
from pastal.config import CARD_HEADER, CARD_ROW, CARD_WIDTH, PALETTE
from pastal.geometry.transforms import ink_angle
from pastal.models import Piece, Placement
from pastal.visuals import size_colors, size_dividers
from pastal.workspace.inventory import card_group_marks, card_inventory, card_slot, inventory_key


class RenderingMixin:
    def draw_cards(self) -> None:
        self.card_header.delete("all")
        self.card_canvas.delete("all")
        self.card_items = []
        self.card_columns = card_inventory(self.pieces, self.included_rows)
        if not self.card_columns:
            self.card_panel.pack_forget()
            self.gallery_title.config(text="No piece selected. Use Select pieces… to begin.")
            return
        self.gallery_title.config(text="Piece cards · Double-click a size row to add it to the marker.")
        self.card_panel.pack(fill="x", pady=(3, 0))
        colors = size_colors((), (self.pieces[row].size for row in self.included_rows))
        width = len(self.card_columns) * CARD_WIDTH
        body_height = max(len(slots) for _, _, slots in self.card_columns) * CARD_ROW
        for column, (name, kind, slots) in enumerate(self.card_columns):
            x = column * CARD_WIDTH
            self.card_header.create_rectangle(x, 0, x + CARD_WIDTH, CARD_HEADER, fill="#fff", outline="#c6d1da")
            self.card_header.create_rectangle(x + 5, 5, x + 23, 20, fill="#edf0f7", outline="")
            self.card_header.create_text(x + 14, 12, text=kind, fill="#33415b", font=("Segoe UI", 8, "bold"))
            piece = self.pieces[slots[0][0]]
            self.draw_card_outline(piece, kind, (x + 11, 21, x + CARD_WIDTH - 11, 56))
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
        for key, ordinal, color, dot, label, detail, rotation, size in self.card_items:
            used = ordinal < placed[key]
            self.card_canvas.itemconfigure(dot, fill="#cbd3db" if used else color)
            self.card_canvas.itemconfigure(label, text=size + ("*" if (key, ordinal) in marks else ""),
                                           fill="#627183" if used else "#243447")
            self.card_canvas.itemconfigure(detail, text="✓" if used else "" if rotation == "None" else f"{rotation}°")

    def open_card_slot(self, event: tk.Event) -> None:
        column = int(self.card_canvas.canvasx(event.x) // CARD_WIDTH)
        line = int(self.card_canvas.canvasy(event.y) // CARD_ROW)
        slot = card_slot(self.card_columns, column, line)
        if slot:
            row, kind, ordinal = slot
            if ordinal >= self.placed_card_counts()[inventory_key(self.pieces[row], kind)]:
                self.show_copy(row, kind)

    def open_card_heading(self, event: tk.Event) -> None:
        column = int(self.card_header.canvasx(event.x) // CARD_WIDTH)
        if not 0 <= column < len(self.card_columns):
            return
        _, kind, slots = self.card_columns[column]
        placed = self.placed_card_counts()
        for row, ordinal in slots:
            if ordinal >= placed[inventory_key(self.pieces[row], kind)]:
                self.show_copy(row, kind)
                break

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
        self.card_header.create_polygon(points, fill="#fff", outline="#293647")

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

        if not placements:
            self.layout_stat_labels[0].config(
                text=f"Zoom {self.zoom * 100:.0f}% · Double-click a piece card to add it.")
            return
        canvas.create_rectangle(*screen((0, width)), *screen((length, 0)),
                                outline="#222", fill="#fffdf5")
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
        canvas.create_line(*screen((extent, width)), *screen((extent, 0)), fill="#a83e26", width=3)
        canvas.create_text(*screen((extent, width + 14 / scale)), text="Finish", fill="#a83e26",
                           anchor="e", font=("Segoe UI", 9, "bold"))
        if not self.search_preview:
            self.draw_drag_preview()
        total_area = sum(pl.piece.area for pl in placements)
        used = total_area / (width * extent)
        status = (f"{len(placements)} pieces · Used length {extent / 1000:.3f} / {length / 1000:g} m"
                  f" · Utilization {used * 100:.1f}% · Zoom {self.zoom * 100:.0f}%")
        if extent > length + 1e-8 or high > width + 1e-8:
            status += " · Fabric boundary exceeded"
        self.layout_stat_labels[0].config(text=status)

    def workspace_point(self, point: tuple[float, float], width: float) -> tuple[float, float]:
        x, y = point
        return 28 + x * self.workspace_scale, 44 + (width - y) * self.workspace_scale

    def workspace_colors(self) -> dict:
        return size_colors(self.workspace, (self.pieces[row].size for row in self.included_rows))

    def resize_canvas(self, index: int) -> None:
        self.draw_workspace()

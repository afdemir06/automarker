from __future__ import annotations

import math
from collections import Counter
from dataclasses import replace
import tkinter as tk
from tkinter import messagebox
from pastal.config import PALETTE, ROTATIONS
from pastal.geometry.collisions import can_place
from pastal.geometry.transforms import copy_bounds, rotated_copy, rotated_group, translate_copies
from pastal.workspace.editing import find_copy_position, snap_drop
from pastal.workspace.groups import snap_group
from pastal.workspace.inventory import inventory_key, small_copy_ids


class WorkspaceCanvasMixin:
    def show_copy(self, row, kind):
        piece = self.pieces[row]
        for group in self.returned_groups:
            if any(inventory_key(pl.piece, pl.kind) == inventory_key(piece, kind) for pl in group):
                try:
                    self.restore_group(group)
                except ValueError as exc:
                    messagebox.showwarning("Bağlı grup yerleştirilemedi", str(exc), parent=self.root)
                return
        quota = piece.counts[tuple(PALETTE).index(kind)]
        if sum(pl.piece.block_name == piece.block_name and pl.piece.size == piece.size
               and pl.kind == kind for pl in self.workspace) >= quota:
            self.layout_stat_labels[0].config(text=f"{piece.name} · {kind} adedi doldu ({quota}).")
            return
        try:
            candidate = find_copy_position(piece, kind, self.workspace, *self.fabric())
            if candidate is None:
                raise ValueError("Bu kalıp için kumaş sınırları içinde boş yer bulunamadı.")
        except ValueError as exc:
            messagebox.showwarning("Kalıp yerleştirilemedi", str(exc), parent=self.root)
            return
        self.workspace.append(candidate)
        self.draw_workspace()
        canvas = self.canvases[0]
        left = canvas.canvasx(0)
        right = canvas.canvasx(canvas.winfo_width())
        start = 28 + candidate.x * self.workspace_scale
        end = start + candidate.shape.width * self.workspace_scale
        if start < left or end > right:
            canvas.xview_moveto(max(0, start - 28) / self.workspace_scroll_size[0])
        _, width, _ = self.fabric()
        _, top = self.workspace_point((candidate.x, candidate.y + candidate.shape.height), width)
        bottom = top + candidate.shape.height * self.workspace_scale
        if top < canvas.canvasy(0) or bottom > canvas.canvasy(canvas.winfo_height()):
            canvas.yview_moveto(max(0, top - 20) / self.workspace_scroll_size[1])

    def hit_piece(self, event):
        canvas = self.canvases[0]
        x, y = canvas.canvasx(event.x), canvas.canvasy(event.y)
        for item in reversed(canvas.find_overlapping(x, y, x, y)):
            if canvas.type(item) != "polygon":
                continue
            for tag in canvas.gettags(item):
                if tag.startswith("copy:"):
                    return int(tag[5:])
        return None

    def press_piece(self, event):
        number = self.hit_piece(event)
        self.pointer = None
        if number is not None and not self.group_for(number) & self.locked:
            original = next(pl for pl in self.workspace if pl.instance_no == number)
            canvas = self.canvases[0]
            self.pointer = (original, (canvas.canvasx(event.x) - 28) / self.workspace_scale,
                            (canvas.canvasy(event.y) - 44) / self.workspace_scale, False)

    def drag_piece(self, event):
        if self.pointer is None:
            return
        original, x, y, dragged = self.pointer
        canvas = self.canvases[0]
        dx = (canvas.canvasx(event.x) - 28) / self.workspace_scale - x
        dy = y - (canvas.canvasy(event.y) - 44) / self.workspace_scale
        if not dragged and math.hypot(dx, dy) * self.workspace_scale < 4:
            return
        self.pointer = original, x, y, True
        self.drag_preview = replace(original, x=original.x + dx, y=original.y + dy)
        self.draw_drag_preview()

    def draw_drag_preview(self):
        canvas = self.canvases[0]
        canvas.delete("drag-preview")
        if self.drag_preview is None:
            return
        try:
            _, width, _ = self.fabric()
        except ValueError:
            return
        ids = self.group_for(self.drag_preview.instance_no)
        current = next(pl for pl in self.workspace if pl.instance_no == self.drag_preview.instance_no)
        colors = self.workspace_colors()
        for preview in translate_copies([pl for pl in self.workspace if pl.instance_no in ids],
                                        self.drag_preview.x - current.x, self.drag_preview.y - current.y):
            points = [coord for point in preview.contour for coord in self.workspace_point(point, width)]
            canvas.create_polygon(points, fill=colors[str(preview.piece.size)], stipple="gray50",
                                  outline="#203447", dash=(4, 2), width=2, tags=("drag-preview",))

    def release_piece(self, event):
        if self.pointer is None:
            return
        original, _, _, dragged = self.pointer
        if dragged:
            self.drag_piece(event)
        self.pointer = None
        if dragged:
            candidate = self.drag_preview
            self.drag_preview = None
            try:
                ids = self.group_for(original.instance_no)
                if len(ids) > 1:
                    members = [pl for pl in self.workspace if pl.instance_no in ids]
                    others = [pl for pl in self.workspace if pl.instance_no not in ids]
                    targets = snap_group(members, others, candidate.x - original.x,
                                         candidate.y - original.y, *self.fabric())
                    if targets is not None:
                        by_id = {pl.instance_no: pl for pl in targets}
                        self.workspace = [by_id.get(pl.instance_no, pl) for pl in self.workspace]
                        self.draw_workspace()
                        return
                    target = None
                else:
                    target = snap_drop(candidate, self.workspace, *self.fabric())
            except ValueError:
                target = None
            if target is None or not self.apply_manual_move(target):
                self.draw_workspace()
                self.layout_stat_labels[0].config(text="Yakında uygun boş yer bulunamadı.")

    def rotate_piece(self, number):
        ids = self.group_for(number)
        if ids & self.locked:
            return
        members = [pl for pl in self.workspace if pl.instance_no in ids]
        if not members:
            return
        try:
            if len(members) == 1:
                if members[0].piece.rotation == "Yok":
                    raise ValueError("Bu kalıpta dönüş izni kapalı.")
                candidate = snap_drop(rotated_copy(members[0]), self.workspace, *self.fabric())
                targets = [candidate] if candidate else None
            else:
                rotated = rotated_group(members)
                others = [pl for pl in self.workspace if pl.instance_no not in ids]
                targets = snap_group(rotated, others, 0, 0, *self.fabric())
            if not targets:
                raise ValueError("Dönüş için yeterli boşluk yok.")
        except ValueError as exc:
            self.layout_stat_labels[0].config(text=str(exc))
            return
        by_id = {pl.instance_no: pl for pl in targets}
        self.workspace = [by_id.get(pl.instance_no, pl) for pl in self.workspace]
        self.draw_workspace()

    def remove_piece(self, event):
        number = self.hit_piece(event)
        self.pointer = None
        self.drag_preview = None
        if number is not None and not self.group_for(number) & self.locked:
            self.return_copies(self.group_for(number))
        return "break"

    def group_for(self, number):
        return next((group for group in self.links if number in group), frozenset({number}))

    def select_copy(self, event):
        self.pointer = None
        number = self.hit_piece(event)
        if number is not None:
            ids = self.group_for(number)
            if ids <= self.selected_copies:
                self.selected_copies.difference_update(ids)
            else:
                self.selected_copies.update(ids)
            self.draw_workspace()
        return "break"

    def open_workspace_menu(self, event):
        number = self.hit_piece(event)
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label="Grup kur", state="normal" if len(self.selected_copies) >= 2 else "disabled",
                         command=self.link_selected)
        ids = self.group_for(number)
        menu.add_command(label="Grubu kaldır", state="normal" if len(ids) > 1 else "disabled",
                         command=lambda: self.unlink(ids))
        if number is not None:
            menu.add_command(label="Döndür", state="disabled" if ids & self.locked else "normal",
                             command=lambda: self.rotate_piece(number))
            menu.add_command(label="Kilidi aç" if ids <= self.locked else "Kilitle",
                             command=lambda: self.toggle_lock(ids))
        menu.add_separator()
        menu.add_command(label="Hepsini geri gönder", command=lambda: self.return_copies(
            {pl.instance_no for pl in self.workspace}))
        menu.add_command(label="Ufak parçaları geri gönder", command=self.return_small)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def link_selected(self):
        selected = frozenset(self.selected_copies & {pl.instance_no for pl in self.workspace})
        if len(selected) < 2:
            return
        if any(group & selected for group in self.links):
            messagebox.showwarning("Grup kurulamadı", "Seçili kalıplardan biri zaten bir gruba bağlı. "
                                   "Yeniden bağlamak için önce o grubu kaldırın.")
            return
        members = [pl for pl in self.workspace if pl.instance_no in selected]
        for field in ("size_group", "part_group"):
            labels = {getattr(pl.piece, field) for pl in members if getattr(pl.piece, field)}
            if len(labels) > 1:
                messagebox.showwarning("Grup kurulamadı", "Kalıplar farklı tanımlı pastal gruplarına ait.")
                return
        self.links.append(selected)
        self.selected_copies.clear()
        self.draw_workspace()

    def unlink(self, ids):
        self.links = [group for group in self.links if group != ids]
        self.selected_copies.difference_update(ids)
        self.draw_workspace()

    def toggle_lock(self, ids):
        if ids <= self.locked:
            self.locked.difference_update(ids)
        else:
            self.locked.update(ids)
        self.draw_workspace()

    def return_copies(self, ids):
        for group in self.links:
            if group <= ids:
                self.returned_groups.append(tuple(pl for pl in self.workspace if pl.instance_no in group))
        self.links = [group for group in self.links if not group <= ids]
        self.workspace = [pl for pl in self.workspace if pl.instance_no not in ids]
        self.selected_copies.difference_update(ids)
        self.locked.difference_update(ids)
        self.pointer = None
        self.drag_preview = None
        self.draw_workspace()

    def return_small(self):
        ids = small_copy_ids(self.workspace)
        if ids is None:
            messagebox.showinfo("Ufak parçalar", "Alan karşılaştırması için önizlemede bir ön, arka, kol veya roba gerekli.")
            return
        for group in self.links:
            if not group <= ids:
                ids.difference_update(group)
        self.return_copies(ids)

    def restore_group(self, group):
        chosen = [self.pieces[row] for row in self.included_rows]
        chosen_by_key = {inventory_key(piece, kind): piece for piece in chosen for kind in PALETTE}
        requested = Counter(inventory_key(pl.piece, pl.kind) for pl in group)
        available = {inventory_key(piece, kind): amount for piece in chosen
                     for kind, amount in zip(PALETTE, piece.counts)}
        placed = Counter(inventory_key(pl.piece, pl.kind) for pl in self.workspace)
        if any(placed[key] + count > available.get(key, 0) for key, count in requested.items()):
            raise ValueError("Seçili kalıp adetleri bağlı grubu yerleştirmeye yetmiyor.")
        number = max((pl.instance_no for pl in self.workspace), default=0)
        restored = []
        for index, pl in enumerate(group, 1):
            piece = chosen_by_key[inventory_key(pl.piece, pl.kind)]
            if pl.angle % 360 not in {angle % 360 for angle in ROTATIONS[piece.rotation]}:
                raise ValueError("Bağlı grubun açısı güncel dönüş iznine uymuyor.")
            restored.append(replace(pl, instance_no=number + index, piece=piece))
        left, bottom, _, _ = copy_bounds(restored)
        target = snap_group(restored, self.workspace, -left, -bottom, *self.fabric())
        if target is None:
            raise ValueError("Bağlı grup için boş yer bulunamadı.")
        self.workspace.extend(target)
        self.links.append(frozenset(pl.instance_no for pl in target))
        self.returned_groups.remove(group)
        self.draw_workspace()

    def apply_manual_move(self, candidate):
        if candidate.instance_no in self.locked:
            return False
        try:
            legal = can_place(candidate, self.workspace, *self.fabric())
        except ValueError:
            return False
        if not legal:
            return False
        for index, current in enumerate(self.workspace):
            if current.instance_no == candidate.instance_no:
                self.workspace[index] = candidate
                self.draw_workspace()
                return True
        return False

    def zoom_workspace(self, event):
        if not event.delta or self.pointer is not None:
            return "break"
        try:
            self.fabric()
        except ValueError:
            return "break"
        zoom = min(3.0, max(0.25, self.zoom * 1.2 ** (event.delta / 120)))
        if zoom == self.zoom:
            return "break"
        canvas = self.canvases[0]
        scale = self.workspace_scale
        old_x, old_y = canvas.canvasx(event.x), canvas.canvasy(event.y)
        self.zoom = zoom
        self.draw_workspace()
        ratio = self.workspace_scale / scale
        scroll_width, scroll_height = self.workspace_scroll_size
        canvas.xview_moveto(max(0, 28 + (old_x - 28) * ratio - event.x) / scroll_width)
        canvas.yview_moveto(max(0, 44 + (old_y - 44) * ratio - event.y) / scroll_height)
        return "break"

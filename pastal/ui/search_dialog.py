from __future__ import annotations
from typing import Any

import logging
import math
from queue import Empty
from queue import SimpleQueue
from threading import Thread
import time
from collections import Counter
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox
from pastal.config import INDEPENDENT_COPY_LIMIT, PALETTE
from pastal.geometry.collisions import can_place
from pastal.placement.grouping import create_grouped_layout
from pastal.placement.search import SearchControl, layout_from_placements, search_independent
from pastal.placement.validation import duration_from_minutes
from pastal.workspace.groups import compound_search
from pastal.workspace.inventory import inventory_key, rebuild_inventory

UNEXPECTED_ERROR = ("Beklenmeyen bir hata oluştu ve işlem tamamlanamadı.\n\n"
                    "Ayrıntılar logs/pastal.log dosyasındadır.")


class SearchDialogMixin:
    def generate_layouts(self, *, draft: bool = False) -> None:
        if not self.pieces:
            messagebox.showwarning("Kaynak dosyası yok", "Önce DXF/RUL veya Assyst DPE açın.")
            return
        selected = [self.pieces[row] for row in sorted(self.included_rows)]
        if not any(any(piece.counts) for piece in selected):
            messagebox.showwarning("Kalıp seçilmedi", "Kalıp Seç penceresinden kalıp ve adetleri belirleyin.")
            return
        if self.locked:
            if draft:
                messagebox.showwarning("Kilitli Kalıplar", "Taslak yerleşimi kurmak için kalıpların kilidini açın.")
                return
            actual = Counter(inventory_key(pl.piece, pl.kind) for pl in self.workspace)
            expected = Counter({inventory_key(piece, kind): count for piece in selected
                                for kind, count in zip(PALETTE, piece.counts) if count})
            if actual != expected:
                messagebox.showwarning("Locked pieces", "Unlock pieces to build the whole marker automatically. "
                                       "Use Improve current marker to move only existing pieces.")
                return
            if any(pl.piece.part_group or pl.piece.size_group for pl in self.workspace):
                messagebox.showwarning("Locked group", "To rebuild the whole marker with size groups, "
                                       "unlock pieces in the preview.")
                return
            self.improve_workspace()
            return
        if self.workspace and not messagebox.askyesno(
            "Current preview layout",
            "Replace the current layout with an automatically generated marker?",
            parent=self.root,
        ):
            return
        try:
            length, width, gap = self.fabric()
            seconds = 0 if draft else self.search_seconds()
        except ValueError as exc:
            messagebox.showerror("Marker could not be generated", str(exc))
            return
        reference = None if draft else self.reference
        groups = [tuple(pl for pl in self.workspace if pl.instance_no in ids) for ids in self.links]
        groups.extend(self.returned_groups)
        if groups:
            def generate_linked(control: Any) -> Any:
                copies, links = rebuild_inventory(selected, groups)
                layout = compound_search(copies, links, length, width, gap, seconds,
                                         rebuild=True, control=control,
                                         on_best=lambda best: control.publish(best, links))
                return layout, False, links
            self.run_search(generate_linked, self.show_automatic_result, "Linked marker could not be generated", seconds)
            return
        self.run_search(lambda control: create_grouped_layout(selected, length, width, gap,
                                                             reference, seconds, control, control.publish),
                        self.show_automatic_result, "Marker could not be generated", seconds)

    def show_automatic_result(self, result: Any) -> None:
        layout, used_reference, *links = result
        self.clear_layouts()
        self.workspace = list(layout.placements)
        if links:
            self.links = links[0]
        self.canvases[0].xview_moveto(0)
        self.draw_workspace()
        if self.reference:
            if used_reference:
                original = [pl for pl, _ in self.reference[1]]
                original_length = max(pl.x + pl.shape.width for pl in original)
                self.reference_status.config(text=f"Reference {original_length:.2f} mm · Result {layout.used_length:.2f} mm")
            else:
                self.reference_status.config(text="The reference did not match current quantities, angles, fabric, or gap settings. Independent search was used.")

    def search_seconds(self) -> int:
        return duration_from_minutes(self.search_var.get())

    def improve_workspace(self) -> None:
        if not self.workspace:
            messagebox.showinfo("Marker is empty", "Add pieces to the preview or generate a marker automatically.")
            return
        if any(pl.piece.part_group or pl.piece.size_group for pl in self.workspace):
            messagebox.showinfo("Grouped marker", "Use Generate best marker to search again while preserving groups.")
            return
        if len(self.workspace) > INDEPENDENT_COPY_LIMIT:
            messagebox.showinfo("Piece limit", f"Improving the current marker supports at most {INDEPENDENT_COPY_LIMIT} copies.")
            return
        try:
            length, width, gap = self.fabric()
            if not all(can_place(pl, self.workspace, length, width, gap) for pl in self.workspace):
                raise ValueError("The current layout does not satisfy the fabric bounds or gap.")
            previous = layout_from_placements("Current", self.workspace, width)
            seconds = self.search_seconds()
        except ValueError as exc:
            messagebox.showerror("Marker could not be improved", str(exc))
            return
        placements = list(self.workspace)
        locked = frozenset(self.locked)
        keep_angles = self.keep_angles_var.get()
        links = tuple(self.links)

        def show_improvement(best: Any) -> None:
            self.workspace = list(best.placements)
            self.draw_workspace()
            self.reference_status.config(text=f"Previous {previous.used_length:.2f} mm · Result {best.used_length:.2f} mm")

        def improve(control: Any) -> Any:
            control.publish(previous, links)
            if links:
                return compound_search(placements, links, length, width, gap, seconds, locked, keep_angles,
                                       control=control, on_best=lambda best: control.publish(best, links))
            return search_independent(placements, length, width, gap, seconds, previous, locked,
                                      keep_angles, control, control.publish)

        self.run_search(improve, show_improvement, "Marker could not be improved", seconds)

    def run_search(self, work: Any, show_result: Any, error_title: str, seconds: float) -> None:
        if self.search_window is not None:
            return
        control = SearchControl(seconds)
        self.search_preview = None
        self.search_progress.set(0)
        self.footer_progress.configure(mode="determinate" if seconds else "indeterminate")
        self.footer_progress.pack(side="right", padx=6)
        if not seconds:
            self.footer_progress.start(70)
        progress = tk.Toplevel(self.root)
        self.search_window = progress
        progress.title("Yerleşim Araması" if seconds else "Taslak Yerleşim")
        progress.transient(self.root)
        progress.protocol("WM_DELETE_WINDOW", control.stop.set)
        metrics = ttk.Frame(progress, padding=(14, 11, 14, 0))
        metrics.pack(fill="x")
        labels = {}
        for row, (key, title, value) in enumerate((
            ("total", "Ayrılan süre", self.clock_text(seconds) if seconds else "—"),
            ("elapsed", "Geçen süre", "00:00"),
            ("remaining", "Kalan süre", self.clock_text(seconds) if seconds else "—"),
            ("length", "Pastal boyu", "—"),
            ("efficiency", "Verim", "—"),
        )):
            ttk.Label(metrics, text=title).grid(row=row, column=0, sticky="w", padx=(0, 18), pady=2)
            label = ttk.Label(metrics, text=value, width=14, anchor="e")
            label.grid(row=row, column=1, sticky="e", pady=2)
            labels[key] = label
        status = ttk.Label(progress, text="Yerleşim hesaplanıyor…", padding=(14, 6), width=42)
        status.pack()
        bar = ttk.Progressbar(progress, mode="determinate" if seconds else "indeterminate",
                              length=275, maximum=100, variable=self.search_progress)
        bar.pack(padx=14, pady=(0, 10))
        stop = ttk.Button(progress, text="Durdur ve En İyi Sonucu Göster", command=control.stop.set)
        if seconds:
            stop.pack(pady=(0, 12))
        else:
            progress.protocol("WM_DELETE_WINDOW", progress.bell)
        progress.update_idletasks()
        popup_x = self.root.winfo_rootx() + max(0, self.root.winfo_width() - progress.winfo_reqwidth() - 16)
        popup_y = self.root.winfo_rooty() + 30
        progress.geometry(f"{popup_x:+d}{popup_y:+d}")
        progress.grab_set()
        outcome = SimpleQueue()
        visible_metrics = None

        def compute() -> None:
            try:
                outcome.put((True, work(control)))
            except Exception as exc:
                logging.exception("Yerleşim hesabı başarısız")
                # The search reports expected failures, such as no valid layout, as ValueError.
                outcome.put((False, str(exc) if isinstance(exc, ValueError) else UNEXPECTED_ERROR))

        def update_progress() -> None:
            nonlocal visible_metrics
            remaining = math.ceil(control.remaining())
            elapsed = math.floor(time.monotonic() - control.started)
            if seconds:
                self.search_progress.set(min(100, (time.monotonic() - control.started) / seconds * 100))
            labels["elapsed"].config(text=self.clock_text(elapsed))
            if seconds:
                labels["remaining"].config(text=self.clock_text(remaining))
            candidate = control.best
            if candidate is not None:
                layout, _ = candidate
                metrics = f"{layout.used_length / 1000:.3f} m", f"{layout.utilization * 100:.2f}%"
                if metrics != visible_metrics:
                    visible_metrics = metrics
                    labels["length"].config(text=metrics[0])
                    labels["efficiency"].config(text=metrics[1])
                    self.search_preview = candidate
                    try:
                        self.draw_workspace()
                    except Exception:  # The preview is optional; keep the search running.
                        self.search_preview = None
                        logging.exception("Arama önizlemesi çizilemedi")
            if control.stop.is_set():
                stop.state(["disabled"])
                status.config(text="Arama durduruluyor…")
            elif seconds and not remaining:
                status.config(text="Son geçerli yerleşim kontrol ediliyor…")
            elif seconds:
                status.config(text=f"Deneme {control.attempts}")

        def finish() -> None:
            try:
                ok, value = outcome.get_nowait()
            except Empty:
                try:
                    update_progress()
                except Exception:
                    logging.exception("Arama penceresi güncellenemedi")
                    control.stop.set()
                    ok, value = False, UNEXPECTED_ERROR
                else:
                    self.root.after(200, finish)
                    return
            progress.destroy()
            self.footer_progress.stop()
            self.footer_progress.pack_forget()
            self.search_window = None
            self.search_preview = None
            if ok:
                show_result(value)
            else:
                self.draw_workspace()
                messagebox.showerror(error_title, value, parent=self.root)

        Thread(target=compute, daemon=True).start()
        self.root.after(60, finish)

    @staticmethod
    def clock_text(seconds: float) -> str:
        minutes, remainder = divmod(math.ceil(seconds), 60)
        return f"{minutes:02d}:{remainder:02d}"

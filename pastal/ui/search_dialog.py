from __future__ import annotations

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


class SearchDialogMixin:
    def generate_layouts(self):
        if not self.pieces:
            messagebox.showwarning("Dosyalar eksik", "Önce DXF/RUL veya Assyst DPE yükleyin.")
            return
        selected = [self.pieces[row] for row in sorted(self.included_rows)]
        if not any(any(piece.counts) for piece in selected):
            messagebox.showwarning("Kalıp seçilmedi", "Kalıpları seç… penceresinden kalıp ve adet belirleyin.")
            return
        if self.locked:
            actual = Counter(inventory_key(pl.piece, pl.kind) for pl in self.workspace)
            expected = Counter({inventory_key(piece, kind): count for piece in selected
                                for kind, count in zip(PALETTE, piece.counts) if count})
            if actual != expected:
                messagebox.showwarning("Kilitli parçalar", "Pastalın tamamını otomatik kurmak için kilitleri açın. "
                                       "Yalnız mevcut parçaları taşımak için Mevcut pastalı iyileştir seçeneğini kullanın.")
                return
            if any(pl.piece.part_group or pl.piece.size_group for pl in self.workspace):
                messagebox.showwarning("Kilitli grup", "Asorti gruplarıyla tüm pastalı yeniden kurmak için "
                                       "önizlemedeki kilitleri açın.")
                return
            self.improve_workspace()
            return
        if self.workspace and not messagebox.askyesno(
            "Önizlemedeki yerleşim",
            "Mevcut yerleşim otomatik pastalla değiştirilsin mi?",
            parent=self.root,
        ):
            return
        try:
            length, width, gap = self.fabric()
            seconds = self.search_seconds()
        except ValueError as exc:
            messagebox.showerror("Pastal oluşturulamadı", str(exc))
            return
        reference = self.reference
        groups = [tuple(pl for pl in self.workspace if pl.instance_no in ids) for ids in self.links]
        groups.extend(self.returned_groups)
        if groups:
            def generate_linked(control):
                copies, links = rebuild_inventory(selected, groups)
                layout = compound_search(copies, links, length, width, gap, seconds,
                                         rebuild=True, control=control,
                                         on_best=lambda best: control.publish(best, links))
                return layout, False, links
            self.run_search(generate_linked, self.show_automatic_result, "Bağlı pastal oluşturulamadı", seconds)
            return
        self.run_search(lambda control: create_grouped_layout(selected, length, width, gap,
                                                             reference, seconds, control, control.publish),
                        self.show_automatic_result, "Pastal oluşturulamadı", seconds)

    def show_automatic_result(self, result):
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
                self.reference_status.config(text=f"Örnek {original_length:.2f} mm · Sonuç {layout.used_length:.2f} mm")
            else:
                self.reference_status.config(text="Örnek mevcut adet, açı, kumaş veya boşluk ayarlarına uymadı. Bağımsız arama kullanıldı.")

    def search_seconds(self):
        return duration_from_minutes(self.search_var.get())

    def improve_workspace(self):
        if not self.workspace:
            messagebox.showinfo("Pastal boş", "Önizlemeye kalıp ekleyin veya otomatik pastal oluşturun.")
            return
        if any(pl.piece.part_group or pl.piece.size_group for pl in self.workspace):
            messagebox.showinfo("Gruplu pastal", "Grupları koruyarak yeniden aramak için En iyi pastalı oluştur seçeneğini kullanın.")
            return
        if len(self.workspace) > INDEPENDENT_COPY_LIMIT:
            messagebox.showinfo("Kalıp sınırı", f"Mevcut pastalı iyileştirme en çok {INDEPENDENT_COPY_LIMIT} kopyada çalışır.")
            return
        try:
            length, width, gap = self.fabric()
            if not all(can_place(pl, self.workspace, length, width, gap) for pl in self.workspace):
                raise ValueError("Mevcut yerleşim kumaş sınırları veya aralıkla uyumlu değil.")
            previous = layout_from_placements("Mevcut", self.workspace, width)
            seconds = self.search_seconds()
        except ValueError as exc:
            messagebox.showerror("Pastal iyileştirilemedi", str(exc))
            return
        placements = list(self.workspace)
        locked = frozenset(self.locked)
        keep_angles = self.keep_angles_var.get()
        links = tuple(self.links)

        def show_improvement(best):
            self.workspace = list(best.placements)
            self.draw_workspace()
            self.reference_status.config(text=f"Önceki {previous.used_length:.2f} mm · Sonuç {best.used_length:.2f} mm")

        def improve(control):
            control.publish(previous, links)
            if links:
                return compound_search(placements, links, length, width, gap, seconds, locked, keep_angles,
                                       control=control, on_best=lambda best: control.publish(best, links))
            return search_independent(placements, length, width, gap, seconds, previous, locked,
                                      keep_angles, control, control.publish)

        self.run_search(improve, show_improvement, "Pastal iyileştirilemedi", seconds)

    def run_search(self, work, show_result, error_title, seconds):
        control = SearchControl(seconds)
        self.search_preview = None
        progress = tk.Toplevel(self.root)
        self.search_window = progress
        progress.title("Pastal aranıyor")
        progress.transient(self.root)
        progress.protocol("WM_DELETE_WINDOW", control.stop.set)
        metrics = ttk.Frame(progress, padding=(14, 11, 14, 0))
        metrics.pack(fill="x")
        labels = {}
        for row, (key, title, value) in enumerate((
            ("total", "Ayarlanan süre", self.clock_text(seconds)),
            ("elapsed", "Geçen süre", "00:00"),
            ("remaining", "Kalan süre", self.clock_text(seconds)),
            ("length", "Pastal boyu", "—"),
            ("efficiency", "Pastal verimliliği", "—"),
        )):
            ttk.Label(metrics, text=title).grid(row=row, column=0, sticky="w", padx=(0, 18), pady=2)
            label = ttk.Label(metrics, text=value, width=14, anchor="e")
            label.grid(row=row, column=1, sticky="e", pady=2)
            labels[key] = label
        status = ttk.Label(progress, text="Uygun yerleşimler karşılaştırılıyor…", padding=(14, 6), width=42)
        status.pack()
        bar = ttk.Progressbar(progress, mode="determinate", length=275, maximum=seconds)
        bar.pack(padx=14, pady=(0, 10))
        stop = ttk.Button(progress, text="Durdur ve en iyi sonucu göster", command=control.stop.set)
        stop.pack(pady=(0, 12))
        progress.update_idletasks()
        popup_x = self.root.winfo_rootx() + max(0, self.root.winfo_width() - progress.winfo_reqwidth() - 16)
        popup_y = self.root.winfo_rooty() + 30
        progress.geometry(f"{popup_x:+d}{popup_y:+d}")
        progress.grab_set()
        outcome = SimpleQueue()
        visible_metrics = None

        def compute():
            try:
                outcome.put((True, work(control)))
            except Exception as exc:
                outcome.put((False, str(exc)))

        def finish():
            nonlocal visible_metrics
            try:
                ok, value = outcome.get_nowait()
            except Empty:
                remaining = math.ceil(control.remaining())
                elapsed = math.floor(time.monotonic() - control.started)
                bar.configure(value=min(seconds, elapsed))
                labels["elapsed"].config(text=self.clock_text(elapsed))
                labels["remaining"].config(text=self.clock_text(remaining))
                candidate = control.best
                if candidate is not None:
                    layout, _ = candidate
                    metrics = f"{layout.used_length / 1000:.3f} m", f"%{layout.utilization * 100:.2f}"
                    if metrics != visible_metrics:
                        visible_metrics = metrics
                        labels["length"].config(text=metrics[0])
                        labels["efficiency"].config(text=metrics[1])
                        self.search_preview = candidate
                        self.draw_workspace()
                if control.stop.is_set():
                    stop.state(["disabled"])
                    status.config(text="Arama durduruluyor…")
                elif not remaining:
                    status.config(text="Son geçerli yerleşim kontrol ediliyor…")
                else:
                    status.config(text=f"Deneme {control.attempts}")
                self.root.after(200, finish)
                return
            progress.destroy()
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
    def clock_text(seconds):
        minutes, remainder = divmod(math.ceil(seconds), 60)
        return f"{minutes:02d}:{remainder:02d}"

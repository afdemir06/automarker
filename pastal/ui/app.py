from __future__ import annotations

import math
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from tkinter import filedialog
from tkinter import messagebox
from pastal.config import APP_TITLE, CARD_HEADER, CARD_ROW
from pastal.geometry.collisions import can_place
from pastal.models import Layout, Piece, Placement, RulData
from pastal.placement.validation import fabric_length_mm
from pastal.svg.export import save_svg
from pastal.ui.source_dialogs import SourceDialogsMixin
from pastal.ui.piece_editor import PieceEditorMixin
from pastal.ui.workspace_canvas import WorkspaceCanvasMixin
from pastal.ui.rendering import RenderingMixin
from pastal.ui.search_dialog import SearchDialogMixin


class MarkerApp(SourceDialogsMixin, PieceEditorMixin, WorkspaceCanvasMixin, RenderingMixin, SearchDialogMixin):
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1380x900")
        self.root.minsize(1120, 720)
        self.base_dir = Path(__file__).resolve().parents[2]
        self.dxf_path = self.base_dir / "sample_data" / "DENEME.DXF"
        self.rul_path = self.base_dir / "sample_data" / "DENEME.RUL"
        self.plt_path = self.base_dir / "sample_data" / "WSTPRT_SS-E5B5_IMLT_147.plt"
        self.pieces: list[Piece] = []
        self.rul: RulData | None = None
        self.dxf_labels: set[int] = set()
        self.dxf_diagnostics: dict = {}
        self.included_rows: set[int] = set()
        self.reference = None
        self.dpe_jobs = {}
        self.dpe_recipe = None
        self.workspace: list[Placement] = []
        self.locked: set[int] = set()
        self.links: list[frozenset[int]] = []
        self.selected_copies: set[int] = set()
        self.returned_groups: list[tuple[Placement, ...]] = []
        self.card_columns = []
        self.card_items = []
        self.pointer = None
        self.search_preview = None
        self.workspace_scale = 1.0
        self.zoom = 1.0
        self.drag_preview = None
        self.finish_cell = None
        self.canvases: list[tk.Canvas] = []
        self.layout_stat_labels: list[ttk.Label] = []
        self._build_ui()
        self.load_sources(show_errors=True)

    def _build_ui(self):
        top = ttk.Frame(self.root, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, text="ASSYST PASTAL PROTOTİPİ", font=("Segoe UI", 16, "bold")).pack(side="left")
        ttk.Label(top, text="Varyant C · v0.16", foreground="#514aca").pack(side="left", padx=18)
        filebar = ttk.Frame(self.root, padding=(10, 0, 10, 8))
        filebar.pack(fill="x")
        ttk.Button(filebar, text="DXF ve RUL seç", command=self.choose_sources).pack(side="left")
        ttk.Button(filebar, text="Assyst DPE seç…", command=self.choose_dpe).pack(side="left", padx=5)
        ttk.Button(filebar, text="PLT dosyasını incele", command=self.inspect_plt).pack(side="left", padx=5)
        ttk.Button(filebar, text="Kalıpları seç…", command=self.open_piece_picker).pack(side="left", padx=5)
        ttk.Button(filebar, text="Örnek SVG seç…", command=self.choose_reference).pack(side="left", padx=5)
        self.file_status = ttk.Label(filebar, text="Dosyalar yükleniyor…", foreground="#555")
        self.file_status.pack(side="left", padx=12)

        warning = ttk.Label(
            self.root,
            text="ÖNEMLİ: Layer 1 yalnızca dış kontur ADAYIDIR; Assyst ekranında doğrulanmadı. DXF Quantity sadece kaynak bilgidir ve üretim adedine aktarılmaz. Adetler kalıp ve beden bazında pastal toplamıdır. Paket örneği beden 40; serileme kapalı.",
            wraplength=1320, justify="left", foreground="#8a3b00", padding=(10, 5)
        )
        warning.pack(fill="x")

        gallery = ttk.Frame(self.root, padding=(10, 4))
        gallery.pack(fill="x")
        self.gallery_title = ttk.Label(gallery, text="Kalıp seçilmedi. Başlamak için Kalıpları seç… düğmesini kullanın.")
        self.gallery_title.pack(anchor="w")
        self.card_panel = ttk.Frame(gallery)
        self.card_panel.columnconfigure(0, weight=1)
        self.card_header = tk.Canvas(self.card_panel, height=CARD_HEADER, highlightthickness=0, background="#e9edf2")
        self.card_canvas = tk.Canvas(self.card_panel, highlightthickness=0, background="#fff")
        self.card_header.grid(row=0, column=0, sticky="ew")
        self.card_canvas.grid(row=1, column=0, sticky="ew")
        card_scroll = ttk.Scrollbar(self.card_panel, orient="horizontal", command=self.card_canvas.xview)
        card_scroll.grid(row=2, column=0, sticky="ew")
        body_scroll = ttk.Scrollbar(self.card_panel, orient="vertical", command=self.card_canvas.yview)
        body_scroll.grid(row=1, column=1, sticky="ns")
        self.card_canvas.configure(xscrollcommand=lambda first, last: self.sync_card_header(card_scroll, first, last),
                                   yscrollcommand=body_scroll.set)
        self.card_header.bind("<Double-Button-1>", self.open_card_heading)
        self.card_canvas.bind("<Double-Button-1>", self.open_card_slot)
        self.card_canvas.bind("<MouseWheel>", lambda event: self.card_canvas.yview_scroll(
            -int(event.delta / 120), "units"))
        self.card_canvas.configure(yscrollincrement=CARD_ROW)

        main = ttk.Panedwindow(self.root, orient="horizontal")
        main.pack(fill="both", expand=True, padx=10, pady=8)
        center = ttk.Frame(main, padding=6)
        right = ttk.Frame(main, padding=6)
        main.add(center, weight=5)
        main.add(right, weight=2)

        ttk.Label(center, text="Pastal önizlemesi", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        viewport = ttk.Frame(center)
        viewport.pack(fill="both", expand=True)
        canvas = tk.Canvas(viewport, background="#f6f6f6", highlightthickness=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        viewport.rowconfigure(0, weight=1)
        viewport.columnconfigure(0, weight=1)
        hscroll = ttk.Scrollbar(viewport, orient="horizontal", command=canvas.xview)
        vscroll = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
        hscroll.grid(row=1, column=0, sticky="ew")
        vscroll.grid(row=0, column=1, sticky="ns")
        canvas.configure(xscrollcommand=hscroll.set, yscrollcommand=vscroll.set)
        canvas.bind("<ButtonPress-1>", self.press_piece)
        canvas.bind("<Control-ButtonPress-1>", self.select_copy)
        canvas.bind("<Control-Double-Button-1>", lambda _event: "break")
        canvas.bind("<B1-Motion>", self.drag_piece)
        canvas.bind("<ButtonRelease-1>", self.release_piece)
        canvas.bind("<Double-Button-1>", self.remove_piece)
        canvas.bind("<MouseWheel>", self.zoom_workspace)
        canvas.bind("<Button-3>", self.open_workspace_menu)
        stat = ttk.Label(center, text="Henüz pastal üretilmedi.", padding=6)
        stat.pack(fill="x")
        self.canvases.append(canvas)
        self.layout_stat_labels.append(stat)
        canvas.bind("<Configure>", lambda _event: self.resize_canvas(0))

        ttk.Label(right, text="Üretim ve kumaş bilgileri", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Separator(right).pack(fill="x", pady=10)
        ttk.Label(right, text="Kumaş eni (mm)").pack(anchor="w")
        self.width_var = tk.StringVar(value="1500")
        ttk.Entry(right, textvariable=self.width_var, width=12).pack(anchor="w", pady=(2, 7))
        ttk.Label(right, text="Kumaş boyu (m)").pack(anchor="w")
        self.length_var = tk.StringVar(value="50")
        ttk.Spinbox(right, from_=1, to=100, increment=1, textvariable=self.length_var,
                    width=10).pack(anchor="w", pady=(2, 7))
        ttk.Label(right, text="Parçalar arası boşluk (mm)").pack(anchor="w")
        self.gap_var = tk.StringVar(value="5")
        ttk.Entry(right, textvariable=self.gap_var, width=12).pack(anchor="w", pady=(2, 7))
        self.fabric_fields = self.length_var, self.width_var, self.gap_var
        self.accepted_fabric = tuple(field.get() for field in self.fabric_fields)
        for entry in right.winfo_children():
            if isinstance(entry, (ttk.Entry, ttk.Spinbox)):
                entry.bind("<Return>", self.refresh_fabric)
                entry.bind("<FocusOut>", self.refresh_fabric)
        ttk.Button(right, text="En iyi pastalı oluştur", command=self.generate_layouts).pack(fill="x", pady=(8, 4))
        ttk.Label(right, text="Yerleştirme süresi (dakika)").pack(anchor="w")
        self.search_var = tk.StringVar(value="1")
        ttk.Spinbox(right, from_=1, to=60, textvariable=self.search_var, width=8).pack(anchor="w")
        self.keep_angles_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(right, text="Mevcut açıları koru", variable=self.keep_angles_var).pack(anchor="w")
        ttk.Button(right, text="Mevcut pastalı iyileştir", command=self.improve_workspace).pack(fill="x", pady=4)
        ttk.Button(right, text="Pastalı SVG kaydet", command=self.export_svg).pack(fill="x", pady=4)
        self.reference_status = ttk.Label(right, text="", wraplength=245)
        self.reference_status.pack(anchor="w")
        ttk.Label(right, text="Ctrl+tık seçer · sağ tık grup ve geri gönderme menüsünü açar",
                  wraplength=240, justify="left").pack(anchor="w", pady=4)
        ttk.Separator(right).pack(fill="x", pady=10)
        ttk.Label(right, text="Kontrol durumu", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.validation_label = ttk.Label(right, text="Dosyalar bekleniyor.", wraplength=250, justify="left")
        self.validation_label.pack(fill="x", pady=5)
        ttk.Label(right, text="Not: SVG yalnızca görsel kontrol içindir; Assyst'e geri aktarım dosyası değildir.", wraplength=250, foreground="#8a3b00").pack(anchor="w", pady=8)

    def clear_layouts(self):
        self.workspace = []
        self.locked.clear()
        self.links.clear()
        self.selected_copies.clear()
        self.returned_groups.clear()
        self.pointer = None
        self.drag_preview = None
        self.search_preview = None
        for canvas, status in zip(self.canvases, self.layout_stat_labels):
            canvas.delete("all")
            status.config(text="Pastal oluşturmayı bekliyor.")

    def fabric(self):
        length = fabric_length_mm(self.length_var.get())
        width = float(self.width_var.get().replace(",", "."))
        gap = float(self.gap_var.get().replace(",", "."))
        if not math.isfinite(width) or width <= 0 or not math.isfinite(gap) or gap < 0:
            raise ValueError("Kumaş eni pozitif, aralık sıfır veya pozitif olmalı.")
        return length, width, gap

    def refresh_fabric(self, _event=None):
        edited = tuple(field.get() for field in self.fabric_fields)
        if edited == self.accepted_fabric:
            return
        try:
            bounds = self.fabric()
            if any(not can_place(pl, self.workspace, *bounds) for pl in self.workspace):
                raise ValueError("Yeni kumaş sınırı veya aralığı mevcut kalıplara uymuyor.")
        except ValueError as exc:
            for field, value in zip(self.fabric_fields, self.accepted_fabric):
                field.set(value)
            self.layout_stat_labels[0].config(text=str(exc))
            return
        self.accepted_fabric = edited
        self.draw_workspace()

    def update_validation(self):
        if not self.rul:
            return
        expected_ids = set(self.rul.rules)
        ids_ok = expected_ids == self.dxf_labels
        sample_index = self.rul.sizes.index(self.rul.sample_size)
        sample_zero = all(abs(v[2 * sample_index]) < 1e-8 and abs(v[2 * sample_index + 1]) < 1e-8 for v in self.rul.rules.values())
        closed = self.dxf_diagnostics["closed_layer1_contours"] == len(self.pieces)
        self.validation_label.config(
            text=(f"DXF blok/parça: {len(self.pieces)}/{self.dxf_diagnostics['block_count']}\n"
                  f"Layer 1 aday konturları kapalı: {'Evet' if closed else 'Hayır'} (kesim hattı teyitsiz)\n"
                  f"RUL kuralı: {len(self.rul.rules)}\n"
                  f"DXF-RUL etiket eşleşmesi: {str(len(expected_ids)) + '/' + str(len(expected_ids)) if ids_ok else 'Kontrol gerekli'}\n"
                  f"Dış kontur köşelerinde birebir etiket: {self.dxf_diagnostics['mapped_outer_vertices']}/{self.dxf_diagnostics['all_vertices']}\n"
                  f"Etiketsiz dış kontur köşesi: {self.dxf_diagnostics['unmapped_outer_vertices']}\n"
                  f"Numune beden: {self.rul.sample_size} • numune deltaları sıfır: {'Evet' if sample_zero else 'Hayır'}\n"
                  f"Bedenler: {self.rul.sizes[0]}–{self.rul.sizes[-1]}\n"
                  f"Birim: {self.rul.units}\n\n"
                  "Serileme uygulanmıyor; yalnızca numune beden geometrisi kullanılır.")
        )

    def export_svg(self):
        if not self.workspace:
            messagebox.showinfo("Pastal yok", "Önce kalıp ekleyin veya pastal oluşturun.")
            return
        try:
            length, width, gap = self.fabric()
            if any(not can_place(pl, self.workspace, length, width, gap) for pl in self.workspace):
                raise ValueError("Kalıplar kumaş sınırına veya aralık ayarına uymuyor.")
        except ValueError as exc:
            messagebox.showwarning("Pastal kaydedilemedi", str(exc))
            return
        extent = max(pl.x + pl.shape.width for pl in self.workspace)
        area = sum(pl.piece.area for pl in self.workspace)
        layout = Layout("Önizleme", self.workspace, width, extent, area, area / (extent * width), [])
        path = filedialog.asksaveasfilename(title="SVG pastal önizlemesini kaydet", defaultextension=".svg", filetypes=[("SVG", "*.svg")], initialfile="pastal.svg")
        if not path:
            return
        try:
            save_svg(layout, Path(path), gap=gap, colors=self.workspace_colors(), links=self.links)
        except OSError as exc:
            messagebox.showerror("SVG kaydedilemedi", str(exc))
            return
        messagebox.showinfo("SVG kaydedildi", "SVG görseli kaydedildi.")

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from functools import partial
from pathlib import Path
from types import TracebackType
import tkinter as tk
from tkinter import ttk
from tkinter import filedialog
from tkinter import messagebox
from pastal.config import APP_TITLE, CARD_HEADER, CARD_ROW
from pastal.geometry.collisions import can_place
from pastal.models import Layout, Piece, Placement, RulData
from pastal.placement.validation import duration_from_minutes, fabric_length_mm
from pastal.svg.export import save_svg
from pastal.ui.controls import BAR_COLOR, INK, PANEL_COLOR, TITLE_COLOR, toolbar_button
from pastal.ui.source_dialogs import SourceDialogsMixin
from pastal.ui.piece_editor import PieceEditorMixin
from pastal.ui.workspace_canvas import WorkspaceCanvasMixin
from pastal.ui.rendering import RenderingMixin
from pastal.ui.search_dialog import UNEXPECTED_ERROR, SearchDialogMixin


class MarkerApp(SourceDialogsMixin, PieceEditorMixin, WorkspaceCanvasMixin, RenderingMixin, SearchDialogMixin):
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.error_open = False
        self.root.report_callback_exception = self.report_unexpected_error
        self.root.title(APP_TITLE)
        self.root.geometry("1380x900")
        self.root.minsize(1120, 720)
        if self.root.tk.call("tk", "windowingsystem") == "win32":
            self.root.state("zoomed")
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

    def report_unexpected_error(self, kind: type[BaseException], error: BaseException,
                                trace: TracebackType | None) -> None:
        """Receive every exception that escapes a Tkinter callback."""
        logging.error("Arayüzde beklenmeyen hata", exc_info=(kind, error, trace))
        if self.error_open:
            return
        self.error_open = True
        try:
            messagebox.showerror("Beklenmeyen Hata", UNEXPECTED_ERROR, parent=self.root)
        finally:
            self.error_open = False

    def _build_ui(self) -> None:
        self.width_var = tk.StringVar(value="1500")
        self.length_var = tk.StringVar(value="50")
        self.gap_var = tk.StringVar(value="5")
        self.fabric_fields = self.length_var, self.width_var, self.gap_var
        self.search_var = tk.StringVar(value="1")
        self.keep_angles_var = tk.BooleanVar(value=True)
        self.size_filter: str | None = None
        self.active_card: tuple[int, str, int] | None = None
        self.search_window: tk.Toplevel | None = None
        self.search_progress = tk.DoubleVar(value=0)
        self.pointer_text = tk.StringVar(value="X —    Y — cm")
        self.validation_label = ttk.Label(self.root, text="Dosya bekleniyor.")
        self.reference_status = ttk.Label(self.root)

        title = tk.Frame(self.root, background=TITLE_COLOR)
        title.pack(fill="x")
        tk.Label(title, text="AUTO MARKER", background=TITLE_COLOR, foreground=INK,
                 font=("Segoe UI", 10, "bold"), padx=10, pady=5).pack(side="left")
        self.file_status = tk.Label(title, text="Kaynak yükleniyor…", background=TITLE_COLOR,
                                    foreground=INK, padx=8)
        self.file_status.pack(side="left")
        self._build_menus()
        self._build_card_tray()

        main = tk.Frame(self.root, background=BAR_COLOR)
        main.pack(fill="both", expand=True)
        tools = tk.Frame(main, background=BAR_COLOR, padx=4, pady=8)
        tools.pack(side="left", fill="y")
        for icon, label, command in (
            ("\ue762", "Seç ve Taşı", self.focus_workspace),
            ("\ue7ad", "90° Döndür", lambda: self.rotate_selection(90)),
            ("\ue72e", "Kilitle / Kilidi Aç", self.lock_selection),
            ("\ue8a3", "Yakınlaştır", lambda: self.zoom_from_toolbar(120)),
            ("\ue71f", "Uzaklaştır", lambda: self.zoom_from_toolbar(-120)),
            ("\ue9a6", "Görünümü %100 Yap", lambda: self.fit_workspace(reset=True)),
        ):
            toolbar_button(tools, icon, label, command, accent=label == "Seç ve Taşı").pack(pady=3)

        viewport = tk.Frame(main, background=BAR_COLOR)
        viewport.pack(side="left", fill="both", expand=True)
        viewport.rowconfigure(1, weight=1)
        viewport.columnconfigure(1, weight=1)
        tk.Label(viewport, text="cm", background="#d8dadc", foreground=INK,
                 font=("Consolas", 9)).grid(row=0, column=0, sticky="nsew")
        self.top_ruler = tk.Canvas(viewport, height=24, background="#e2e4e7", highlightthickness=0)
        self.left_ruler = tk.Canvas(viewport, width=40, background="#e2e4e7", highlightthickness=0)
        self.top_ruler.grid(row=0, column=1, sticky="ew")
        self.left_ruler.grid(row=1, column=0, sticky="ns")
        canvas = tk.Canvas(viewport, background="#dcdedf", highlightthickness=0,
                           cursor="crosshair", takefocus=True)
        canvas.grid(row=1, column=1, sticky="nsew")
        hscroll = ttk.Scrollbar(viewport, orient="horizontal", command=canvas.xview)
        vscroll = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
        hscroll.grid(row=2, column=1, sticky="ew")
        vscroll.grid(row=1, column=2, sticky="ns")
        canvas.configure(xscrollcommand=lambda first, last: self.sync_workspace_scroll(hscroll, first, last),
                         yscrollcommand=lambda first, last: self.sync_workspace_scroll(vscroll, first, last))
        for sequence, handler in (
            ("<ButtonPress-1>", self.press_piece),
            ("<Control-ButtonPress-1>", self.select_copy),
            ("<Control-Double-Button-1>", lambda _event: "break"),
            ("<B1-Motion>", self.drag_piece),
            ("<ButtonRelease-1>", self.release_piece),
            ("<Double-Button-1>", self.remove_piece),
            ("<MouseWheel>", self.zoom_workspace),
            ("<Button-3>", self.open_workspace_menu),
            ("<Motion>", self.update_pointer_coordinates),
            ("<Leave>", lambda _event: self.pointer_text.set("X —    Y — cm")),
            ("<Configure>", lambda _event: self.resize_canvas(0)),
        ):
            canvas.bind(sequence, handler)
        canvas.bind("<B1-Motion>", self.update_pointer_coordinates, add="+")
        canvas.bind("<Control-a>", lambda _event: self.select_all_placed() or "break")
        self.canvases.append(canvas)
        self._build_status_bar()

    def _build_menus(self) -> None:
        menu_bar = tk.Frame(self.root, background=PANEL_COLOR, padx=7, pady=2)
        menu_bar.pack(fill="x")
        menus = {}
        for title in ("Dosya", "Kalıp", "Düzenle", "Pastal", "Ayarlar", "Yardım"):
            button = tk.Menubutton(menu_bar, text=title, background=PANEL_COLOR,
                                   foreground=INK, activebackground="#d6e9fa", padx=8, pady=3,
                                   takefocus=True)
            menus[title] = tk.Menu(button, tearoff=False)
            button.configure(menu=menus[title])
            button.pack(side="left")

        def entries(menu: tk.Menu, *items: tuple[str, Callable[[], None] | None]) -> None:
            for label, command in items:
                menu.add_command(label=label, command=command,
                                 state="normal" if command is not None else "disabled")

        sources = (
            ("Assyst DXF + RUL…", self.choose_sources), ("Assyst DPE…", self.choose_dpe),
            ("ASTM", None), ("Gerber Arşiv", None), ("Lectra MDL", None),
            ("Gemini GEMX", None), ("Gemini GEM", None),
        )
        dosya = menus["Dosya"]
        imports = tk.Menu(dosya, tearoff=False)
        exports = tk.Menu(dosya, tearoff=False)
        entries(imports, *sources)
        entries(exports, ("DXF Gönder", None), ("HPGL / PLT Gönder", None), ("ISO / CUT Gönder", None))
        entries(dosya, ("Pastal Aç (.pt)", None), ("Kaydet (.pt)", None), ("Farklı Kaydet (.pt)", None))
        dosya.add_cascade(label="Çağır", menu=imports)
        dosya.add_cascade(label="Gönder", menu=exports)
        entries(dosya, ("SVG Önizleme Kaydet…", self.export_svg), ("PLT İncele…", self.inspect_plt),
                ("Referans SVG Seç…", self.choose_reference), ("Kaynak ve Doğrulama", self.show_source_details),
                ("Pastal Özeti", self.show_marker_summary), ("Mini Pastal Yazdır", None), ("PDF Oluştur", None))
        dosya.add_separator()
        entries(dosya, ("Çıkış", self.root.destroy))

        selections = (("Tüm Kalıpları Seç", self.select_all_placed),
                      ("Benzer Kalıpları Seç", self.select_similar_placed),
                      ("Yerleşmiş Kalıpları Seç", self.select_all_placed),
                      ("Tüm Bedenleri Göster", lambda: self.set_size_filter(None)))
        angles = [(f"{angle}° Döndür", partial(self.rotate_selection, angle)) for angle in (180, 90, 45)]
        kalip = menus["Kalıp"]
        turns = tk.Menu(kalip, tearoff=False)
        entries(kalip, ("Kalıp Tercihleri…", self.open_piece_picker), *selections)
        entries(turns, *angles)
        kalip.add_cascade(label="Döndür", menu=turns)
        entries(kalip, ("Grup Kur", self.link_selected), ("Grup Çöz", self.unlink_selected),
                ("Hizala", None), ("Kilitle / Kilidi Aç", self.lock_selection))

        entries(menus["Düzenle"], ("Geri Adım", None), ("İleri Adım", None),
                ("Pastal Eni…", self.open_fabric_settings), ("Örtüşme Kontrolü", self.check_workspace),
                ("Yakınlaştır +", lambda: self.zoom_from_toolbar(120)),
                ("Uzaklaştır −", lambda: self.zoom_from_toolbar(-120)),
                ("1:1 (%100)", lambda: self.fit_workspace(reset=True)),
                ("Hepsini Göster", self.fit_workspace),
                ("Seçili Alanı Yaklaştır", lambda: self.fit_workspace(selected=True)))
        entries(menus["Pastal"], ("Pastal Ayarları…", self.open_fabric_settings),
                ("Taslak Yerleşim", lambda: self.generate_layouts(draft=True)),
                ("Tam Yerleşim (Otomatik)", self.generate_layouts),
                ("Mevcut Yerleşimi İyileştir", self.improve_workspace),
                ("Seçili Kalıbı Yerleştir", self.add_active_card),
                ("Büyük Kalıpları Yerleştir", None), ("Küçük Kalıpları Yerleştir", None),
                ("Kilitli Olmayanları Kaldır", self.return_unlocked),
                ("Seçili Kalıpları Kaldır", self.return_selected),
                ("Büyük Kalıpları Kaldır", None), ("Küçük Kalıpları Kaldır", self.return_small))
        entries(menus["Ayarlar"], ("Ölçü Birimleri", self.show_units),
                ("Kalıp Arası Boşluk…", lambda: self.open_fabric_settings("gap")),
                ("Plotter ve Kesim Ayarları", None), ("Beden Renk Ayarları", None),
                ("Genel Tercihler…", self.open_fabric_settings))
        entries(menus["Yardım"], ("Kullanım Kılavuzu", self.show_shortcuts),
                ("Klavye Kısayolları", self.show_shortcuts), ("Lisans Bilgisi", None),
                ("AUTO MARKER Hakkında", lambda: messagebox.showinfo(
                    "AUTO MARKER Hakkında", f"{APP_TITLE}\nYerel pastal yerleştirme prototipi.", parent=self.root)))

        toolbar = tk.Frame(self.root, background=BAR_COLOR, padx=6, pady=3)
        toolbar.pack(fill="x")
        toolbar_imports = tk.Menu(toolbar, tearoff=False)
        toolbar_selections = tk.Menu(toolbar, tearoff=False)
        toolbar_turns = tk.Menu(toolbar, tearoff=False)
        entries(toolbar_imports, *sources)
        entries(toolbar_selections, *selections)
        entries(toolbar_turns, *angles)

        def popup_tool(menu: tk.Menu, label: str, icon: str = "\ue70d") -> None:
            def show_menu() -> None:
                try:
                    menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
                finally:
                    menu.grab_release()

            button = toolbar_button(toolbar, icon, label, show_menu)
            if icon == "\ue70d":
                button.configure(width=1, padx=3)
            button.pack(side="left", padx=1)

        def tool(icon: str, label: str, command: Callable[[], None] | None, *, accent: bool = False) -> None:
            toolbar_button(toolbar, icon, label, command, accent=accent).pack(side="left", padx=1)

        def divider() -> None:
            ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=5, pady=2)

        popup_tool(toolbar_imports, "Kaynak Aç", "\ue8e5")
        popup_tool(toolbar_imports, "Çağır", "\ue8b5")
        popup_tool(toolbar_imports, "Çağırma Seçenekleri")
        tool("\ue74e", "SVG Önizleme Kaydet", self.export_svg)
        tool("\ue792", "Farklı Kaydet (.pt)", None)
        divider()
        tool("\ue7a7", "Geri Al", None)
        tool("\ue7a6", "İleri Al", None)
        divider()
        tool("\ue762", "Seç", self.focus_workspace)
        popup_tool(toolbar_selections, "Seçim Seçenekleri")
        divider()
        tool("\ue749", "HPGL / PLT Gönder", None)
        tool("\ue8c6", "ISO / CUT Gönder", None)
        tool("\ue72d", "DXF Gönder", None)
        tool("\ue74b", "Seçili Kalıbı Masaya İndir", self.add_active_card)
        tool("\ue74a", "Seçili Kalıpları Masadan Kaldır", self.return_selected)
        divider()
        tool("\ue945", "Taslak Yerleşim", lambda: self.generate_layouts(draft=True))
        tool("\ue768", "Otomatik Yerleşim", self.generate_layouts, accent=True)
        divider()
        tool("\uea69", "Seçili Alanı Yaklaştır", lambda: self.fit_workspace(selected=True))
        tool("\ue8a3", "Yakınlaştır", lambda: self.zoom_from_toolbar(120))
        tool("\ue71f", "Uzaklaştır", lambda: self.zoom_from_toolbar(-120))
        tool("\ue9a6", "Hepsini Göster", self.fit_workspace)
        divider()
        tool("\ue7ad", "180° Döndür", lambda: self.rotate_selection(180))
        popup_tool(toolbar_turns, "Döndürme Seçenekleri")
        tool("\ue8ab", "Aynala", None)
        tool("\ue74d", "Kilitsiz Kalıpları Kaldır", self.return_unlocked)

    def _build_card_tray(self) -> None:
        tray = tk.Frame(self.root, background=PANEL_COLOR, padx=8, pady=7)
        tray.pack(fill="x")
        filters = tk.Frame(tray, background="white", padx=6, pady=5,
                           highlightthickness=1, highlightbackground="#cbd5e1")
        filters.pack(side="left", fill="y", padx=(0, 9))
        tk.Label(filters, text="BEDEN FİLTRESİ", background="white", foreground=INK,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.filter_buttons = tk.Frame(filters, background="white")
        self.filter_buttons.pack(fill="x", pady=3)
        ttk.Button(filters, text="Kalıp Seç…", command=self.open_piece_picker).pack(fill="x")
        gallery = tk.Frame(tray, background=PANEL_COLOR)
        gallery.pack(side="left", fill="both", expand=True)
        self.gallery_title = tk.Label(gallery, background=PANEL_COLOR, foreground="#475569",
                                      text="Kalıp Seç ile başlayın.")
        self.gallery_title.pack(anchor="w")
        self.card_panel = ttk.Frame(gallery)
        self.card_panel.columnconfigure(0, weight=1)
        self.card_header = tk.Canvas(self.card_panel, height=CARD_HEADER, highlightthickness=0, background=PANEL_COLOR)
        self.card_canvas = tk.Canvas(self.card_panel, highlightthickness=0, background="white")
        self.card_header.grid(row=0, column=0, sticky="ew")
        self.card_canvas.grid(row=1, column=0, sticky="ew")
        card_scroll = ttk.Scrollbar(self.card_panel, orient="horizontal", command=self.card_canvas.xview)
        card_scroll.grid(row=2, column=0, sticky="ew")
        body_scroll = ttk.Scrollbar(self.card_panel, orient="vertical", command=self.card_canvas.yview)
        body_scroll.grid(row=1, column=1, sticky="ns")
        self.card_canvas.configure(xscrollcommand=lambda first, last: self.sync_card_header(card_scroll, first, last),
                                   yscrollcommand=body_scroll.set, yscrollincrement=CARD_ROW)
        for surface, activate in ((self.card_header, self.open_card_heading), (self.card_canvas, self.open_card_slot)):
            surface.bind("<Button-1>", activate)
            surface.bind("<Double-Button-1>", lambda _event: "break")
            surface.bind("<Button-3>", lambda event, action=activate: action(event, place=False))
            surface.bind("<Shift-MouseWheel>", lambda event: self.card_canvas.xview_scroll(
                -int(event.delta / 120), "units"))
        self.card_canvas.bind("<MouseWheel>", lambda event: self.card_canvas.yview_scroll(
            -int(event.delta / 120), "units"))

    def _build_status_bar(self) -> None:
        footer = tk.Frame(self.root, background=BAR_COLOR, padx=6, pady=4)
        footer.pack(fill="x")
        self.marker_values: dict[str, tk.StringVar] = {}
        for key, value in (("Boy", "0,00 cm"), ("Vrm", "%0,00"), ("En", "150,00 cm"), ("Y/T", "0 / 0")):
            variable = tk.StringVar(value=f"{key}  {value}")
            self.marker_values[key] = variable
            tk.Label(footer, textvariable=variable, background="white", foreground=INK,
                     font=("Consolas", 10), padx=6, pady=2,
                     highlightthickness=1, highlightbackground="#cbd5e1").pack(side="left", padx=2)
        tk.Label(footer, textvariable=self.pointer_text, background="white", foreground=INK,
                 font=("Consolas", 10), padx=6, pady=2, width=24).pack(side="right")
        self.footer_progress = ttk.Progressbar(footer, length=100, maximum=100, variable=self.search_progress)
        stat = ttk.Label(footer, text="Kalıp Seç ile başlayın.", background=BAR_COLOR, padding=(6, 0))
        stat.pack(side="left", fill="x", expand=True)
        self.layout_stat_labels.append(stat)

    def open_fabric_settings(self, focus: str = "width") -> None:
        dialog = tk.Toplevel(self.root, background=PANEL_COLOR)
        dialog.title("Pastal Kurulumu")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        tk.Label(dialog, text="Pastal Kurulumu", background=TITLE_COLOR, foreground=INK,
                 font=("Segoe UI", 10, "bold"), anchor="w", padx=13, pady=8).pack(fill="x")
        form = ttk.Frame(dialog, padding=14)
        form.pack(fill="both", expand=True)
        fields: dict[str, tk.StringVar] = {
            "width": tk.StringVar(value=str(float(self.width_var.get().replace(",", ".")) / 10).replace(".", ",")),
            "length": tk.StringVar(value=self.length_var.get()),
            "gap": tk.StringVar(value=self.gap_var.get()),
            "time": tk.StringVar(value=self.search_var.get()),
        }
        keep_angles = tk.BooleanVar(value=self.keep_angles_var.get())
        inputs: dict[str, ttk.Entry] = {}
        for row, (key, label) in enumerate((("width", "Kumaş Eni (cm)"), ("length", "Kumaş Boyu (m)"),
                                            ("gap", "Kalıp Arası Boşluk (mm)"), ("time", "Arama Süresi (dk)"))):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=4)
            entry = ttk.Entry(form, textvariable=fields[key], width=14)
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            inputs[key] = entry
        ttk.Checkbutton(form, text="Mevcut açıları koru", variable=keep_angles).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(5, 8))

        def apply() -> None:
            try:
                try:
                    width = float(fields["width"].get().replace(",", ".")) * 10
                except ValueError as exc:
                    raise ValueError("Kumaş enini santimetre cinsinden girin.") from exc
                duration_from_minutes(fields["time"].get())
                self.apply_fabric_settings(fields["length"].get(), repr(width), fields["gap"].get())
            except ValueError as exc:
                messagebox.showwarning("Pastal ayarları uygulanamadı", str(exc), parent=dialog)
                return
            self.search_var.set(fields["time"].get())
            self.keep_angles_var.set(keep_angles.get())
            dialog.destroy()

        def edit_pieces() -> None:
            dialog.destroy()
            self.open_piece_picker()

        footer = ttk.Frame(form)
        footer.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(footer, text="Kalıp / Beden Adetleri…", command=edit_pieces).pack(side="left", padx=(0, 10))
        ttk.Button(footer, text="Uygula", command=apply).pack(side="right")
        ttk.Button(footer, text="İptal", command=dialog.destroy).pack(side="right", padx=5)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: apply())
        dialog.grab_set()
        inputs[focus].focus_set()
        inputs[focus].selection_range(0, "end")

    def show_source_details(self) -> None:
        reference = self.reference_status.cget("text")
        parts = [self.file_status.cget("text"), self.validation_label.cget("text"), reference,
                 "SVG çıktısı görsel kontrol içindir."]
        messagebox.showinfo("Kaynak ve Doğrulama", "\n\n".join(part for part in parts if part), parent=self.root)

    def show_marker_summary(self) -> None:
        values = "\n".join(value.get() for value in self.marker_values.values())
        messagebox.showinfo("Pastal Özeti", f"{self.file_status.cget('text')}\n\n{values}", parent=self.root)

    def show_units(self) -> None:
        messagebox.showinfo("Ölçü Birimleri", "Cetvel ve imleç cm, kumaş sınırı m, kalıp aralığı mm gösterilir.",
                            parent=self.root)

    def show_shortcuts(self) -> None:
        messagebox.showinfo("Kullanım ve Kısayollar",
                            "Kart tıklama: Masaya indir\nKart sağ tık: Aşağı ok için seç\n"
                            "Ctrl+tık: Masa seçimine ekle veya çıkar\nCtrl+A: Odak masadayken tümünü seç\n"
                            "Çift tık: Kalıbı masadan kaldır\nFare tekerleği: Yakınlaştır veya uzaklaştır\n"
                            "Sağ tık: Grup, döndürme, kilit ve iade komutları", parent=self.root)

    def clear_layouts(self) -> None:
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
            status.config(text="Waiting to generate a marker.")

    def fabric(self) -> tuple[float, float, float]:
        return self.fabric_from_values(self.length_var.get(), self.width_var.get(), self.gap_var.get())

    @staticmethod
    def fabric_from_values(length_text: str, width_text: str, gap_text: str) -> tuple[float, float, float]:
        length = fabric_length_mm(length_text)
        try:
            width = float(width_text.replace(",", "."))
            gap = float(gap_text.replace(",", "."))
        except ValueError as exc:
            raise ValueError("Kumaş eni ve kalıp aralığı sayısal olmalıdır.") from exc
        if not math.isfinite(width) or width <= 0 or not math.isfinite(gap) or gap < 0:
            raise ValueError("Fabric width must be positive, and gap must be nonnegative.")
        return length, width, gap

    def apply_fabric_settings(self, length: str, width: str, gap: str) -> None:
        edited = length, width, gap
        bounds = self.fabric_from_values(*edited)
        if bounds != self.fabric() and any(not can_place(pl, self.workspace, *bounds) for pl in self.workspace):
            raise ValueError("Yeni kumaş sınırları veya boşluk mevcut yerleşime uymuyor.")
        for field, value in zip(self.fabric_fields, edited):
            field.set(value)
        self.draw_workspace()

    def update_validation(self) -> None:
        if not self.rul:
            return
        expected_ids = set(self.rul.rules)
        ids_ok = expected_ids == self.dxf_labels
        sample_index = self.rul.sizes.index(self.rul.sample_size)
        sample_zero = all(abs(v[2 * sample_index]) < 1e-8 and abs(v[2 * sample_index + 1]) < 1e-8 for v in self.rul.rules.values())
        closed = self.dxf_diagnostics["closed_layer1_contours"] == len(self.pieces)
        self.validation_label.config(
            text=(f"DXF blocks/pieces: {len(self.pieces)}/{self.dxf_diagnostics['block_count']}\n"
                  f"Layer 1 candidate contours closed: {'Yes' if closed else 'No'} (cutting line unverified)\n"
                  f"RUL rules: {len(self.rul.rules)}\n"
                  f"DXF-RUL label match: {str(len(expected_ids)) + '/' + str(len(expected_ids)) if ids_ok else 'Review required'}\n"
                  f"Outer contour vertices with exact labels: {self.dxf_diagnostics['mapped_outer_vertices']}/{self.dxf_diagnostics['all_vertices']}\n"
                  f"Unlabeled outer contour vertices: {self.dxf_diagnostics['unmapped_outer_vertices']}\n"
                  f"Sample size: {self.rul.sample_size} • sample deltas zero: {'Yes' if sample_zero else 'No'}\n"
                  f"Sizes: {self.rul.sizes[0]}–{self.rul.sizes[-1]}\n"
                  f"Units: {self.rul.units}\n\n"
                  "Yalnız numune beden geometrisi kullanılır. DXF Quantity kaynak bilgisidir. "
                  "Yerleşim adetleri Kalıp Seç penceresinde belirlenir.")
        )

    def export_svg(self) -> None:
        if not self.workspace:
            messagebox.showinfo("No marker", "Add a piece or generate a marker first.")
            return
        try:
            length, width, gap = self.fabric()
            if any(not can_place(pl, self.workspace, length, width, gap) for pl in self.workspace):
                raise ValueError("Pieces do not fit the fabric bounds or gap setting.")
        except ValueError as exc:
            messagebox.showwarning("Marker could not be saved", str(exc))
            return
        extent = max(pl.x + pl.shape.width for pl in self.workspace)
        area = sum(pl.piece.area for pl in self.workspace)
        layout = Layout("Preview", self.workspace, width, extent, area, area / (extent * width), [])
        path = filedialog.asksaveasfilename(title="Save marker SVG preview", defaultextension=".svg", filetypes=[("SVG", "*.svg")], initialfile="pastal.svg")
        if not path:
            return
        try:
            save_svg(layout, Path(path), gap=gap, colors=self.workspace_colors(), links=self.links)
        except OSError as exc:
            messagebox.showerror("SVG could not be saved", str(exc))
            return
        messagebox.showinfo("SVG saved", "The SVG preview was saved.")

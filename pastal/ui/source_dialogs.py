from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from tkinter import messagebox
from pastal.models import ParseError
from pastal.sources.dpe import load_dpe_source
from pastal.sources.dxf_rul import load_dxf_rul
from pastal.sources.plt import parse_plt_summary
from pastal.workspace.inventory import restore_reference_selection, restore_source_selection
from pastal.svg.reference import example_settings, read_reference


class SourceDialogsMixin:
    def load_sources(self, show_errors=False, dxf_path=None, rul_path=None):
        dxf_path = self.dxf_path if dxf_path is None else dxf_path
        rul_path = self.rul_path if rul_path is None else rul_path
        try:
            loaded = load_dxf_rul(dxf_path, rul_path)
            pieces, selected = restore_source_selection(
                loaded.pieces, self.pieces, self.included_rows,
                dxf_path == getattr(self, "loaded_dxf_path", None))
        except Exception as exc:
            if not self.pieces:
                self.file_status.config(text="Dosya yükleme hatası")
            if show_errors:
                messagebox.showerror("Dosya okuma hatası", str(exc))
            return
        self.dxf_path, self.rul_path = dxf_path, rul_path
        self.loaded_dxf_path = dxf_path
        self.pieces, self.dxf_labels, self.dxf_diagnostics = pieces, loaded.labels, loaded.diagnostics
        self.included_rows = selected
        self.rul = loaded.rul
        self.dpe_jobs = {}
        self.dpe_recipe = None
        self.reference = None
        self.reference_status.config(text="")
        self.clear_layouts()
        self.draw_cards()
        self.update_validation()
        self.file_status.config(text=f"DXF: {dxf_path.name}  |  RUL: {rul_path.name}")

    def choose_sources(self):
        dxf = filedialog.askopenfilename(title="Assyst DXF dosyasını seç", filetypes=[("DXF", "*.dxf *.DXF")])
        if not dxf:
            return
        rul = filedialog.askopenfilename(title="Eşleşen RUL dosyasını seç", initialdir=str(Path(dxf).parent),
                                         filetypes=[("RUL", "*.rul *.RUL")])
        if not rul:
            return
        self.load_sources(show_errors=True, dxf_path=Path(dxf), rul_path=Path(rul))

    def choose_dpe(self):
        path = filedialog.askopenfilename(title="Assyst DPE arşivini seç",
                                          initialdir=str(self.base_dir / "sample_data"),
                                          filetypes=[("Assyst DPE", "*.dpe *.DPE")], parent=self.root)
        if not path:
            return
        source = Path(path)
        try:
            loaded = load_dpe_source(source)
        except (OSError, ParseError) as exc:
            messagebox.showerror("DPE okunamadı", str(exc), parent=self.root)
            return
        jobs, marker = loaded.jobs, loaded.marker
        self.clear_layouts()
        self.dpe_jobs = jobs
        self.dpe_recipe = None
        self.pieces = marker.pieces if marker else []
        self.rul = None
        self.loaded_dxf_path = None
        self.reference = None
        self.included_rows = set()
        if marker:
            self.width_var.set(f"{marker.width:g}")
        self.accepted_fabric = tuple(field.get() for field in self.fabric_fields)
        self.file_status.config(text=f"DPE: {source.name}")
        self.reference_status.config(text="")
        if jobs:
            description = f"{len(jobs)} Assyst stili doğrulandı.\nKalıpları seç… penceresinde stil ve asortiyi belirleyin."
        else:
            description = (f"Assyst layY · {len(marker.pieces)} kontur\n"
                           f"Kaynak en {marker.width:g} mm\n"
                           f"Kaynak boy {marker.length:.3f} mm · %{marker.efficiency:.3f}\n"
                           "Stil eşleştirmesi doğrulanamadı. Konturları tek tek seçebilirsiniz.")
        self.validation_label.config(text=description)
        self.draw_cards()
        self.draw_workspace()

    def inspect_plt(self):
        path = filedialog.askopenfilename(title="PLT çizici dosyasını seç", initialdir=str(self.plt_path.parent), filetypes=[("PLT", "*.plt *.PLT"), ("Tüm dosyalar", "*.*")])
        if not path:
            return
        try:
            info = parse_plt_summary(Path(path))
            cmds = ", ".join(f"{k}:{v}" for k, v in info["commands"].most_common())
            messagebox.showinfo(
                "PLT dosyası incelemesi",
                f"Dosya: {Path(path).name}\nBoyut: {info['bytes']:,} bayt\n"
                f"PU/PD koordinat çifti: {info['points']:,}\nKoordinat sınırları: {info['extent']}\n"
                f"Komutlar: {cmds}\n\nPLT çizici komut çıktısıdır; bu prototipte kalıp geometrisinin ana kaynağı olarak kullanılmaz."
            )
        except Exception as exc:
            messagebox.showerror("PLT okunamadı", str(exc))

    def choose_reference(self):
        from xml.etree.ElementTree import ParseError as SvgError

        path = filedialog.askopenfilename(title="Örnek pastal SVG dosyasını seç",
                                          initialdir=str(self.base_dir / "sample_data"),
                                          filetypes=[("SVG", "*.svg")], parent=self.root)
        if not path:
            return
        try:
            reference = read_reference(Path(path), self.pieces)
            width, rows = reference
            settings = example_settings(rows)
        except (OSError, ValueError, SvgError) as exc:
            messagebox.showerror("Örnek SVG okunamadı", str(exc), parent=self.root)
            return
        needs_cards = not self.included_rows
        self.pieces, self.included_rows = restore_reference_selection(
            self.pieces, self.included_rows, settings)
        self.reference = reference
        if needs_cards:
            self.draw_cards()
        self.reference_status.config(text=f"Örnek: {Path(path).name} · {len(rows)} kalıp · {width:g} mm en")

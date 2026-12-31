from __future__ import annotations

import logging
from pathlib import Path
from tkinter import filedialog
from tkinter import messagebox
from pastal.models import ParseError
from pastal.sources.dpe import load_dpe_source
from pastal.sources.dxf_rul import load_dxf_rul
from pastal.sources.plt import parse_plt_summary
from pastal.ui.search_dialog import UNEXPECTED_ERROR
from pastal.workspace.inventory import restore_reference_selection, restore_source_selection
from pastal.svg.reference import example_settings, read_reference


class SourceDialogsMixin:
    def load_sources(self, show_errors: bool=False, dxf_path: Path | None=None,
                     rul_path: Path | None=None) -> None:
        dxf_path = self.dxf_path if dxf_path is None else dxf_path
        rul_path = self.rul_path if rul_path is None else rul_path
        try:
            loaded = load_dxf_rul(dxf_path, rul_path)
            pieces, selected = restore_source_selection(
                loaded.pieces, self.pieces, self.included_rows,
                dxf_path == getattr(self, "loaded_dxf_path", None))
        except Exception as exc:  # Also runs at startup, outside Tkinter's callback error handler.
            message = str(exc)
            if not isinstance(exc, ParseError):
                logging.exception("DXF/RUL yüklenemedi")
                message = UNEXPECTED_ERROR
            if not self.pieces:
                self.file_status.config(text="File loading error")
            if show_errors:
                messagebox.showerror("File reading error", message)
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
        self.draw_workspace()
        self.update_validation()
        self.file_status.config(text=f"DXF: {dxf_path.name}  |  RUL: {rul_path.name}")

    def choose_sources(self) -> None:
        dxf = filedialog.askopenfilename(title="Select Assyst DXF file", filetypes=[("DXF", "*.dxf *.DXF")])
        if not dxf:
            return
        rul = filedialog.askopenfilename(title="Select matching RUL file", initialdir=str(Path(dxf).parent),
                                         filetypes=[("RUL", "*.rul *.RUL")])
        if not rul:
            return
        self.load_sources(show_errors=True, dxf_path=Path(dxf), rul_path=Path(rul))

    def choose_dpe(self) -> None:
        path = filedialog.askopenfilename(title="Select Assyst DPE archive",
                                          initialdir=str(self.base_dir / "sample_data"),
                                          filetypes=[("Assyst DPE", "*.dpe *.DPE")], parent=self.root)
        if not path:
            return
        source = Path(path)
        try:
            loaded = load_dpe_source(source)
        except (OSError, ParseError) as exc:
            messagebox.showerror("DPE could not be read", str(exc), parent=self.root)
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
        self.file_status.config(text=f"DPE: {source.name}")
        self.reference_status.config(text="")
        if jobs:
            description = f"{len(jobs)} Assyst styles verified.\nChoose a style and size ratio in Select pieces…"
        else:
            description = (f"Assyst layY · {len(marker.pieces)} contours\n"
                           f"Source width {marker.width:g} mm\n"
                           f"Source length {marker.length:.3f} mm · {marker.efficiency:.3f}%\n"
                           "Style matching could not be verified. You can select contours individually.")
        self.validation_label.config(text=description)
        self.draw_cards()
        self.draw_workspace()
        if not jobs:
            messagebox.showwarning(
                "DPE stil bilgisi kullanılamadı",
                "DPE dosyasındaki stil bilgileri kullanılamadı; yalnız önizleme konturları yüklendi.\n\n"
                "Gerçek parça adları ve parça adetleri yok, beden grubu girilemez. "
                "Adetleri Kalıp Seç penceresinde kendiniz kontrol edip girin.",
                parent=self.root)

    def inspect_plt(self) -> None:
        path = filedialog.askopenfilename(title="Select PLT plotter file", initialdir=str(self.plt_path.parent), filetypes=[("PLT", "*.plt *.PLT"), ("All files", "*.*")])
        if not path:
            return
        try:
            info = parse_plt_summary(Path(path))
            cmds = ", ".join(f"{k}:{v}" for k, v in info["commands"].most_common())
            messagebox.showinfo(
                "PLT file inspection",
                f"File: {Path(path).name}\nSize: {info['bytes']:,} bytes\n"
                f"PU/PD coordinate pairs: {info['points']:,}\nCoordinate bounds: {info['extent']}\n"
                f"Commands: {cmds}\n\nPLT is plotter command output; this prototype does not use it as the primary source of piece geometry."
            )
        except OSError as exc:
            messagebox.showerror("PLT could not be read", str(exc))

    def choose_reference(self) -> None:
        from xml.etree.ElementTree import ParseError as SvgError

        path = filedialog.askopenfilename(title="Select reference marker SVG",
                                          initialdir=str(self.base_dir / "sample_data"),
                                          filetypes=[("SVG", "*.svg")], parent=self.root)
        if not path:
            return
        try:
            reference = read_reference(Path(path), self.pieces)
            width, rows = reference
            settings = example_settings(rows)
        except (OSError, ValueError, SvgError) as exc:
            messagebox.showerror("Reference SVG could not be read", str(exc), parent=self.root)
            return
        needs_cards = not self.included_rows
        self.pieces, self.included_rows = restore_reference_selection(
            self.pieces, self.included_rows, settings)
        self.reference = reference
        if needs_cards:
            self.draw_cards()
        self.reference_status.config(text=f"Reference: {Path(path).name} · {len(rows)} pieces · {width:g} mm wide")

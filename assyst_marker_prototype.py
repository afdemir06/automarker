#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Assyst marker prototype v0.16 - DXF/RUL and Assyst DPE marker preview.

This is an experimental engineering prototype, not a production marker system.
It intentionally uses only the Python standard library so it can run on Windows
without third-party packages (Tkinter must be included in the Python install).
"""
from __future__ import annotations

import math
import colorsys
from queue import Empty, SimpleQueue
import random
import re
from threading import Event, Thread
import time
import sys
import traceback
from collections import Counter
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_TITLE = "Pastal · Varyant C v0.16"
CARD_WIDTH, CARD_HEADER, CARD_ROW = 124, 88, 18
SAMPLE_SIZE_ONLY_NOTE = (
    "RUL dosyası okundu; ancak kural numaralarının tüm kontur köşelerine güvenilir "
    "eşleştirilmesi henüz doğrulanmadı. Bu sürüm yalnızca DXF içindeki numune bedeni "
    "geometrisini yerleştirir."
)


@dataclass
class Piece:
    block_name: str
    name: str
    size: int | str
    dxf_quantity: int
    vertices: list[tuple[float, float]]  # duplicate closing vertex removed
    layer: str
    polyline_flags: int
    label_ids: set[int]
    normal: int = 1
    mirror_x: int = 0
    mirror_y: int = 0
    rotation: str = "Yok"
    grainline: tuple | None = None
    guides: tuple = ()
    inner_paths: tuple = ()
    drill_points: tuple = ()
    markings: tuple = ()
    source_classes: tuple[str, ...] = ()
    part_group: str = ""
    size_group: str = ""

    @cached_property
    def bbox(self) -> tuple[float, float, float, float]:
        xs = [p[0] for p in self.vertices]
        ys = [p[1] for p in self.vertices]
        return min(xs), min(ys), max(xs), max(ys)

    @property
    def width(self) -> float:
        x0, _, x1, _ = self.bbox
        return x1 - x0

    @property
    def height(self) -> float:
        _, y0, _, y1 = self.bbox
        return y1 - y0

    @property
    def area(self) -> float:
        return polygon_area(self.vertices)

    @property
    def counts(self):
        return self.normal, self.mirror_x, self.mirror_y


@dataclass
class RulData:
    version: str
    units: str
    sample_size: int
    sizes: list[int]
    rules: dict[int, list[float]]


ROTATIONS = {
    "Yok": (0,),
    "180": (0, 180),
    "90": (0, 90, -90, 180),
    "45": (0, 45, -45, 90, -90, 135, -135, 180),
}
INDEPENDENT_COPY_LIMIT = 2000
EDITABLE_FIELDS = {"S": "normal", "X": "mirror_x", "Y": "mirror_y", "Dönüş adımı": "rotation"}


@dataclass(frozen=True)
class RotatedContour:
    piece: Piece
    angle: int

    @cached_property
    def matrix(self):
        radians = math.radians(self.angle)
        cosine, sine = math.cos(radians), math.sin(radians)
        if self.angle % 90 == 0:
            cosine, sine = round(cosine), round(sine)
        return cosine, sine

    @cached_property
    def pivot(self):
        if self.piece.grainline is None:
            return 0.0, 0.0
        return tuple((a + b) / 2 for a, b in zip(*self.piece.grainline))

    def rotate(self, point):
        x, y = (value - axis for value, axis in zip(point, self.pivot))
        cosine, sine = self.matrix
        return cosine * x - sine * y, sine * x + cosine * y

    @cached_property
    def bbox(self):
        x, y = zip(*(self.rotate(point) for point in self.piece.vertices))
        return min(x), min(y), max(x), max(y)

    @cached_property
    def width(self):
        return self.bbox[2] - self.bbox[0]

    @cached_property
    def height(self):
        return self.bbox[3] - self.bbox[1]


@dataclass
class Placement:
    piece: Piece
    instance_no: int
    x: float
    y: float
    kind: str
    angle: int = 0

    @cached_property
    def shape(self):
        return RotatedContour(self.piece, self.angle)

    def transform(self, point):
        min_x, min_y, max_x, max_y = self.shape.bbox
        px, py = self.shape.rotate(point)
        return (
            self.x + (max_x - px if self.kind == "X" else px - min_x),
            self.y + (max_y - py if self.kind == "Y" else py - min_y),
        )

    @cached_property
    def contour(self):
        return [self.transform(point) for point in self.piece.vertices]


@dataclass
class Layout:
    name: str
    placements: list[Placement]
    fabric_width: float
    used_length: float
    total_piece_area: float
    utilization: float
    collisions: list[tuple[str, str]]


@dataclass
class DpeMarker:
    name: str
    pieces: list[Piece]
    width: float
    length: float
    efficiency: float


class ParseError(Exception):
    pass


@dataclass(frozen=True)
class StylePart:
    name: str
    normal: int
    mirror_y: int

    @property
    def counts(self):
        return self.normal, 0, self.mirror_y


def read_dpe_styles(path):
    from zipfile import BadZipFile, ZipFile

    try:
        with ZipFile(path) as archive:
            styles = {}
            for entry in archive.infolist():
                if entry.is_dir() or not entry.filename.startswith("styles/data/"):
                    continue
                name = Path(entry.filename).name
                if name in styles or entry.file_size > 2_000_000:
                    raise ParseError(f"{name}: Yinelenen veya aşırı büyük stil kaydı.")
                lines = archive.read(entry).decode("cp1254").splitlines()
                if not lines or lines[0].strip() != "%22":
                    raise ParseError(f"{name}: Desteklenen %22 stil yapısı bulunamadı.")
                records = []
                seen = set()
                for index, line in enumerate(lines):
                    if line.strip() != "+":
                        continue
                    try:
                        part = lines[index + 1].strip()
                        fields = lines[index + 3].split()
                        normal, mirror_y = map(int, fields[:2])
                    except (IndexError, ValueError) as exc:
                        raise ParseError(f"{name}: Kalıp kaydının adet alanları okunamadı.") from exc
                    if not part or part in seen or min(normal, mirror_y) < 0:
                        raise ParseError(f"{name}: Kalıp adı veya adedi geçersiz.")
                    records.append(StylePart(part, normal, mirror_y))
                    seen.add(part)
                if not records or next((line.strip() for line in reversed(lines) if line.strip()), "") != "-":
                    raise ParseError(f"{name}: Stil kaydı boş veya eksik.")
                styles[name] = records
    except (BadZipFile, RuntimeError, UnicodeDecodeError) as exc:
        raise ParseError("DPE stil kayıtları okunamadı.") from exc
    if not styles:
        raise ParseError("DPE arşivinde stil kaydı bulunamadı.")
    return styles


def dpe_preview_entries(archive):
    return [entry for entry in archive.infolist() if entry.filename.startswith("layY/preview/")
            and not entry.is_dir()]


def read_dpe_marker(path, marker_name=None, *, as_templates=False):
    from xml.etree import ElementTree
    from zipfile import BadZipFile, ZipFile

    try:
        with ZipFile(path) as archive:
            entries = dpe_preview_entries(archive)
            if marker_name is not None:
                entries = [entry for entry in entries if Path(entry.filename).name == marker_name]
            if len(entries) != 1:
                raise ParseError("DPE arşivinde tek bir layY pastal önizlemesi bulunmalı.")
            entry = entries[0]
            if entry.file_size > 25_000_000:
                raise ParseError("DPE önizlemesi desteklenen boyutu aşıyor.")
            root = ElementTree.fromstring(archive.read(entry))
    except (BadZipFile, ElementTree.ParseError, RuntimeError) as exc:
        raise ParseError("DPE arşivi veya layY önizlemesi okunamadı.") from exc
    info = root.find("{internalinfo}markerinfo")
    if root.tag != "{http://www.w3.org/2000/svg}svg" or info is None:
        raise ParseError("DPE önizlemesinde pastal bilgisi bulunamadı.")
    try:
        count, placed = int(info.attrib["total"]), int(info.attrib["placed"])
        width, length, efficiency = (float(info.attrib[key]) for key in ("wid", "len", "eff"))
        frame = tuple(map(float, root.get("viewBox", "").split()))
    except (KeyError, ValueError) as exc:
        raise ParseError("DPE pastal ölçüleri veya adet bilgileri geçersiz.") from exc
    if (not 1 <= count == placed <= 2000 or not math.isfinite(width) or not math.isfinite(length)
            or min(width, length) <= 0 or not 0 <= efficiency <= 100
            or frame != (0, 0, length, width)):
        raise ParseError("DPE önizlemesi eksik yerleşim veya desteklenmeyen ölçü içeriyor.")
    groups = root.findall("{*}g")
    if len(groups) != count or root.get("transform"):
        raise ParseError("DPE parça grupları bildirilen adetle eşleşmiyor.")

    pieces = []
    for index, group in enumerate(groups, 1):
        classes = tuple(group.get("class", "").split())
        ids = {code[:3]: code for code in classes if re.fullmatch(r"(?:cpc|csz|cbu|cst)\d+", code)}
        if set(ids) != {"cpc", "csz", "cbu", "cst"} or len(classes) != 4:
            raise ParseError(f"DPE kalıp {index}: Parça, beden veya grup kodu eksik.")
        if len(group) != 1 or group[0].tag != "{http://www.w3.org/2000/svg}polyline":
            raise ParseError(f"DPE kalıp {index}: Desteklenmeyen kontur yapısı.")
        if group.get("transform") or group[0].get("transform"):
            raise ParseError(f"DPE kalıp {index}: Ek kontur dönüşümü desteklenmiyor.")
        try:
            raw = [tuple(map(float, token.split(","))) for token in group[0].attrib["points"].split()]
        except (KeyError, ValueError) as exc:
            raise ParseError(f"DPE kalıp {index}: Kontur koordinatları okunamadı.") from exc
        if (not raw or any(len(point) != 2 or not all(map(math.isfinite, point)) for point in raw)
                or math.dist(raw[0], raw[-1]) > 0.002):
            raise ParseError(f"DPE kalıp {index}: Kapanan bir kesim konturu bulunamadı.")
        min_x = min(x for x, _ in raw)
        max_y = max(y for _, y in raw)
        if not as_templates and any(
            x < -0.01 or x > length + 0.01 or y < -0.01 or y > width + 0.01 for x, y in raw
        ):
            raise ParseError(f"DPE kalıp {index}: Kontur kaynak kumaş sınırlarını aşıyor.")
        vertices = []
        for x, y in raw[:-1]:
            point = (x - min_x, max_y - y)
            if not vertices or math.dist(point, vertices[-1]) > 1e-8:
                vertices.append(point)
        if len(vertices) < 3 or polygon_area(vertices) <= 1e-8 or not simple_contour(vertices):
            raise ParseError(f"DPE kalıp {index}: Kontur basit bir kapalı çokgen oluşturmuyor.")
        pieces.append(Piece(f"DPE-{index:04d}", f"{ids['cpc']} · {ids['csz']} · {index:03d}",
                            ids["csz"], 1, vertices, "layY", 1, set(), source_classes=classes))
    return DpeMarker(Path(entry.filename).name, pieces, width, length, efficiency)


@dataclass
class DpeStyleJob:
    parts: list[StylePart]
    contours: dict
    sizes: tuple[str, ...]
    width: float


def match_style_preview(parts, marker, data):
    names = [part.name.encode("cp1254") for part in parts]
    positions = [data.find(name + b"\0") for name in names]
    if any(position < 0 for position in positions) or positions != sorted(set(positions)):
        return None
    by_code = {f"cpc{index:04d}": part for index, part in enumerate(parts)}
    counts = {}
    contours = {}
    for piece in marker.pieces:
        ids = {code[:3]: code for code in piece.source_classes}
        part = by_code.get(ids["cpc"])
        if part is None:
            return None
        counts.setdefault(ids["cbu"], Counter())[part.name] += 1
        contours.setdefault((part.name, ids["csz"]), piece)
    expected = Counter({part.name: sum(part.counts) for part in parts if sum(part.counts)})
    if not counts or any(count != expected for count in counts.values()):
        return None
    return contours


def load_dpe_style_jobs(path):
    from zipfile import ZipFile

    styles = read_dpe_styles(path)
    jobs = {}
    with ZipFile(path) as archive:
        for entry in dpe_preview_entries(archive):
            name = Path(entry.filename).name
            data_path = f"layY/data/{name}"
            if data_path not in archive.namelist():
                continue
            if archive.getinfo(data_path).file_size > 25_000_000:
                raise ParseError(f"{name}: layY parça dizini çok büyük.")
            data = archive.read(data_path)
            marker = read_dpe_marker(path, name, as_templates=True)
            for style, parts in styles.items():
                contours = match_style_preview(parts, marker, data)
                if not contours:
                    continue
                if style not in jobs:
                    jobs[style] = DpeStyleJob(parts, {}, (), marker.width)
                job = jobs[style]
                for key, piece in contours.items():
                    job.contours.setdefault(key, piece)
                job.sizes = tuple(sorted({size for _, size in job.contours}))
    if not jobs:
        raise ParseError("Stil adları ve adetleri, layY parça diziniyle doğrulanamadı.")
    return jobs


def build_style_pieces(job, part_rows, size_rows):
    pieces = []
    for size, (ratio, size_group) in size_rows.items():
        if not ratio:
            continue
        for name, (normal, mirror_x, mirror_y, rotation, part_group) in part_rows.items():
            if not (normal or mirror_x or mirror_y):
                continue
            source = job.contours.get((name, size))
            if source is None:
                raise ValueError(f"{name} / {size}: Arşivde bu bedenin konturu bulunamadı.")
            pieces.append(replace(source, block_name=f"{name}/{size}", name=name, size=size,
                                  normal=normal * ratio, mirror_x=mirror_x * ratio,
                                  mirror_y=mirror_y * ratio, rotation=rotation,
                                  part_group=part_group, size_group=size_group))
    if not pieces:
        raise ValueError("En az bir beden ve bir kalıp adedi seçin.")
    if sum(sum(piece.counts) for piece in pieces) > 2000:
        raise ValueError("En fazla 2.000 parça seçilebilir.")
    return pieces


def _entity_dict(entity: dict) -> dict[str, str]:
    # This DXF sample uses one occurrence of the relevant group codes per entity.
    out: dict[str, str] = {}
    for code, value in entity["pairs"]:
        out[code] = value.strip()
    return out


def _read_dxf_entities(path: Path) -> list[dict]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise ParseError(f"DXF dosyası okunamadı: {exc}") from exc
    if len(lines) % 2:
        raise ParseError("DXF grup kodu/değer satır sayısı çift değil; dosya yapısı beklenenden farklı.")
    entities: list[dict] = []
    current = None
    for i in range(0, len(lines), 2):
        code = lines[i].strip()
        value = lines[i + 1].rstrip("\r\n")
        if code == "0":
            if current is not None:
                entities.append(current)
            current = {"type": value.strip(), "pairs": []}
        elif current is not None:
            current["pairs"].append((code, value))
    if current is not None:
        entities.append(current)
    return entities


def _polygon_signed_area(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    return 0.5 * sum(
        points[i][0] * points[(i + 1) % len(points)][1]
        - points[(i + 1) % len(points)][0] * points[i][1]
        for i in range(len(points))
    )


def polygon_area(points: list[tuple[float, float]]) -> float:
    return abs(_polygon_signed_area(points))


def _extract_polyline(block_entities: list[dict], start_index: int) -> tuple[list[tuple[float, float]], int, bool, bool]:
    header = _entity_dict(block_entities[start_index])
    flags = int(header.get("70", "0") or 0)
    vertices: list[tuple[float, float]] = []
    has_bulge = False
    for ent in block_entities[start_index + 1:]:
        if ent["type"] == "SEQEND":
            break
        if ent["type"] != "VERTEX":
            raise ParseError("POLYLINE dizisinde SEQEND veya VERTEX bekleniyordu.")
        d = _entity_dict(ent)
        try:
            x = float(d["10"])
            y = float(d["20"])
        except (KeyError, ValueError) as exc:
            raise ParseError("DXF içinde koordinatı eksik bir VERTEX bulundu.") from exc
        if not math.isfinite(x) or not math.isfinite(y):
            raise ParseError("DXF kontur koordinatları sonlu olmalı.")
        vertices.append((x, y))
        if "42" in d and float(d["42"]) != 0:
            has_bulge = True
    else:
        raise ParseError("POLYLINE için SEQEND bulunamadı.")
    closed_by_duplicate = len(vertices) >= 2 and math.dist(vertices[0], vertices[-1]) <= 0.02
    closed_by_flag = bool(flags & 1)
    return vertices, flags, (closed_by_duplicate or closed_by_flag), has_bulge


def parse_dxf(path: Path) -> tuple[list[Piece], set[int], dict]:
    entities = _read_dxf_entities(path)
    blocks: list[dict] = []
    current = None
    for ent in entities:
        if ent["type"] == "BLOCK":
            d = _entity_dict(ent)
            current = {"name": d.get("2", "(isimsiz)"), "entities": []}
        elif ent["type"] == "ENDBLK":
            if current is not None:
                blocks.append(current)
                current = None
        elif current is not None:
            current["entities"].append(ent)

    pieces: list[Piece] = []
    all_label_ids: set[int] = set()
    diagnostics = {
        "block_count": len(blocks),
        "polyline_count": sum(1 for e in entities if e["type"] == "POLYLINE"),
        "entity_types": Counter(e["type"] for e in entities),
        "layer1_contours": 0,
        "closed_layer1_contours": 0,
        "bulged_layer1_contours": 0,
        "all_vertices": 0,
        "mapped_outer_vertices": 0,
        "unmapped_outer_vertices": 0,
        "line_layers": Counter(_entity_dict(e).get("8", "0") for e in entities if e["type"] == "LINE"),
    }

    for block in blocks:
        be = block["entities"]
        meta: dict[str, str] = {}
        labels: set[int] = set()
        label_coords: set[tuple[float, float]] = set()
        for ent in be:
            if ent["type"] == "TEXT":
                d = _entity_dict(ent)
                text = d.get("1", "")
                for key in ("Piece Name:", "Size:", "Quantity:"):
                    if text.startswith(key):
                        meta[key[:-1]] = text.split(":", 1)[1].strip()
                if text.startswith("#-"):
                    try:
                        label = int(text[1:])
                        labels.add(label)
                        all_label_ids.add(label)
                        label_coords.add((round(float(d["10"]), 2), round(float(d["20"]), 2)))
                    except (ValueError, KeyError):
                        pass

        layer1_candidates = []
        for idx, ent in enumerate(be):
            if ent["type"] != "POLYLINE":
                continue
            d = _entity_dict(ent)
            layer = d.get("8", "0")
            if layer == "1":
                vertices, flags, closed, has_bulge = _extract_polyline(be, idx)
                layer1_candidates.append((vertices, flags, closed, has_bulge))

        if not layer1_candidates:
            raise ParseError(f"{block['name']} bloğunda layer 1 konturu bulunamadı.")
        if len(layer1_candidates) != 1:
            raise ParseError(f"{block['name']} bloğunda {len(layer1_candidates)} adet layer 1 konturu var; seçim kuralı belirsiz.")
        vertices, flags, closed, has_bulge = layer1_candidates[0]
        diagnostics["layer1_contours"] += 1
        if closed:
            diagnostics["closed_layer1_contours"] += 1
        if has_bulge:
            diagnostics["bulged_layer1_contours"] += 1
        if not closed:
            raise ParseError(f"{block['name']} layer 1 konturu kapalı değil; yerleştirme durduruldu.")
        if flags & ~129:
            raise ParseError(f"{block['name']} layer 1 konturu basit bir 2B POLYLINE değil.")
        if has_bulge:
            raise ParseError(f"{block['name']} layer 1 konturunda DXF bulge/yay verisi var; bu sürüm bunu henüz işleyemiyor.")
        if len(vertices) >= 2 and math.dist(vertices[0], vertices[-1]) <= 0.02:
            vertices = vertices[:-1]
        diagnostics["all_vertices"] += len(vertices)
        for vx, vy in vertices:
            if (round(vx, 2), round(vy, 2)) in label_coords:
                diagnostics["mapped_outer_vertices"] += 1
            else:
                diagnostics["unmapped_outer_vertices"] += 1
        if len(vertices) < 3 or polygon_area(vertices) < 0.01 or not simple_contour(vertices):
            raise ParseError(f"{block['name']} konturu geçerli bir alan oluşturmuyor.")

        try:
            size = int(float(meta.get("Size", "40")))
            dxf_qty = int(float(meta.get("Quantity", "1")))
        except ValueError as exc:
            raise ParseError(f"{block['name']} beden/adet metaverisi sayısal değil.") from exc
        if dxf_qty < 0:
            raise ParseError(f"{block['name']} parça adedi negatif olamaz.")
        name = meta.get("Piece Name", block["name"])
        grainlines = []
        guides = []
        inner_paths = []
        drill_points = []
        markings = []
        for index, ent in enumerate(be):
            data = _entity_dict(ent)
            layer = data.get("8", "").lstrip("0")
            entity_type = ent["type"]
            if layer == "11" and entity_type == "POLYLINE":
                points, flags, closed, bulged = _extract_polyline(be, index)
                if bulged or flags & ~129:
                    raise ParseError(f"{block['name']}: Katman 11 eğrisi desteklenmiyor.")
                if len(points) >= 2:
                    inner_paths.append(tuple(points + ([points[0]] if closed and points[0] != points[-1] else [])))
            if layer == "13" and entity_type == "POINT":
                point = float(data["10"]), float(data["20"])
                if not all(map(math.isfinite, point)):
                    raise ParseError(f"{block['name']}: Katman 13 delme koordinatı geçersiz.")
                drill_points.append(point)
            if layer == "15" and entity_type == "TEXT":
                x, y = float(data["10"]), float(data["20"])
                height, angle = float(data.get("40", "3")), float(data.get("50", "0"))
                if not all(map(math.isfinite, (x, y, height, angle))) or height <= 0:
                    raise ParseError(f"{block['name']}: Katman 15 yazı geometrisi geçersiz.")
                markings.append((data.get("1", ""), (x, y), height, angle))
            if entity_type != "LINE" or layer not in {"6", "7", "11"}:
                continue
            segment = tuple((float(data[x]), float(data[y]))
                            for x, y in (("10", "20"), ("11", "21")))
            if not all(math.isfinite(v) for point in segment for v in point):
                raise ParseError(f"{block['name']} geçersiz çizgi koordinatı içeriyor.")
            {"6": guides, "7": grainlines, "11": inner_paths}[layer].append(segment)
        grainline = grainlines[0] if len(grainlines) == 1 else None
        piece = Piece(
            block_name=block["name"], name=name, size=size, dxf_quantity=dxf_qty,
            vertices=vertices, layer="1", polyline_flags=flags, label_ids=labels,
            grainline=grainline, guides=tuple(guides),
            inner_paths=tuple(inner_paths), drill_points=tuple(drill_points), markings=tuple(markings),
        )
        pieces.append(piece)

    # In this sample, all 337 RUL rule IDs are represented by DXF text labels.
    return pieces, all_label_ids, diagnostics


def parse_rul(path: Path) -> RulData:
    try:
        lines = path.read_text(encoding="ascii", errors="replace").splitlines()
    except OSError as exc:
        raise ParseError(f"RUL dosyası okunamadı: {exc}") from exc
    headers: dict[str, str] = {}
    rules: dict[int, list[float]] = {}
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.upper().startswith("RULE: DELTA"):
            parts = line.split()
            if len(parts) < 4:
                raise ParseError(f"Eksik RUL kural satırı: {line[:80]}")
            try:
                rule_id = int(parts[2])
                values = [float(x) for x in parts[3:]]
            except ValueError as exc:
                raise ParseError(f"RUL kural satırı sayısal olarak çözümlenemedi: {line[:80]}") from exc
            if not all(math.isfinite(value) for value in values):
                raise ParseError(f"RUL {rule_id} sonlu olmayan değer içeriyor.")
            if rule_id in rules:
                raise ParseError(f"RUL içinde yinelenen kural numarası: {rule_id}")
            rules[rule_id] = values
        elif ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().upper()] = v.strip()

    try:
        units = headers["UNITS"].upper()
        sample_size = int(headers["SAMPLE SIZE"])
        sizes = [int(x) for x in headers["SIZE LIST"].split()]
        expected_count = int(headers["NUMBER OF SIZES"])
    except (KeyError, ValueError) as exc:
        raise ParseError("RUL başlıklarında UNITS, SAMPLE SIZE, NUMBER OF SIZES veya SIZE LIST eksik/hatalı.") from exc
    if len(sizes) != expected_count:
        raise ParseError(f"RUL beden listesinde {len(sizes)} beden var; başlık {expected_count} diyor.")
    if sample_size not in sizes:
        raise ParseError("RUL numune bedeni beden listesinde bulunmuyor.")
    if units != "METRIC":
        raise ParseError(f"Bu prototip yalnız METRIC birimini destekliyor; dosyada {units} yazıyor.")
    if len(rules) == 0:
        raise ParseError("RUL dosyasında DELTA kuralı bulunamadı.")
    for rule_id, values in rules.items():
        if len(values) != 2 * expected_count:
            raise ParseError(f"RUL {rule_id} için {2 * expected_count} DELTA değeri bekleniyordu.")
    sample_idx = sizes.index(sample_size)
    nonzero_sample = [rid for rid, vals in rules.items() if abs(vals[2 * sample_idx]) > 1e-8 or abs(vals[2 * sample_idx + 1]) > 1e-8]
    if nonzero_sample:
        raise ParseError(f"Numune bedeninde sıfır olmayan {len(nonzero_sample)} RUL kuralı var; DXF/RUL eşleşmesi doğrulanamadı.")
    return RulData(
        version=headers.get("VERSION", ""), units=units, sample_size=sample_size,
        sizes=sizes, rules=rules,
    )


def parse_plt_summary(path: Path) -> dict:
    text = path.read_text(encoding="ascii", errors="replace")
    commands = Counter(re.findall(r"(?m)^([A-Z]{2})", text))
    coords = []
    for _, body in re.findall(r"(?m)^(PU|PD)([^\r\n]*)", text):
        for x, y in re.findall(r"(-?\d+),(-?\d+)", body):
            coords.append((int(x), int(y)))
    return {
        "bytes": path.stat().st_size,
        "commands": commands,
        "points": len(coords),
        "extent": (
            min(x for x, _ in coords), min(y for _, y in coords),
            max(x for x, _ in coords), max(y for _, y in coords),
        ) if coords else None,
    }


def _orientation(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _proper_segments_cross(a, b, c, d, eps=1e-9) -> bool:
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)
    return ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and ((o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps))


def edges(poly):
    return list(zip(poly, poly[1:] + poly[:1]))


def simple_contour(poly):
    if len(set(poly)) != len(poly):
        return False

    def on_segment(a, b, p):
        return abs(_orientation(a, b, p)) <= 1e-9 and all(
            min(start, end) <= coord <= max(start, end)
            for start, end, coord in zip(a, b, p)
        )

    polygon_edges = edges(poly)
    for index, (a, b) in enumerate(polygon_edges):
        c = polygon_edges[(index + 1) % len(poly)][1]
        if on_segment(a, b, c) or on_segment(b, c, a):
            return False
        for other in range(index + 2, len(poly)):
            if index == 0 and other == len(poly) - 1:
                continue
            c, d = polygon_edges[other]
            if (_proper_segments_cross(a, b, c, d)
                    or on_segment(a, b, c) or on_segment(a, b, d)
                    or on_segment(c, d, a) or on_segment(c, d, b)):
                return False
    return True


def polygons_overlap(a, b):
    # Positive-area intersection only. Edge contact is allowed.
    tolerance = 1e-8
    for ax, bx in zip(zip(*a), zip(*b)):
        if min(max(ax), max(bx)) - max(min(ax), min(bx)) <= tolerance:
            return False
    a_edges, b_edges = edges(a), edges(b)
    if any(_proper_segments_cross(p, q, r, s)
           for p, q in a_edges for r, s in b_edges):
        return True

    # With no proper crossing, interior interval ordering is constant between vertex levels.
    def intervals(poly_edges, y):
        crossings = sorted(
            x1 + (x2 - x1) * (y - y1) / (y2 - y1)
            for (x1, y1), (x2, y2) in poly_edges if (y1 > y) != (y2 > y)
        )
        return list(zip(crossings[::2], crossings[1::2]))

    levels = sorted({y for _, y in a + b})
    return any(
        min(hi_a, hi_b) - max(lo_a, lo_b) > tolerance
        for bottom, top in zip(levels, levels[1:]) if top - bottom > tolerance
        for lo_a, hi_a in intervals(a_edges, (top + bottom) / 2)
        for lo_b, hi_b in intervals(b_edges, (top + bottom) / 2)
    )


STRATEGIES = {
    "Alan": lambda piece: -piece.area,
    "Yükseklik": lambda piece: -piece.height,
    "Genişlik": lambda piece: -piece.width,
}
PALETTE = {"S": "#d7e8f6", "X": "#f7dfc6", "Y": "#dcebd7"}


@dataclass(frozen=True)
class GroupOption:
    shape: RotatedContour
    offset_x: float
    offset_y: float
    width: float
    height: float


def group_options(piece, copies, gap, angles):
    for angle in angles:
        shape = RotatedContour(piece, angle)
        step_x, step_y = shape.width + gap, shape.height + gap
        coordinates = [(column * step_x, row * step_y) for _, column, row in copies]
        xs, ys = zip(*coordinates)
        yield GroupOption(shape, min(xs), min(ys),
                          max(xs) - min(xs) + shape.width, max(ys) - min(ys) + shape.height)


def validate_job(pieces, fabric_width, gap):
    if not math.isfinite(fabric_width) or fabric_width <= 0:
        raise ValueError("Kumaş eni sonlu ve sıfırdan büyük olmalı.")
    if not math.isfinite(gap) or gap < 0:
        raise ValueError("Boşluk sonlu ve sıfır veya daha büyük olmalı.")
    for piece in pieces:
        if any(type(value) is not int or value < 0 for value in piece.counts):
            raise ValueError(f"{piece.name} / {piece.size}: S, X ve Y negatif olmayan tam sayı olmalı.")
        if piece.rotation not in ROTATIONS:
            raise ValueError(f"{piece.name}: Dönme seçimi geçersiz.")
    active = [piece for piece in pieces if any(piece.counts)]
    count = sum(sum(piece.counts) for piece in active)
    if not count:
        raise ValueError("Yerleştirilecek kalıp yok. En az bir S, X veya Y adedi girin.")
    if count > 2000:
        raise ValueError("Bu prototip bir yerleşimde en çok 2000 kopya işler.")

    for piece in active:
        if piece.source_classes and piece.grainline is None:
            continue
        if piece.grainline is None:
            raise ValueError(f"{piece.name}: Tek bir katman 7 düz iplik adayı gerekli.")
        (ax, ay), (bx, by) = piece.grainline
        if abs(ay - by) > 1e-8 or abs(ax - bx) <= 1e-8:
            raise ValueError(f"{piece.name}: Kaynak düz iplik adayı yatay değil veya uzunluğu sıfır.")
    return active, count


def create_layout(pieces: list[Piece], fabric_width: float, gap: float) -> Layout:
    active, count = validate_job(pieces, fabric_width, gap)
    units = []
    for piece in active:
        group = ([("S", 0, 0)] if piece.normal else [])
        group += [("X", i, 0) for i in range(1, piece.mirror_x + 1)]
        group += [("Y", 0, i) for i in range(1, piece.mirror_y + 1)]
        for copies, repetitions in ((group, 1), ([("S", 0, 0)], max(0, piece.normal - 1))):
            if not repetitions:
                continue
            options = list(group_options(piece, copies, gap, ROTATIONS[piece.rotation]))
            fitting = [option for option in options if option.height <= fabric_width + 1e-8]
            if not fitting:
                needed = min(option.height for option in options)
                raise ValueError(f"{piece.name} / {piece.size}: İzinli açılarda en az {needed:.2f} mm kumaş eni gerekiyor.")
            units.extend([(piece, copies, fitting)] * repetitions)

    # Compare multiple orderings and placement scores, including the zero-rotation baseline.
    best = None
    for name, key in STRATEGIES.items():
        ordered = sorted(units, key=lambda unit: key(unit[0]))
        for mode in ("length", "height", "width", "baseline"):
            result = pack_columns(ordered, fabric_width, gap, mode)
            if result is None:
                continue
            length, plan = result
            if best is None or length < best[0] - 1e-8:
                best = length, plan, name

    length, plan, name = best
    if not math.isfinite(length):
        raise ValueError("Yerleşim koordinatları desteklenen sayısal aralığı aşıyor.")
    if count <= 40:
        tightened_length, tightened_plan = tighten_plan(plan, fabric_width, gap)
        if tightened_length < length - 1e-8:
            length, plan = tightened_length, tightened_plan
    if count <= 60:
        length, plan = search_contour_layout(units, plan, length, fabric_width, gap)
    placements = []
    for (piece, copies, _), x, y, option in plan:
        placements.extend(place_group(piece, copies, x, y, option, gap, len(placements)))
    total_area = sum(sum(piece.counts) * piece.area for piece in active)
    return Layout(name, placements, fabric_width, length, total_area,
                  total_area / (fabric_width * length), find_collisions(placements))


def place_group(piece, copies, x, y, option, gap, start=0):
    step_x, step_y = option.shape.width + gap, option.shape.height + gap
    return [
        Placement(piece, start + index, x + (column * step_x - option.offset_x),
                  y + (row * step_y - option.offset_y), kind, option.shape.angle)
        for index, (kind, column, row) in enumerate(copies, 1)
    ]


def contour_bands(placement):
    # Each rectangle encloses the part of the contour in one horizontal band.
    contour = placement.contour
    polygon_edges = edges(contour)
    height = placement.shape.height
    levels = [placement.y + height * i / 12 for i in range(13)]
    for bottom, top in zip(levels, levels[1:]):
        xs = [x for x, y in contour if bottom <= y <= top]
        for (x1, y1), (x2, y2) in polygon_edges:
            for level in (bottom, top):
                if (y1 < level < y2) or (y2 < level < y1):
                    xs.append(x1 + (x2 - x1) * (level - y1) / (y2 - y1))
        if xs:
            yield min(xs), max(xs), bottom, top


def first_clear_x(bands, fixed_bands, y, gap):
    blocked = sorted(
        (fixed_left - right - gap, fixed_right - left + gap)
        for left, right, bottom, top in bands
        for fixed_left, fixed_right, fixed_bottom, fixed_top in fixed_bands
        if top + y + gap > fixed_bottom and fixed_top + gap > bottom + y
        and fixed_right - left + gap > 0
    )
    x = 0.0
    for low, high in blocked:
        if low >= x:
            break
        x = max(x, high)
    return x


def search_contour_layout(units, best_plan, best_length, fabric_width, gap):
    # Keep the previous solution as a fallback. Search both fabric axes and
    # cache each local contour envelope for reuse at different coordinates.
    y_steps = 8 if len(units) <= 24 else 4
    orders = [
        sorted(units, key=lambda unit: -unit[0].area * len(unit[1])),
        sorted(units, key=lambda unit: -next(group_options(unit[0], unit[1], gap, (0,))).width),
    ]
    if len(units) <= 24:
        orders.append(sorted(units, key=lambda unit: -next(group_options(unit[0], unit[1], gap, (0,))).height))
        orders.append(list(reversed(orders[0])))
    attempts = [(order, False) for order in orders]
    if any(unit[0].rotation != "Yok" for unit in units):
        attempts += [(order, True) for order in orders]
    for order, fixed_angles in attempts:
        cache = {}
        fixed = []
        extents = []
        plan = []
        length = 0.0
        for unit in order:
            piece, copies, allowed_options = unit
            if id(unit) not in cache:
                options = []
                for option in allowed_options:
                    if (fixed_angles and option.shape.angle) or option.width > best_length + 1e-8:
                        continue
                    bands = [band for pl in place_group(piece, copies, 0, 0, option, gap)
                             for band in contour_bands(pl)]
                    options.append((option, bands))
                cache[id(unit)] = options
            selected = None
            for option, bands in cache[id(unit)]:
                free_y = max(0.0, fabric_width - option.height)
                positions = {free_y * i / y_steps for i in range(y_steps + 1)}
                for bottom, top in extents:
                    if 0 <= top + gap <= free_y:
                        positions.add(top + gap)
                    if 0 <= bottom - option.height - gap <= free_y:
                        positions.add(bottom - option.height - gap)
                # Bound refinement cost on long layouts.
                if len(positions) > 16:
                    ordered = sorted(positions)
                    positions = {ordered[i * (len(ordered) - 1) // 15] for i in range(16)}
                for y in sorted(positions):
                    x = first_clear_x(bands, fixed, y, gap)
                    end = x + option.width
                    score = (max(length, end), end, y, abs(option.shape.angle))
                    if selected is None or score < selected[0]:
                        selected = score, x, y, option, bands
            if selected is None or selected[0][0] >= best_length - 1e-8:
                break
            (length, *_), x, y, option, bands = selected
            plan.append((unit, x, y, option))
            extents.append((y, y + option.height))
            fixed.extend((left + x, right + x, bottom + y, top + y)
                         for left, right, bottom, top in bands)
        else:
            best_length, best_plan = length, plan
    return best_length, best_plan


def tighten_plan(plan, fabric_width, gap):
    # Try every permitted angle at the existing Y origins. Conservative band
    # bounds allow interlocking silhouettes while protecting the configured gap.
    fixed_bands = []
    tightened = []
    length = 0.0
    for unit, _, y, _ in sorted(plan, key=lambda entry: (entry[1], entry[2])):
        piece, copies, options = unit
        candidates = []
        for option in options:
            if y + option.height > fabric_width + 1e-8:
                continue
            bands = [band for pl in place_group(piece, copies, 0, y, option, gap)
                     for band in contour_bands(pl)]
            x = first_clear_x(bands, fixed_bands, 0, gap)
            candidates.append((x + option.width, x, option, bands))
        end, x, option, bands = min(candidates, key=lambda candidate: candidate[0])
        fixed_bands.extend((left + x, right + x, bottom, top) for left, right, bottom, top in bands)
        tightened.append((unit, x, y, option))
        length = max(length, end)
    return length, tightened


def pack_columns(units, fabric_width, gap, mode):
    plan = []
    x = y = column_width = 0.0
    for unit in units:
        _, _, options = unit
        candidates = []
        for option in options:
            if mode == "baseline" and option.shape.angle:
                continue
            fits = y + option.height <= fabric_width + 1e-8
            next_x, next_y = (x, y) if fits else (x + column_width + gap, 0.0)
            width = max(column_width, option.width) if fits else option.width
            end = next_x + width
            penalty = 0 if fits else 1
            if mode == "height":
                score = penalty, next_y + option.height, end
            elif mode == "width":
                score = penalty, end, option.width
            else:
                score = end, penalty, next_y + option.height
            candidates.append((score, next_x, next_y, width, option))
        if not candidates:
            return None
        _, x, y, column_width, option = min(candidates, key=lambda candidate: candidate[0])
        plan.append((unit, x, y, option))
        y += option.height + gap
    return x + column_width, plan


def find_collisions(placements):
    collisions = []
    active = []
    for current in sorted(placements, key=lambda pl: pl.x):
        active = [pl for pl in active if pl.x + pl.shape.width > current.x + 1e-8]
        for other in active:
            if (min(current.y + current.shape.height, other.y + other.shape.height)
                    - max(current.y, other.y) <= 1e-8):
                continue
            if polygons_overlap(current.contour, other.contour):
                collisions.append((placement_label(other), placement_label(current)))
        active.append(current)
    return collisions


def placement_label(placement):
    return f"{placement.piece.name} / {placement.piece.size} · {placement.kind}{placement.instance_no} · {placement.angle}°"


def unfold_piece(piece):
    if not piece.guides:
        return piece
    if len(piece.guides) != 1:
        raise ParseError(f"{piece.name}: Birden fazla katlama çizgisi var.")
    a, b = piece.guides[0]
    length = math.dist(a, b)
    vertices = piece.vertices
    if length <= 1e-8:
        raise ParseError(f"{piece.name}: Katlama çizgisi sıfır uzunlukta.")
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    signed = [(x - a[0]) * -uy + (y - a[1]) * ux for x, y in vertices]
    on_fold = [abs(d) <= 0.02 for d in signed]
    starts = [i for i, seam in enumerate(on_fold) if seam and not on_fold[i - 1]]
    if len(starts) != 1 or sum(on_fold) < 2 or (min(signed) < -0.02 and max(signed) > 0.02):
        raise ParseError(f"{piece.name}: Katlama çizgisi tek bir dış kenarla eşleşmiyor.")
    start = starts[0]
    end = (start + sum(on_fold) - 1) % len(vertices)
    seam = vertices[start], vertices[end]
    if min(math.dist(a, seam[0]) + math.dist(b, seam[1]),
           math.dist(a, seam[1]) + math.dist(b, seam[0])) > 0.04:
        raise ParseError(f"{piece.name}: Katlama çizgisinin uçları dış kenarla eşleşmiyor.")

    def reflect(point):
        x, y = point
        distance = (x - a[0]) * -uy + (y - a[1]) * ux
        return x + 2 * distance * uy, y - 2 * distance * ux

    outer = (vertices[end:] + vertices[:end])[0:len(vertices) - sum(on_fold) + 2]
    full = outer + [reflect(point) for point in reversed(outer[1:-1])]
    if not simple_contour(full):
        raise ParseError(f"{piece.name}: Katlama açıldığında geçerli dış kontur oluşmadı.")

    def mirror_path(path):
        return tuple(map(reflect, path))

    axis_degrees = math.degrees(math.atan2(uy, ux))
    return replace(
        piece, vertices=full, guides=(),
        inner_paths=tuple(dict.fromkeys((*piece.inner_paths, *map(mirror_path, piece.inner_paths)))),
        drill_points=tuple(dict.fromkeys((*piece.drill_points, *map(reflect, piece.drill_points)))),
        markings=tuple(dict.fromkeys((*piece.markings, *((text, reflect(point), height, 2 * axis_degrees - angle)
                            for text, point, height, angle in piece.markings)))),
    )


def fabric_length_mm(value):
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", value.strip()):
        raise ValueError("Kumaş boyunu metre cinsinden sayı olarak girin.")
    metres = float(value.replace(",", "."))
    if not 1 <= metres <= 100:
        raise ValueError("Kumaş boyu 1 ile 100 metre arasında olmalı.")
    return metres * 1000


def ink_angle(placement, point, angle):
    radians = math.radians(angle)
    anchor = placement.transform(point)
    end = placement.transform((point[0] + math.cos(radians), point[1] + math.sin(radians)))
    degrees = math.degrees(math.atan2(end[1] - anchor[1], end[0] - anchor[0]))
    return (degrees + 90) % 180 - 90


def point_segment_distance(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    squared = dx * dx + dy * dy
    if not squared:
        return math.dist(point, a)
    t = max(0, min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / squared))
    return math.dist(point, (a[0] + t * dx, a[1] + t * dy))


def can_place(candidate, placements, length, width, gap):
    right = candidate.x + candidate.shape.width
    top = candidate.y + candidate.shape.height
    if min(candidate.x, candidate.y) < -1e-8 or right > length + 1e-8 or top > width + 1e-8:
        return False
    for other in placements:
        if other.instance_no == candidate.instance_no:
            continue
        if (right + gap <= other.x + 1e-8 or other.x + other.shape.width + gap <= candidate.x + 1e-8
                or top + gap <= other.y + 1e-8 or other.y + other.shape.height + gap <= candidate.y + 1e-8):
            continue
        if polygons_overlap(candidate.contour, other.contour):
            return False
        if gap and any(
            point_segment_distance(point, a, b) < gap - 1e-8
            for source, target in ((candidate.contour, other.contour), (other.contour, candidate.contour))
            for a, b in edges(target) for point in source
        ):
            return False
    return True


def snap_drop(candidate, placements, length, width, gap):
    max_x = length - candidate.shape.width
    max_y = width - candidate.shape.height
    if min(max_x, max_y) < -1e-8:
        return None
    max_x, max_y = max(0, max_x), max(0, max_y)
    target_x = min(max(0, candidate.x), max_x)
    target_y = min(max(0, candidate.y), max_y)
    target = replace(candidate, x=target_x, y=target_y)
    if can_place(target, placements, length, width, gap):
        return target

    xs, ys = {0, max_x}, {0, max_y}
    for other in placements:
        if other.instance_no == candidate.instance_no:
            continue
        edge_x = (other.x - candidate.shape.width - gap, other.x + other.shape.width + gap)
        edge_y = (other.y - candidate.shape.height - gap, other.y + other.shape.height + gap)
        xs.update(x for x in edge_x if 0 <= x <= max_x)
        ys.update(y for y in edge_y if 0 <= y <= max_y)
    positions = {(x, target_y) for x in xs} | {(target_x, y) for y in ys}
    # Combine nearby vertical and horizontal edges to cover corners and narrow gaps.
    near_x = sorted(xs, key=lambda x: (abs(x - target_x), x))[:20]
    near_y = sorted(ys, key=lambda y: (abs(y - target_y), y))[:20]
    positions.update((x, y) for x in near_x for y in near_y)
    for x, y in sorted(positions, key=lambda p: (math.dist(p, (candidate.x, candidate.y)), p)):
        trial = replace(candidate, x=x, y=y)
        if can_place(trial, placements, length, width, gap):
            return trial
    return None


def find_copy_position(piece, kind, placements, length, width, gap):
    number = max((pl.instance_no for pl in placements), default=0) + 1
    candidate = Placement(piece, number, 0, 0, kind)
    w, h = candidate.shape.width, candidate.shape.height
    if placements:
        last = placements[-1]
        sides = [(last.x + last.shape.width + gap, last.y), (last.x - w - gap, last.y),
                 (last.x, last.y + last.shape.height + gap), (last.x, last.y - h - gap)]
    else:
        sides = []
    xs = {0.0, *(pl.x + pl.shape.width + gap for pl in placements)}
    ys = {0.0, *(pl.y + pl.shape.height + gap for pl in placements)}
    from itertools import chain, product
    for x, y in chain(sides, product(sorted(xs), sorted(ys))):
        trial = replace(candidate, x=x, y=y)
        if can_place(trial, placements, length, width, gap):
            return trial
    return None


def rotated_copy(placement):
    if placement.piece.rotation == "Yok":
        return placement
    angle = (placement.angle + int(placement.piece.rotation)) % 360
    candidate = replace(placement, angle=angle)
    return replace(candidate, x=placement.x + (placement.shape.width - candidate.shape.width) / 2,
                   y=placement.y + (placement.shape.height - candidate.shape.height) / 2)


def rotated_group(members):
    steps = [pl.piece.rotation for pl in members]
    if "Yok" in steps:
        raise ValueError("Bu grupta dönüş izni kapalı bir kalıp var.")
    degrees = math.lcm(*(int(step) for step in steps))
    left, bottom, right, top = copy_bounds(members)
    cx, cy = (left + right) / 2, (bottom + top) / 2
    radians = math.radians(degrees)
    cosine, sine = math.cos(radians), math.sin(radians)
    if degrees % 90 == 0:
        cosine, sine = round(cosine), round(sine)
    result = []
    for pl in members:
        points = [(cx + (x - cx) * cosine - (y - cy) * sine,
                   cy + (x - cx) * sine + (y - cy) * cosine) for x, y in pl.contour]
        direction = -1 if pl.kind in {"X", "Y"} else 1
        angle = (pl.angle + direction * degrees) % 360
        if angle not in {allowed % 360 for allowed in ROTATIONS[pl.piece.rotation]}:
            raise ValueError(f"{pl.piece.name}: Grup dönüşü izin verilen açıya uymuyor.")
        result.append(replace(pl, x=min(x for x, _ in points), y=min(y for _, y in points), angle=angle))
    return result


def card_inventory(pieces, included_rows):
    columns = {}
    for row in sorted(included_rows):
        piece = pieces[row]
        for kind, count in zip(PALETTE, piece.counts):
            for copy in range(count):
                columns.setdefault((piece.name, kind), {}).setdefault(copy, []).append((row, copy))
    return [(name, kind, slots) for (name, kind), copies in columns.items() for slots in copies.values()]


def card_group_marks(workspace, links, returned):
    linked_ids = set().union(*links)
    counts = Counter()
    marks = set()
    for pl in sorted(workspace, key=lambda pl: pl.instance_no):
        key = inventory_key(pl.piece, pl.kind)
        if pl.instance_no in linked_ids:
            marks.add((key, counts[key]))
        counts[key] += 1
    for group in returned:
        for pl in group:
            key = inventory_key(pl.piece, pl.kind)
            marks.add((key, counts[key]))
            counts[key] += 1
    return marks


def card_slot(columns, column, line):
    if not 0 <= column < len(columns):
        return None
    _, kind, slots = columns[column]
    if not 0 <= line < len(slots):
        return None
    row, ordinal = slots[line]
    return row, kind, ordinal


def read_reference(path, pieces):
    from xml.etree import ElementTree

    root = ElementTree.parse(path).getroot()
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Prototipten kaydedilmiş bir SVG seçin.")
    width_value = root.get("height", "")
    if not width_value.endswith("mm"):
        raise ValueError("SVG kumaş eni mm cinsinden olmalı.")
    width = float(width_value[:-2])
    if not math.isfinite(width) or width <= 0:
        raise ValueError("SVG kumaş eni geçersiz.")
    by_label = {}
    for piece in pieces:
        key = (piece.name, str(piece.size))
        if key in by_label:
            by_label[key] = None
        else:
            by_label[key] = piece
    rows = []
    for group in root.findall("{*}g"):
        title = group.findtext("{*}title", "")
        polygon = group.find("{*}polygon")
        match = re.fullmatch(r"(.+) / (\S+) · ([SXY])\d+ · (-?\d+)°", title)
        if match is None or polygon is None:
            raise ValueError("SVG içindeki kalıp kimliği veya konturu eksik.")
        name, size, kind, angle_text = match.groups()
        piece = by_label.get((name, size))
        if piece is None:
            raise ValueError(f"{name} / {size}: DXF içinde tek bir eşleşme bulunamadı.")
        points = [tuple(map(float, token.split(","))) for token in polygon.get("points", "").split()]
        if not points or any(len(point) != 2 or not all(map(math.isfinite, point)) for point in points):
            raise ValueError(f"{name}: SVG konturu geçersiz.")
        angle = int(angle_text) % 360
        if angle % 45:
            raise ValueError(f"{name}: SVG açısı desteklenen dönüş adımlarına uymuyor.")
        placement = Placement(piece, len(rows) + 1, min(x for x, _ in points),
                              width - max(y for _, y in points), kind, angle)
        if len(points) != len(placement.contour) or any(
            math.dist(actual, (x, width - y)) > 0.002
            for actual, (x, y) in zip(placement.contour, points)
        ):
            raise ValueError(f"{name}: SVG konturu yüklü DXF ile eşleşmiyor.")
        step = group.get("data-rotation-step")
        if step is not None and (step not in ROTATIONS or angle not in {v % 360 for v in ROTATIONS[step]}):
            raise ValueError(f"{name}: SVG dönüş izni geçersiz.")
        rows.append((placement, step))
    if not rows or len(rows) > 2000:
        raise ValueError("SVG içinde 1–2.000 kalıp olmalı.")
    expected = [placement for placement, _ in rows]
    end = max(pl.x + pl.shape.width for pl in expected)
    if any(not can_place(pl, expected, end, width, 0) for pl in expected):
        raise ValueError("Örnek SVG çakışma veya kumaş sınırı ihlali içeriyor.")
    return width, rows


def example_settings(rows):
    settings = {}
    for placement, step in rows:
        key = (placement.piece.block_name, placement.piece.size)
        counts, angles = settings.setdefault(key, (Counter(), set()))
        counts[placement.kind] += 1
        if step is None:
            angles.add(placement.angle)
        else:
            angles.update(angle % 360 for angle in ROTATIONS[step])
    return {
        key: (*(counts[kind] for kind in PALETTE),
              next(step for step, allowed in ROTATIONS.items() if angles <= {v % 360 for v in allowed}))
        for key, (counts, angles) in settings.items()
    }


def matching_reference(rows, pieces, length, width, gap):
    selected = {(piece.block_name, piece.size): piece for piece in pieces if any(piece.counts)}
    counts = Counter()
    placements = []
    for original, _ in rows:
        key = (original.piece.block_name, original.piece.size)
        piece = selected.get(key)
        if piece is None or original.angle not in {v % 360 for v in ROTATIONS[piece.rotation]}:
            return None
        counts[key, original.kind] += 1
        placements.append(replace(original, piece=piece))
    if any(counts[key, kind] != count for key, piece in selected.items()
           for kind, count in zip(PALETTE, piece.counts)):
        return None
    if not all(can_place(pl, placements, length, width, gap) for pl in placements):
        return None
    return placements


def refine_reference(placements, width, gap, *, locked=frozenset(), preserve_angles=False,
                     deadline=math.inf, stopped=lambda: False, passes=2, steps=96):
    result = list(placements)
    if len(result) > 40:
        return result
    variants = {}
    for pl in placements:
        if pl.instance_no in locked:
            continue
        variants[pl.instance_no] = [
            (shape, list(contour_bands(shape)))
            for angle in ((pl.angle,) if preserve_angles else ROTATIONS[pl.piece.rotation])
            for shape in (replace(pl, x=0, y=0, angle=angle),)
            if shape.shape.height <= width + 1e-8
        ]
    for _ in range(passes):
        changed = False
        order = sorted(range(len(result)), key=lambda index: -(result[index].x + result[index].shape.width))
        for index in order:
            original = result[index]
            if original.instance_no in locked:
                continue
            if stopped() or time.monotonic() >= deadline:
                return result
            others = result[:index] + result[index + 1:]
            fixed_bands = [band for other in others for band in contour_bands(other)]
            best = original
            right = original.x + original.shape.width
            for shape, bands in variants[original.instance_no]:
                height = shape.shape.height
                free_y = max(0.0, width - height)
                positions = {0, free_y, min(original.y, free_y)}
                positions.update(i * free_y / steps for i in range(steps + 1))
                positions.update(y for other in others for y in
                                 (other.y + other.shape.height + gap, other.y - height - gap)
                                 if 0 <= y <= free_y)
                for y in sorted(positions):
                    if stopped() or time.monotonic() >= deadline:
                        return result
                    x = first_clear_x(bands, fixed_bands, y, gap)
                    end = x + shape.shape.width
                    if end >= right - 1e-7:
                        continue
                    candidate = replace(shape, x=x, y=y)
                    if can_place(candidate, others, right, width, gap):
                        best, right = candidate, end
            if best is not original:
                result[index] = best
                changed = True
        if not changed:
            break
    return result


def layout_from_placements(name, placements, width):
    extent = max(pl.x + pl.shape.width for pl in placements)
    area = sum(pl.piece.area for pl in placements)
    return Layout(name, placements, width, extent, area, area / (extent * width), find_collisions(placements))


class SearchControl:
    def __init__(self, seconds):
        self.started = time.monotonic()
        self.deadline = self.started + seconds
        self.stop = Event()
        self.attempts = 0
        self.best = None

    def remaining(self):
        return max(0.0, self.deadline - time.monotonic())

    def publish(self, layout, links=()):
        if layout is None or layout.collisions:
            return
        previous = self.best[0] if self.best else None
        if (previous is None or layout.used_length < previous.used_length - 1e-8
                or layout.utilization > previous.utilization + 1e-10):
            self.best = layout, tuple(links)


def duration_from_minutes(raw):
    if not re.fullmatch(r"[0-9]+", raw.strip()):
        raise ValueError("Yerleştirme süresi 1–60 dakika arasında bir tam sayı olmalı.")
    minutes = int(raw)
    if not 1 <= minutes <= 60:
        raise ValueError("Yerleştirme süresi 1–60 dakika arasında olmalı.")
    return minutes * 60


def search_independent(placements, length, width, gap, seconds, incumbent=None,
                       locked=frozenset(), preserve_angles=False, control=None, on_best=None):
    """Search copy order and contour contact levels, retaining only valid improvements."""
    if len(placements) > INDEPENDENT_COPY_LIMIT or seconds <= 0:
        return incumbent
    deadline = min(time.monotonic() + seconds, control.deadline if control else math.inf)
    stopped = control.stop.is_set if control else lambda: False
    rng = random.Random(902)
    fixed = [pl for pl in placements if pl.instance_no in locked]
    fixed_right = max((pl.x + pl.shape.width for pl in fixed), default=0)
    fixed_bands = [band for pl in fixed for band in contour_bands(pl)]
    variants = []
    min_length = max(fixed_right, sum(pl.piece.area for pl in placements) / width)
    for original in placements:
        if stopped() or time.monotonic() >= deadline:
            return incumbent
        if original.instance_no in locked:
            continue
        options = []
        angles = (original.angle,) if preserve_angles else ROTATIONS[original.piece.rotation]
        for angle in angles:
            shape = replace(original, x=0, y=0, angle=angle)
            if shape.shape.height <= width + 1e-8:
                options.append((shape, list(contour_bands(shape))))
        if not options:
            return incumbent
        variants.append(options)
        min_length = max(min_length, min(pl.shape.width for pl, _ in options))
    if not variants:
        return incumbent

    large = len(placements) > 60
    dense = len(placements) > 140
    grid_steps = 5 if dense else 12 if large else 24
    contact_limit = 9 if dense else 25
    attempt = 0
    while time.monotonic() < deadline and not stopped():
        if incumbent is not None and not incumbent.collisions and incumbent.used_length <= min_length + 1e-7:
            return incumbent
        if control:
            control.attempts += 1
        limit = incumbent.used_length if incumbent is not None else length + 1e-7

        def priority(options):
            shape = options[0][0]
            weight = (shape.piece.area, shape.shape.width ** 2, shape.shape.height ** 2)[attempt % 3]
            spread = 1.5 if attempt < 24 else (1.18, 1.8, 2.3)[(attempt // 8) % 3]
            return -weight * (rng.uniform(.65, spread) if attempt >= 6 else 1)

        placed = list(fixed)
        bands = list(fixed_bands)
        right = fixed_right
        for options in sorted(variants, key=priority):
            best = None
            for shape, profile in options:
                free_y = max(0, width - shape.shape.height)
                height = shape.shape.height
                positions = {i * free_y / grid_steps for i in range(grid_steps + 1)}
                for other in placed:
                    bottom, top = other.y, other.y + other.shape.height
                    positions.update(y for y in (bottom, top + gap, bottom - height - gap, top - height)
                                     if 0 <= y <= free_y)
                    if attempt >= 12 and not large:
                        vertices = other.contour[::max(1, len(other.contour) // 5)]
                        positions.update(y for _, edge in vertices
                                         for y in (edge + gap, edge - height - gap)
                                         if 0 <= y <= free_y)
                if large and len(positions) > contact_limit:
                    levels = sorted(positions)
                    positions = {levels[i * (len(levels) - 1) // (contact_limit - 1)]
                                 for i in range(contact_limit)}
                for y in sorted(positions):
                    if time.monotonic() >= deadline or stopped():
                        return incumbent
                    x = first_clear_x(profile, bands, y, gap)
                    end = x + shape.shape.width
                    if attempt < 24 or attempt % 3 == 0:
                        score = (end, y if attempt % 2 == 0 else -y)
                    else:
                        score = (max(right, end), abs(y - free_y * ((attempt % 7) / 6)), end)
                    if end < limit - 1e-8 and (best is None or score < best[0]):
                        best = score, shape, x, y, profile
            if best is None:
                break
            _, shape, x, y, profile = best
            placed.append(replace(shape, x=x, y=y))
            bands.extend((left + x, edge + x, bottom + y, top + y)
                         for left, edge, bottom, top in profile)
            right = max(right, x + shape.shape.width)
        else:
            if right < limit - 1e-8 and all(can_place(pl, placed, length, width, gap) for pl in placed):
                incumbent = layout_from_placements("Kontur araması", placed, width)
                if on_best:
                    on_best(incumbent)
        attempt += 1
        if incumbent is not None and not incumbent.collisions and len(placements) <= 40 and attempt % 9 == 0:
            refined = refine_reference(incumbent.placements, width, gap, locked=locked,
                                       preserve_angles=preserve_angles, deadline=deadline,
                                       stopped=stopped, passes=1, steps=36)
            end = max(pl.x + pl.shape.width for pl in refined)
            if end < incumbent.used_length - 1e-7 and all(
                can_place(pl, refined, length, width, gap) for pl in refined
            ):
                incumbent = layout_from_placements("Kontur sıkıştırma", refined, width)
                if on_best:
                    on_best(incumbent)
    return incumbent


def create_benchmarked_layout(pieces, length, width, gap, reference=None, search_seconds=0, control=None,
                              on_best=None):
    pieces, count = validate_job(pieces, width, gap)
    matched = None
    if reference is not None and abs(reference[0] - width) <= 1e-8:
        matched = matching_reference(reference[1], pieces, length, width, gap)
    candidates = []
    if matched:
        refined = refine_reference(matched, width, gap,
                                   deadline=control.deadline if control else math.inf,
                                   stopped=control.stop.is_set if control else lambda: False)
        candidates.append(layout_from_placements("Örnekten iyileştirildi", refined, width))
    try:
        automatic = create_layout(pieces, width, gap)
    except ValueError:
        if not candidates and not (0 < search_seconds and count <= INDEPENDENT_COPY_LIMIT):
            raise
    else:
        if not automatic.collisions and all(
            can_place(pl, automatic.placements, length, width, gap) for pl in automatic.placements
        ):
            candidates.append(automatic)
    best = min(candidates, key=lambda layout: layout.used_length, default=None)
    if best is not None and on_best:
        on_best(best)
    if search_seconds > 0 and count <= INDEPENDENT_COPY_LIMIT:
        copies = []
        for piece in pieces:
            for kind, quantity in zip(PALETTE, piece.counts):
                for _ in range(quantity):
                    copies.append(Placement(piece, len(copies) + 1, 0, 0, kind))
        best = search_independent(copies, length, width, gap, search_seconds,
                                  incumbent=best, control=control, on_best=on_best)
    if best is None:
        raise ValueError("Kumaş boyu içinde çakışmasız bir pastal bulunamadı.")
    return best, bool(matched)


def create_grouped_layout(pieces, length, width, gap, reference=None, search_seconds=0, control=None,
                          on_best=None):
    if not any(piece.size_group or piece.part_group for piece in pieces):
        return create_benchmarked_layout(pieces, length, width, gap, reference,
                                         search_seconds, control, on_best)
    size_blocks = {}
    for piece in pieces:
        part_blocks = size_blocks.setdefault(piece.size_group, {})
        part_blocks.setdefault(piece.part_group, []).append(piece)
    blocks = [block for part_blocks in size_blocks.values() for block in part_blocks.values()]
    results = [None] * len(blocks)

    def combined():
        if any(layout is None for layout in results):
            return None
        offset = 0.0
        placements = []
        for layout in results:
            start = len(placements)
            placements.extend(replace(pl, x=pl.x + offset, instance_no=start + index)
                              for index, pl in enumerate(layout.placements, 1))
            offset += layout.used_length + gap
        if offset - gap <= length + 1e-8:
            return layout_from_placements("Gruplu yerleşim", placements, width)
        return None

    if on_best:
        for index, block in enumerate(blocks):
            try:
                results[index], _ = create_benchmarked_layout(block, length, width, gap)
            except ValueError:
                pass
        initial = combined()
        if initial:
            on_best(initial)
    for index, block in enumerate(blocks):
        budget = control.remaining() / (len(blocks) - index) if control else search_seconds / len(blocks)

        def publish_block(candidate):
            results[index] = candidate
            overall = combined()
            if overall and on_best:
                on_best(overall)

        if budget <= 0 and results[index] is not None:
            continue
        results[index], _ = create_benchmarked_layout(block, length, width, gap, search_seconds=budget,
                                                      control=control, on_best=publish_block if on_best else None)
    final = combined()
    if final is None:
        raise ValueError("Grup blokları seçilen kumaş boyuna sığmıyor.")
    return final, False


def size_colors(placements, known_sizes=()):
    sizes = sorted({str(pl.piece.size) for pl in placements} | {str(size) for size in known_sizes})
    return {
        size: "#%02x%02x%02x" % tuple(round(channel * 255) for channel in
                                     colorsys.hls_to_rgb(index * 0.61803398875 % 1, 0.80, 0.62))
        for index, size in enumerate(sizes)
    }


def size_dividers(placements):
    spans = {}
    for pl in placements:
        label = pl.piece.size_group or str(pl.piece.size)
        left, right = spans.get(label, (math.inf, -math.inf))
        spans[label] = min(left, pl.x), max(right, pl.x + pl.shape.width)
    ordered = sorted(spans.values())
    boundary = -math.inf
    result = []
    for left, right in ordered:
        if boundary != -math.inf and left >= boundary - 1e-8:
            result.append((left + boundary) / 2)
        boundary = max(boundary, right)
    return result


def translate_copies(placements, dx, dy):
    return [replace(pl, x=pl.x + dx, y=pl.y + dy) for pl in placements]


def copy_bounds(placements):
    left = min(pl.x for pl in placements)
    bottom = min(pl.y for pl in placements)
    right = max(pl.x + pl.shape.width for pl in placements)
    top = max(pl.y + pl.shape.height for pl in placements)
    return left, bottom, right, top


def group_proxy(members, number):
    left, bottom, right, top = copy_bounds(members)
    w, h = right - left, top - bottom
    source = members[0].piece
    piece = replace(source, block_name=f"Grup-{number}", name=f"Grup {number}",
                    vertices=[(0, 0), (w, 0), (w, h), (0, h)], grainline=((0, 0), (w, 0)),
                    normal=1, mirror_x=0, mirror_y=0, rotation="Yok",
                    part_group=next((p.piece.part_group for p in members if p.piece.part_group), ""),
                    size_group=next((p.piece.size_group for p in members if p.piece.size_group), ""))
    return Placement(piece, number, left, bottom, "S")


def snap_group(members, others, dx, dy, length, width, gap):
    target = translate_copies(members, dx, dy)
    if all(can_place(pl, others, length, width, gap) for pl in target):
        return target
    original = group_proxy(members, -1)
    moved = replace(original, x=original.x + dx, y=original.y + dy)
    fitted = snap_drop(moved, others, length, width, gap)
    if fitted is None:
        return None
    return translate_copies(members, fitted.x - original.x, fitted.y - original.y)


def compound_search(placements, links, length, width, gap, seconds,
                    locked=frozenset(), preserve_angles=True, rebuild=False, control=None, on_best=None):
    by_id = {pl.instance_no: pl for pl in placements}
    linked_ids = set().union(*links)
    records = {}
    proxies = []
    proxy_locks = set()
    for ids in [*links, *(frozenset({number}) for number in by_id if number not in linked_ids)]:
        members = [by_id[number] for number in sorted(ids)]
        number = min(ids)
        if len(members) > 1:
            proxy = group_proxy(members, number)
        elif rebuild:
            member = members[0]
            points = [(x - member.x, y - member.y) for x, y in member.contour]
            proxy = Placement(replace(member.piece, vertices=points, grainline=((0, 0), (1, 0)),
                                      normal=1, mirror_x=0, mirror_y=0),
                              number, member.x, member.y, "S")
        else:
            proxy = members[0]
        proxies.append(proxy)
        records[id(proxy.piece)] = members, proxy
        if ids & locked:
            proxy_locks.add(number)

    def expand(layout):
        result = []
        for placed in layout.placements:
            if not rebuild and placed.instance_no not in linked_ids:
                result.append(placed)
                continue
            members, initial = records[id(placed.piece)]
            if len(members) > 1:
                result.extend(translate_copies(members, placed.x - initial.x, placed.y - initial.y))
            else:
                member = members[0]
                direction = -1 if member.kind in {"X", "Y"} else 1
                result.append(replace(member, x=placed.x, y=placed.y,
                                      angle=(member.angle + direction * placed.angle) % 360))
        if all(can_place(pl, result, length, width, gap) for pl in result):
            return layout_from_placements("Bağlı gruplar", result, width)
        return None

    def publish_proxy(layout):
        valid = expand(layout)
        if valid is not None:
            on_best(valid)

    callback = publish_proxy if on_best else None
    if rebuild:
        layout, _ = create_grouped_layout([p.piece for p in proxies], length, width, gap,
                                          search_seconds=seconds, control=control, on_best=callback)
    else:
        initial = layout_from_placements("Mevcut gruplar", proxies, width)
        if callback:
            callback(initial)
        layout = search_independent(proxies, length, width, gap, seconds, initial, proxy_locks,
                                    preserve_angles, control, callback)
    result = expand(layout)
    if result is None:
        raise ValueError("Bağlı parçalarla kumaş sınırlarına uyan yerleşim bulunamadı.")
    return result


def inventory_key(piece, kind):
    return piece.block_name, piece.size, kind


def rebuild_inventory(pieces, groups):
    available = {inventory_key(piece, kind): [piece, count] for piece in pieces
                 for kind, count in zip(PALETTE, piece.counts) if count}
    copies = []
    links = []
    for members in groups:
        ids = set()
        for member in members:
            key = inventory_key(member.piece, member.kind)
            if key not in available or not available[key][1]:
                raise ValueError("Bağlı grubun adetleri seçili kalıplara uymuyor. Önce grubu kaldırın.")
            piece = available[key][0]
            allowed = {angle % 360 for angle in ROTATIONS[piece.rotation]}
            if member.angle % 360 not in allowed:
                raise ValueError("Bağlı grubun mevcut açıları yeni dönüş izinlerine uymuyor.")
            available[key][1] -= 1
            number = len(copies) + 1
            copies.append(replace(member, instance_no=number, piece=piece))
            ids.add(number)
        links.append(frozenset(ids))
    for (_, _, kind), (piece, amount) in available.items():
        for _ in range(amount):
            copies.append(Placement(piece, len(copies) + 1, 0, 0, kind))
    return copies, links


def small_copy_ids(placements):
    names = ("ON", "ARKA", "KOL", "ROBA", "SAG", "SOL")
    parts = [(pl, re.split(r"[^A-Z0-9]+", pl.piece.name.upper().translate(
        str.maketrans("ÖÜŞĞÇİ", "OUSGCI")))) for pl in placements]
    primary = [pl for pl, tokens in parts
               if any(token.startswith(names) and not token.startswith("ONLUK") for token in tokens)]
    if not primary:
        return None
    main_ids = {pl.instance_no for pl in primary}
    limit = min(pl.piece.area for pl in primary)
    return {pl.instance_no for pl in placements
            if pl.instance_no not in main_ids and pl.piece.area < limit - 1e-8}


class MarkerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1380x900")
        self.root.minsize(1120, 720)
        self.base_dir = Path(__file__).resolve().parent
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

    def load_sources(self, show_errors=False):
        try:
            pieces, labels, diagnostics = parse_dxf(self.dxf_path)
            pieces = [unfold_piece(piece) for piece in pieces]
            rul = parse_rul(self.rul_path)
            if not pieces or any(piece.size != rul.sample_size for piece in pieces):
                raise ParseError("DXF parça bedenleri RUL numune bedeniyle uyuşmuyor.")
            if labels != set(rul.rules):
                raise ParseError("DXF etiketleri ile RUL kural numaraları uyuşmuyor.")
            key = lambda piece: (piece.block_name, piece.name, piece.size)
            same_source = self.dxf_path == getattr(self, "loaded_dxf_path", None)
            previous = {key(piece): (*piece.counts, piece.rotation) for piece in self.pieces} if same_source else {}
            picked = {key(self.pieces[row]) for row in self.included_rows} if same_source else set()
            for piece in pieces:
                piece.normal, piece.mirror_x, piece.mirror_y, piece.rotation = previous.get(
                    key(piece), (1, 0, 0, "Yok"))
            self.loaded_dxf_path = self.dxf_path
            self.pieces, self.dxf_labels, self.dxf_diagnostics = pieces, labels, diagnostics
            self.included_rows = {row for row, piece in enumerate(pieces) if key(piece) in picked}
            self.rul = rul
            self.dpe_jobs = {}
            self.dpe_recipe = None
            self.reference = None
            self.reference_status.config(text="")
            self.clear_layouts()
            self.draw_cards()
            self.update_validation()
            self.file_status.config(text=f"DXF: {self.dxf_path.name}  |  RUL: {self.rul_path.name}")
        except Exception as exc:
            if not self.pieces:
                self.file_status.config(text="Dosya yükleme hatası")
            if show_errors:
                messagebox.showerror("Dosya okuma hatası", str(exc))

    def open_piece_picker(self):
        if self.dpe_jobs:
            self.open_dpe_job_editor()
            return
        if not self.pieces:
            messagebox.showwarning("Kalıp dosyası eksik", "Önce DXF/RUL veya Assyst DPE yükleyin.")
            return
        self.draft = [replace(piece) for piece in self.pieces]
        self.draft_rows = set(self.included_rows)
        self.finish_cell = None
        dialog = tk.Toplevel(self.root)
        self.picker = dialog
        dialog.title("Pastala alınacak kalıpları seç")
        dialog.transient(self.root)
        dialog.geometry("680x530")
        dialog.minsize(620, 400)
        dialog.protocol("WM_DELETE_WINDOW", self.close_picker)
        dialog.bind("<Escape>", lambda _event: self.close_picker())
        content = ttk.Frame(dialog, padding=12)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="Kullan kutusunu işaretleyin. S, X, Y ve dönüş hücrelerini çift tıklayarak düzenleyin.").pack(anchor="w")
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
            self.piece_tree.heading(key, text=label)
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
        ttk.Button(bulk, text="İşareti kaldır", command=lambda: self.mark_rows(False)).pack(side="left", padx=4)
        self.bulk_field = ttk.Combobox(bulk, values=tuple(EDITABLE_FIELDS), state="readonly", width=12)
        self.bulk_field.set("Dönüş adımı")
        self.bulk_field.pack(side="left", padx=(10, 0))
        self.bulk_value = ttk.Combobox(bulk, width=6)
        self.bulk_value.pack(side="left", padx=4)
        self.bulk_field.bind("<<ComboboxSelected>>", self.update_bulk_value)
        self.update_bulk_value()
        ttk.Button(bulk, text="Seçililere uygula", command=self.apply_bulk_edit).pack(side="left")

        footer = ttk.Frame(content)
        footer.pack(fill="x")
        ttk.Label(footer, text="Ctrl+A tüm satırları seçer.").pack(side="left")
        ttk.Button(footer, text="Seçimi uygula", command=self.confirm_picker).pack(side="right")
        ttk.Button(footer, text="Vazgeç", command=self.close_picker).pack(side="right", padx=4)
        dialog.grab_set()
        self.piece_tree.focus_set()

    def open_dpe_job_editor(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Assyst DPE · Pastal ayarları")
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
        ttk.Label(selector, text="Yön tuşları ile tablolarda gezinin.").pack(side="left")
        editor = ttk.Frame(main)
        editor.pack(fill="both", expand=True, pady=8)
        panels = {}
        totals = ttk.Label(main)
        totals.pack(anchor="w")

        def table(parent, headings):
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

        def bind_table_arrows(tables):
            for column_table, (cells, canvas) in enumerate(tables):
                for (row, col), widget in cells.items():
                    for key, (dr, dc) in {"Up": (-1, 0), "Down": (1, 0),
                                          "Left": (0, -1), "Right": (0, 1)}.items():
                        def move(_event, t=column_table, r=row, c=col, dy=dr, dx=dc):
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

        def show_style(_event=None):
            selected = style.get()
            for panel, _, _ in panels.values():
                panel.pack_forget()
            if selected not in panels:
                job = self.dpe_jobs[selected]
                panel = ttk.Frame(editor)
                parts, part_canvas = table(panel, ("Kalıp", "S", "X", "Y", "Dönüş"))
                sizes, size_canvas = table(panel, ("Beden kodu", "Asorti", "Beden grubu"))
                part_values = {}
                size_values = {}
                part_cells, size_cells = {}, {}
                saved = self.dpe_recipe if self.dpe_recipe and self.dpe_recipe[0] == selected else None
                for row, part in enumerate(job.parts, 1):
                    defaults = saved[1][part.name][:4] if saved else (*part.counts, "Yok")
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

        def count(var):
            value = var.get().strip()
            if not re.fullmatch(r"[0-9]{1,4}", value) or int(value) > 2000:
                raise ValueError("Adet ve asorti için 0–2000 arasında tam sayı girin.")
            return int(value)

        def read_inputs():
            _, part_values, size_values = panels[style.get()]
            parts = {name: (*(count(var) for var in values[:3]), values[3].get(), "")
                     for name, values in part_values.items()}
            sizes = {size: (count(values[0]), values[1].get().strip()) for size, values in size_values.items()}
            return parts, sizes

        def refresh_totals(*_args):
            try:
                parts, sizes = read_inputs()
            except ValueError:
                totals.config(text="Adet ve asorti alanlarını kontrol edin.")
                return
            per_set = sum(sum(values[:3]) for values in parts.values())
            sets = sum(ratio for ratio, _ in sizes.values())
            totals.config(text=f"Bir beden seti: {per_set} parça   ·   Asorti toplamı: {sets}   ·   Pastala alınacak: {per_set * sets}")

        def apply():
            selected = style.get()
            job = self.dpe_jobs[selected]
            try:
                parts, sizes = read_inputs()
                pieces = build_style_pieces(job, parts, sizes)
            except ValueError as exc:
                messagebox.showwarning("DPE pastal ayarları", str(exc), parent=dialog)
                return
            previous_style = self.dpe_recipe[0] if self.dpe_recipe else None
            if not self.workspace and previous_style != selected:
                self.width_var.set(f"{job.width:g}")
                self.accepted_fabric = tuple(field.get() for field in self.fabric_fields)
            self.pieces = pieces
            self.included_rows = set(range(len(pieces)))
            self.dpe_recipe = selected, parts, sizes
            self.reference = None
            self.reference_status.config(text=f"Stil: {selected} · {sum(sum(p.counts) for p in pieces)} parça")
            dialog.destroy()
            self.draw_cards()
            self.draw_workspace()

        footer = ttk.Frame(main)
        footer.pack(fill="x", pady=(8, 0))
        ttk.Label(footer, text="Asorti 0 bedeni dışarıda bırakır. Parça gruplarını pastal önizlemesinde kurun.").pack(side="left")
        ttk.Button(footer, text="Uygula", command=apply).pack(side="right")
        ttk.Button(footer, text="Vazgeç", command=dialog.destroy).pack(side="right", padx=6)
        style.set(self.dpe_recipe[0] if self.dpe_recipe else next(iter(self.dpe_jobs)))
        style.bind("<<ComboboxSelected>>", show_style)
        show_style()

    def pick_mark(self, row):
        return "✓" if row in self.draft_rows else "□"

    def toggle_pick(self, event):
        row = self.piece_tree.identify_row(event.y)
        if row and self.piece_tree.identify_column(event.x) == "#1":
            if self.validate_open_cell():
                self.set_pick(row, int(row) not in self.draft_rows)
            self.piece_tree.focus_set()
            return "break"

    def set_pick(self, row, enabled):
        if enabled:
            self.draft_rows.add(int(row))
        else:
            self.draft_rows.discard(int(row))
        self.piece_tree.set(row, "pick", self.pick_mark(int(row)))

    def mark_rows(self, enabled):
        if self.validate_open_cell():
            for row in self.piece_tree.selection():
                self.set_pick(row, enabled)

    def validate_open_cell(self):
        return self.finish_cell is None or self.finish_cell()

    def close_picker(self):
        self.finish_cell = None
        self.picker.destroy()

    def confirm_picker(self):
        if not self.validate_open_cell():
            return
        self.pieces = self.draft
        self.included_rows = self.draft_rows
        self.close_picker()
        self.draw_cards()

    def draw_cards(self):
        self.card_header.delete("all")
        self.card_canvas.delete("all")
        self.card_items = []
        self.card_columns = card_inventory(self.pieces, self.included_rows)
        if not self.card_columns:
            self.card_panel.pack_forget()
            self.gallery_title.config(text="Kalıp seçilmedi. Başlamak için Kalıpları seç… düğmesini kullanın.")
            return
        self.gallery_title.config(text="Kalıp kartları · Beden satırına çift tıklayarak pastala ekleyin.")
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

    def sync_card_header(self, scrollbar, first, last):
        scrollbar.set(first, last)
        self.card_header.xview_moveto(first)

    def placed_card_counts(self):
        return Counter(inventory_key(pl.piece, pl.kind) for pl in self.workspace)

    def refresh_card_inventory(self):
        if not self.card_items:
            return
        placed = self.placed_card_counts()
        marks = card_group_marks(self.workspace, self.links, self.returned_groups)
        for key, ordinal, color, dot, label, detail, rotation, size in self.card_items:
            used = ordinal < placed[key]
            self.card_canvas.itemconfigure(dot, fill="#cbd3db" if used else color)
            self.card_canvas.itemconfigure(label, text=size + ("*" if (key, ordinal) in marks else ""),
                                           fill="#627183" if used else "#243447")
            self.card_canvas.itemconfigure(detail, text="✓" if used else "" if rotation == "Yok" else f"{rotation}°")

    def open_card_slot(self, event):
        column = int(self.card_canvas.canvasx(event.x) // CARD_WIDTH)
        line = int(self.card_canvas.canvasy(event.y) // CARD_ROW)
        slot = card_slot(self.card_columns, column, line)
        if slot:
            row, kind, ordinal = slot
            if ordinal >= self.placed_card_counts()[inventory_key(self.pieces[row], kind)]:
                self.show_copy(row, kind)

    def open_card_heading(self, event):
        column = int(self.card_header.canvasx(event.x) // CARD_WIDTH)
        if not 0 <= column < len(self.card_columns):
            return
        _, kind, slots = self.card_columns[column]
        placed = self.placed_card_counts()
        for row, ordinal in slots:
            if ordinal >= placed[inventory_key(self.pieces[row], kind)]:
                self.show_copy(row, kind)
                break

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

    def select_all_pieces(self, _event=None):
        self.piece_tree.selection_set(self.piece_tree.get_children())
        return "break"

    def update_bulk_value(self, _event=None):
        rotation = self.bulk_field.get() == "Dönüş adımı"
        self.bulk_value.configure(state="readonly" if rotation else "normal",
                                  values=tuple(ROTATIONS) if rotation else ())
        self.bulk_value.set("Yok" if rotation else "")

    def apply_bulk_edit(self):
        if not self.validate_open_cell():
            return
        selected = self.piece_tree.selection()
        if not selected:
            messagebox.showwarning("Kalıp seçilmedi", "Toplu düzenleme için kalıp satırı seçin.")
            return
        self.apply_piece_value(selected, EDITABLE_FIELDS[self.bulk_field.get()], self.bulk_value.get())

    def apply_piece_value(self, rows, field, value):
        if field == "rotation":
            if value not in ROTATIONS:
                messagebox.showwarning("Geçersiz dönüş", "Listeden bir dönüş adımı seçin.", parent=self.picker)
                return False
        else:
            try:
                value = int(value)
                if value < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Geçersiz adet", "S, X ve Y için sıfır veya pozitif tam sayı girin.",
                                       parent=self.picker)
                return False
        for row in rows:
            piece = self.draft[int(row)]
            setattr(piece, field, value)
            self.piece_tree.set(row, field, value)
        return True

    def edit_piece_quantity(self, event):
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

        def cancel(_event=None):
            self.finish_cell = None
            entry.unbind("<FocusOut>")
            entry.destroy()
            return "break"

        def commit():
            value = entry.get().strip()
            cancel()
            return self.apply_piece_value((item,), field, value)

        def commit_event(_event=None):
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

    def draw_card_outline(self, piece, kind, area):
        x1, y1, x2, y2 = area
        scale = min((x2 - x1) / piece.width, (y2 - y1) / piece.height)
        offset_x = (x1 + x2 - piece.width * scale) / 2
        offset_y = (y1 + y2 + piece.height * scale) / 2
        copy = Placement(piece, 1, 0, 0, kind)

        def screen(point):
            x, y = point
            return offset_x + x * scale, offset_y - y * scale

        points = [coord for point in copy.contour for coord in screen(point)]
        self.card_header.create_polygon(points, fill="#fff", outline="#293647")

    def draw_placement(self, canvas, placement, screen, scale, tags=(), color=None, selected=False):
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

    def choose_sources(self):
        dxf = filedialog.askopenfilename(title="Assyst DXF dosyasını seç", filetypes=[("DXF", "*.dxf *.DXF")])
        if not dxf:
            return
        rul = filedialog.askopenfilename(title="Eşleşen RUL dosyasını seç", initialdir=str(Path(dxf).parent),
                                         filetypes=[("RUL", "*.rul *.RUL")])
        if not rul:
            return
        previous_paths = self.dxf_path, self.rul_path
        previous_pieces = self.pieces
        self.dxf_path, self.rul_path = Path(dxf), Path(rul)
        self.load_sources(show_errors=True)
        if self.pieces is previous_pieces:
            self.dxf_path, self.rul_path = previous_paths

    def choose_dpe(self):
        path = filedialog.askopenfilename(title="Assyst DPE arşivini seç",
                                          initialdir=str(self.base_dir / "sample_data"),
                                          filetypes=[("Assyst DPE", "*.dpe *.DPE")], parent=self.root)
        if not path:
            return
        source = Path(path)
        try:
            jobs = load_dpe_style_jobs(source)
        except (OSError, ParseError) as exc:
            try:
                marker = read_dpe_marker(source)
            except (OSError, ParseError):
                messagebox.showerror("DPE okunamadı", str(exc), parent=self.root)
                return
            jobs = {}
        else:
            marker = None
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
        self.reference = reference
        if not self.included_rows:
            for index, piece in enumerate(self.pieces):
                key = (piece.block_name, piece.size)
                if key in settings:
                    piece.normal, piece.mirror_x, piece.mirror_y, piece.rotation = settings[key]
                    self.included_rows.add(index)
            self.draw_cards()
        self.reference_status.config(text=f"Örnek: {Path(path).name} · {len(rows)} kalıp · {width:g} mm en")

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
        minutes, remainder = divmod(seconds, 60)
        return f"{minutes:02d}:{remainder:02d}"

    def draw_workspace(self):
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

        def screen(point):
            return self.workspace_point(point, width)

        if not placements:
            self.layout_stat_labels[0].config(
                text=f"Yakınlaştırma %{self.zoom * 100:.0f} · Eklemek için kalıp kartına çift tıklayın.")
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
        canvas.create_text(*screen((extent, width + 14 / scale)), text="Bitiş", fill="#a83e26",
                           anchor="e", font=("Segoe UI", 9, "bold"))
        if not self.search_preview:
            self.draw_drag_preview()
        total_area = sum(pl.piece.area for pl in placements)
        used = total_area / (width * extent)
        status = (f"{len(placements)} kalıp · Kullanılan boy {extent / 1000:.3f} / {length / 1000:g} m"
                  f" · Kullanım %{used * 100:.1f} · Yakınlaştırma %{self.zoom * 100:.0f}")
        if extent > length + 1e-8 or high > width + 1e-8:
            status += " · Kumaş sınırı aşıldı"
        self.layout_stat_labels[0].config(text=status)

    def workspace_point(self, point, width):
        x, y = point
        return 28 + x * self.workspace_scale, 44 + (width - y) * self.workspace_scale

    def workspace_colors(self):
        return size_colors(self.workspace, (self.pieces[row].size for row in self.included_rows))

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

    def resize_canvas(self, index):
        self.draw_workspace()


def save_svg(layout, path, gap=None, colors=None, links=()):
    from xml.etree.ElementTree import Element, SubElement, ElementTree

    length, width = layout.used_length, layout.fabric_width
    svg = Element("svg", xmlns="http://www.w3.org/2000/svg", width=f"{length}mm",
                  height=f"{width}mm", viewBox=f"0 0 {length} {width}")
    if gap is not None:
        svg.set("data-gap-mm", str(gap))
    SubElement(svg, "rect", width=str(length), height=str(width), fill="#fffdf5")
    colors = colors or size_colors(layout.placements)
    groups = {number: index for index, link in enumerate(links, 1) for number in link}
    for pl in layout.placements:
        group = SubElement(svg, "g", id=f"{pl.kind}{pl.instance_no}",
                           attrib={"data-rotation-step": pl.piece.rotation})
        if pl.piece.part_group:
            group.set("data-part-group", pl.piece.part_group)
        if pl.piece.size_group:
            group.set("data-size-group", pl.piece.size_group)
        if pl.instance_no in groups:
            group.set("data-link-group", str(groups[pl.instance_no]))
        SubElement(group, "title").text = placement_label(pl)
        points = " ".join(f"{x:.6f},{width - y:.6f}" for x, y in pl.contour)
        SubElement(group, "polygon", points=points, fill=colors[str(pl.piece.size)], stroke="#324a5e")
        piece = pl.piece
        paths = (*piece.guides, *piece.inner_paths, *((piece.grainline,) if piece.grainline else ()))
        for segment in paths:
            path_points = " ".join(f"{x:.6f},{width-y:.6f}" for x, y in map(pl.transform, segment))
            SubElement(group, "polyline", points=path_points, fill="none", stroke="#234f42")
        for point in piece.drill_points:
            x, y = pl.transform(point)
            SubElement(group, "circle", cx=str(x), cy=str(width - y), r="1",
                       fill="none", stroke="#893d24", **{"stroke-width": "0.2"})
        for content, point, height, angle in piece.markings:
            x, y = pl.transform(point)
            y = width - y
            SubElement(group, "text", x=str(x), y=str(y), fill="#203447",
                       transform=f"rotate({-ink_angle(pl, point, angle)} {x} {y})",
                       **{"font-size": str(height)}).text = content
    for x in size_dividers(layout.placements):
        SubElement(svg, "line", id=f"size-divider-{x:g}", x1=str(x), x2=str(x), y1="0",
                   y2=str(width), stroke="#52677c", **{"stroke-dasharray": "4 3"})
    SubElement(svg, "line", id="marker-end", x1=str(length), x2=str(length), y1="0",
               y2=str(width), stroke="#a83e26", **{"stroke-width": "2"})
    ElementTree(svg).write(path, encoding="utf-8", xml_declaration=True)


def run_self_check(dxf_path: Path, rul_path: Path, plt_path: Path) -> dict:
    pieces, labels, diag = parse_dxf(dxf_path)
    rul = parse_rul(rul_path)
    plt = parse_plt_summary(plt_path)
    expected_ids = set(rul.rules)
    sample_idx = rul.sizes.index(rul.sample_size)
    sample_zero = all(abs(v[2 * sample_idx]) < 1e-8 and abs(v[2 * sample_idx + 1]) < 1e-8 for v in rul.rules.values())
    pieces = [unfold_piece(piece) for piece in pieces]
    pieces[0].normal, pieces[0].mirror_x, pieces[0].mirror_y = 2, 2, 2
    pieces[0].rotation = "90"
    layout = create_layout(pieces, 1500.0, 5.0)
    return {
        "pieces": len(pieces),
        "dxf_blocks": diag["block_count"],
        "layer1_closed": diag["closed_layer1_contours"],
        "outer_vertices": diag["all_vertices"],
        "mapped_outer_vertices": diag["mapped_outer_vertices"],
        "unmapped_outer_vertices": diag["unmapped_outer_vertices"],
        "rul_rules": len(rul.rules),
        "rul_sizes": rul.sizes,
        "sample_size": rul.sample_size,
        "rul_dxf_ids_match": expected_ids == labels,
        "sample_deltas_zero": sample_zero,
        "plt_bytes": plt["bytes"],
        "plt_points": plt["points"],
        "layout_pieces": len(layout.placements),
        "rotation_counts": dict(Counter(pl.angle for pl in layout.placements)),
        "layout_counts": dict(Counter(pl.kind for pl in layout.placements)),
        "layout_length_mm": layout.used_length,
        "layout_collisions": len(layout.collisions),
    }


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--dpe-style":
        if len(sys.argv) != 3:
            raise SystemExit('Kullanım: run_windows.bat --dpe-style "dosya.dpe"')
        for style, parts in read_dpe_styles(Path(sys.argv[2])).items():
            print(f"\n{style}")
            print(f"{'Kalıp':<30} {'S':>3} {'X':>3} {'Y':>3} {'Toplam':>6}")
            for part in parts:
                s, x, y = part.counts
                print(f"{part.name:<30} {s:>3} {x:>3} {y:>3} {s + x + y:>6}")
            s, x, y = map(sum, zip(*(part.counts for part in parts)))
            print(f"{'TOPLAM':<30} {s:>3} {x:>3} {y:>3} {s + x + y:>6}")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        base = Path(__file__).resolve().parent / "sample_data"
        result = run_self_check(base / "DENEME.DXF", base / "DENEME.RUL", base / "WSTPRT_SS-E5B5_IMLT_147.plt")
        for k, v in result.items():
            print(f"{k}: {v}")
        return
    root = tk.Tk()
    app = MarkerApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        if sys.stdout.isatty():
            input("Çıkmak için Enter...")
        raise

from __future__ import annotations
from zipfile import ZipInfo

import lzma
import math
import re
import zlib
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from zipfile import ZipFile
from pastal.geometry.polygons import polygon_area, simple_contour
from pastal.models import DpeMarker, DpeStyleJob, ParseError, Piece, StylePart


@dataclass
class DpeSourceLoad:
    jobs: dict[str, DpeStyleJob]
    marker: DpeMarker | None


def load_dpe_source(path: Path) -> DpeSourceLoad:
    """Use verified style jobs, or fall back to a single readable preview."""
    try:
        return DpeSourceLoad(load_dpe_style_jobs(path), None)
    except (OSError, ParseError) as style_error:
        try:
            return DpeSourceLoad({}, read_dpe_marker(path))
        except (OSError, ParseError):
            raise style_error


def read_dpe_styles(path: Path) -> dict[str, list[StylePart]]:
    from zipfile import BadZipFile, ZipFile

    try:
        with ZipFile(path) as archive:
            styles = {}
            for entry in archive.infolist():
                if entry.is_dir() or not entry.filename.startswith("styles/data/"):
                    continue
                name = Path(entry.filename).name
                if name in styles or entry.file_size > 2_000_000:
                    raise ParseError(f"{name}: Duplicate or oversized style record.")
                lines = archive.read(entry).decode("cp1254").splitlines()
                if not lines or lines[0].strip() != "%22":
                    raise ParseError(f"{name}: Supported %22 style structure was not found.")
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
                        raise ParseError(f"{name}: Piece quantity fields could not be read.") from exc
                    if not part or part in seen or min(normal, mirror_y) < 0:
                        raise ParseError(f"{name}: Piece name or quantity is invalid.")
                    records.append(StylePart(part, normal, mirror_y))
                    seen.add(part)
                if not records or next((line.strip() for line in reversed(lines) if line.strip()), "") != "-":
                    raise ParseError(f"{name}: Style record is empty or incomplete.")
                styles[name] = records
    except (BadZipFile, RuntimeError, UnicodeDecodeError, zlib.error, lzma.LZMAError) as exc:
        raise ParseError("DPE style records could not be read.") from exc
    if not styles:
        raise ParseError("No style record was found in the DPE archive.")
    return styles


def dpe_preview_entries(archive: ZipFile) -> list[ZipInfo]:
    return [entry for entry in archive.infolist() if entry.filename.startswith("layY/preview/")
            and not entry.is_dir()]


def read_dpe_marker(path: Path, marker_name: str | None=None, *, as_templates: bool=False) -> DpeMarker:
    from xml.etree import ElementTree
    from zipfile import BadZipFile, ZipFile

    try:
        with ZipFile(path) as archive:
            entries = dpe_preview_entries(archive)
            if marker_name is not None:
                entries = [entry for entry in entries if Path(entry.filename).name == marker_name]
            if len(entries) != 1:
                raise ParseError("The DPE archive must contain exactly one layY marker preview.")
            entry = entries[0]
            if entry.file_size > 25_000_000:
                raise ParseError("The DPE preview exceeds the supported size.")
            root = ElementTree.fromstring(archive.read(entry))
    # The XML parser raises LookupError or ValueError for encodings it cannot use.
    except (BadZipFile, ElementTree.ParseError, LookupError, RuntimeError, ValueError,
            zlib.error, lzma.LZMAError) as exc:
        raise ParseError("The DPE archive or layY preview could not be read.") from exc
    info = root.find("{internalinfo}markerinfo")
    if root.tag != "{http://www.w3.org/2000/svg}svg" or info is None:
        raise ParseError("Marker metadata was not found in the DPE preview.")
    try:
        count, placed = int(info.attrib["total"]), int(info.attrib["placed"])
        width, length, efficiency = (float(info.attrib[key]) for key in ("wid", "len", "eff"))
        frame = tuple(map(float, root.get("viewBox", "").split()))
    except (KeyError, ValueError) as exc:
        raise ParseError("DPE marker dimensions or quantities are invalid.") from exc
    if (not 1 <= count == placed <= 2000 or not math.isfinite(width) or not math.isfinite(length)
            or min(width, length) <= 0 or not 0 <= efficiency <= 100
            or frame != (0, 0, length, width)):
        raise ParseError("The DPE preview contains an incomplete layout or unsupported dimensions.")
    groups = root.findall("{*}g")
    if len(groups) != count or root.get("transform"):
        raise ParseError("DPE piece groups do not match the declared quantity.")

    pieces = []
    for index, group in enumerate(groups, 1):
        classes = tuple(group.get("class", "").split())
        ids = {code[:3]: code for code in classes if re.fullmatch(r"(?:cpc|csz|cbu|cst)\d+", code)}
        if set(ids) != {"cpc", "csz", "cbu", "cst"} or len(classes) != 4:
            raise ParseError(f"DPE piece {index}: Piece, size, or group code is missing.")
        if len(group) != 1 or group[0].tag != "{http://www.w3.org/2000/svg}polyline":
            raise ParseError(f"DPE piece {index}: Unsupported contour structure.")
        if group.get("transform") or group[0].get("transform"):
            raise ParseError(f"DPE piece {index}: Additional contour transforms are not supported.")
        try:
            raw = [tuple(map(float, token.split(","))) for token in group[0].attrib["points"].split()]
        except (KeyError, ValueError) as exc:
            raise ParseError(f"DPE piece {index}: Contour coordinates could not be read.") from exc
        if (not raw or any(len(point) != 2 or not all(map(math.isfinite, point)) for point in raw)
                or math.dist(raw[0], raw[-1]) > 0.002):
            raise ParseError(f"DPE piece {index}: A closed cutting contour was not found.")
        min_x = min(x for x, _ in raw)
        max_y = max(y for _, y in raw)
        if not as_templates and any(
            x < -0.01 or x > length + 0.01 or y < -0.01 or y > width + 0.01 for x, y in raw
        ):
            raise ParseError(f"DPE piece {index}: The contour exceeds the source fabric bounds.")
        vertices = []
        for x, y in raw[:-1]:
            point = (x - min_x, max_y - y)
            if not vertices or math.dist(point, vertices[-1]) > 1e-8:
                vertices.append(point)
        if len(vertices) < 3 or polygon_area(vertices) <= 1e-8 or not simple_contour(vertices):
            raise ParseError(f"DPE piece {index}: The contour does not form a simple closed polygon.")
        pieces.append(Piece(f"DPE-{index:04d}", f"{ids['cpc']} · {ids['csz']} · {index:03d}",
                            ids["csz"], 1, vertices, "layY", 1, set(), source_classes=classes))
    return DpeMarker(Path(entry.filename).name, pieces, width, length, efficiency)


def match_style_preview(parts: list[StylePart], marker: DpeMarker, data: bytes) -> dict[tuple[str, str], Piece] | None:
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


def load_dpe_style_jobs(path: Path) -> dict[str, DpeStyleJob]:
    from zipfile import BadZipFile, ZipFile

    styles = read_dpe_styles(path)
    jobs = {}
    with ZipFile(path) as archive:
        for entry in dpe_preview_entries(archive):
            name = Path(entry.filename).name
            data_path = f"layY/data/{name}"
            if data_path not in archive.namelist():
                continue
            if archive.getinfo(data_path).file_size > 25_000_000:
                raise ParseError(f"{name}: The layY piece index is too large.")
            try:
                data = archive.read(data_path)
            except (BadZipFile, RuntimeError, zlib.error, lzma.LZMAError) as exc:
                raise ParseError(f"{name}: The layY piece index could not be read.") from exc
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
        raise ParseError("Style names and quantities could not be verified against the layY piece index.")
    return jobs


def build_style_pieces(job: DpeStyleJob, part_rows: dict[str, tuple[int, int, int, str, str]],
                       size_rows: dict[str, tuple[int, str]]) -> list[Piece]:
    pieces = []
    for size, (ratio, size_group) in size_rows.items():
        if not ratio:
            continue
        for name, (normal, mirror_x, mirror_y, rotation, part_group) in part_rows.items():
            if not (normal or mirror_x or mirror_y):
                continue
            source = job.contours.get((name, size))
            if source is None:
                raise ValueError(f"{name} / {size}: The archive has no contour for this size.")
            pieces.append(replace(source, block_name=f"{name}/{size}", name=name, size=size,
                                  normal=normal * ratio, mirror_x=mirror_x * ratio,
                                  mirror_y=mirror_y * ratio, rotation=rotation,
                                  part_group=part_group, size_group=size_group))
    if not pieces:
        raise ValueError("Select at least one size and one piece quantity.")
    if sum(sum(piece.counts) for piece in pieces) > 2000:
        raise ValueError("At most 2,000 pieces may be selected.")
    return pieces

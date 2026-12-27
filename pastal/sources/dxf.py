from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from pastal.geometry.polygons import polygon_area, simple_contour
from pastal.models import ParseError, Piece


def _entity_dict(entity: dict) -> dict[str, str]:
    # This DXF sample uses one occurrence of the relevant group codes per entity.
    out: dict[str, str] = {}
    for code, value in entity["pairs"]:
        out[code] = value.strip()
    return out


def _number(data: dict[str, str], code: str, where: str,
            default: str | None = None, convert: type = float) -> float:
    raw = data.get(code, default)
    if raw is None:
        raise ParseError(f"{where}: group code {code} is missing.")
    try:
        value = convert(raw)
        finite = math.isfinite(value)  # a huge int raises OverflowError here
    except (ValueError, OverflowError) as exc:
        raise ParseError(f"{where}: group code {code} is not a number: {raw!r}.") from exc
    if not finite:
        raise ParseError(f"{where}: group code {code} must be finite.")
    return value


def _read_dxf_entities(path: Path) -> list[dict]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise ParseError(f"The DXF file could not be read: {exc}") from exc
    if len(lines) % 2:
        raise ParseError("DXF group code/value lines are not paired; the file structure is unexpected.")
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


def _extract_polyline(block_entities: list[dict], start_index: int,
                      block_name: str) -> tuple[list[tuple[float, float]], int, bool, bool]:
    header = _entity_dict(block_entities[start_index])
    where = f"{block_name} / POLYLINE / layer {header.get('8', '0')}"
    # An empty flag value counts as 0, the same as a missing one.
    flags = _number({"70": header.get("70") or "0"}, "70", where, convert=int)
    vertices: list[tuple[float, float]] = []
    has_bulge = False
    for ent in block_entities[start_index + 1:]:
        if ent["type"] == "SEQEND":
            break
        if ent["type"] != "VERTEX":
            raise ParseError("POLYLINE dizisinde SEQEND veya VERTEX bekleniyordu.")
        d = _entity_dict(ent)
        vertex = f"{where} / VERTEX {len(vertices) + 1}"
        vertices.append((_number(d, "10", vertex), _number(d, "20", vertex)))
        if _number(d, "42", vertex, "0") != 0:
            has_bulge = True
    else:
        raise ParseError("SEQEND was not found for the POLYLINE.")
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
                vertices, flags, closed, has_bulge = _extract_polyline(be, idx, block["name"])
                layer1_candidates.append((vertices, flags, closed, has_bulge))

        if not layer1_candidates:
            raise ParseError(f"{block['name']} block has no layer 1 contour.")
        if len(layer1_candidates) != 1:
            raise ParseError(f"{block['name']} block contains {len(layer1_candidates)} layer 1 contours; the selection rule is ambiguous.")
        vertices, flags, closed, has_bulge = layer1_candidates[0]
        diagnostics["layer1_contours"] += 1
        if closed:
            diagnostics["closed_layer1_contours"] += 1
        if has_bulge:
            diagnostics["bulged_layer1_contours"] += 1
        if not closed:
            raise ParseError(f"{block['name']} layer 1 contour is not closed; placement was stopped.")
        if flags & ~129:
            raise ParseError(f"{block['name']} layer 1 contour is not a simple 2D POLYLINE.")
        if has_bulge:
            raise ParseError(f"{block['name']} layer 1 contour contains DXF bulge/arc data, which this version cannot process.")
        if len(vertices) >= 2 and math.dist(vertices[0], vertices[-1]) <= 0.02:
            vertices = vertices[:-1]
        diagnostics["all_vertices"] += len(vertices)
        for vx, vy in vertices:
            if (round(vx, 2), round(vy, 2)) in label_coords:
                diagnostics["mapped_outer_vertices"] += 1
            else:
                diagnostics["unmapped_outer_vertices"] += 1
        if len(vertices) < 3 or polygon_area(vertices) < 0.01 or not simple_contour(vertices):
            raise ParseError(f"{block['name']} contour does not form a valid area.")

        try:
            size = int(float(meta.get("Size", "40")))
            dxf_qty = int(float(meta.get("Quantity", "1")))
        except (ValueError, OverflowError) as exc:
            raise ParseError(f"{block['name']} size/quantity metadata is not numeric.") from exc
        if dxf_qty < 0:
            raise ParseError(f"{block['name']} piece quantity cannot be negative.")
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
            where = f"{block['name']} / {entity_type} / layer {layer}"
            if layer == "11" and entity_type == "POLYLINE":
                points, flags, closed, bulged = _extract_polyline(be, index, block["name"])
                if bulged or flags & ~129:
                    raise ParseError(f"{block['name']}: Layer 11 curves are not supported.")
                if len(points) >= 2:
                    inner_paths.append(tuple(points + ([points[0]] if closed and points[0] != points[-1] else [])))
            if layer == "13" and entity_type == "POINT":
                drill_points.append((_number(data, "10", where), _number(data, "20", where)))
            if layer == "15" and entity_type == "TEXT":
                x, y = _number(data, "10", where), _number(data, "20", where)
                height, angle = _number(data, "40", where, "3"), _number(data, "50", where, "0")
                if height <= 0:
                    raise ParseError(f"{block['name']}: Layer 15 text geometry is invalid.")
                markings.append((data.get("1", ""), (x, y), height, angle))
            if entity_type != "LINE" or layer not in {"6", "7", "11"}:
                continue
            segment = tuple((_number(data, x, where), _number(data, y, where))
                            for x, y in (("10", "20"), ("11", "21")))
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

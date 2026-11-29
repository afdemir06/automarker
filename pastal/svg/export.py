from __future__ import annotations
from pathlib import Path

from pastal.geometry.collisions import placement_label
from pastal.geometry.transforms import ink_angle
from pastal.models import Layout
from pastal.visuals import size_colors, size_dividers


def save_svg(layout: Layout, path: Path, gap: float | None=None, colors: dict[str, str] | None=None,
             links: list[frozenset[int]] | tuple[frozenset[int], ...]=()) -> None:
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

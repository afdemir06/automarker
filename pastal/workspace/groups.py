from __future__ import annotations

from dataclasses import replace
from pastal.geometry.collisions import can_place
from pastal.geometry.transforms import copy_bounds, translate_copies
from pastal.models import Placement
from pastal.placement.grouping import create_grouped_layout
from pastal.placement.search import layout_from_placements, search_independent
from pastal.workspace.editing import snap_drop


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

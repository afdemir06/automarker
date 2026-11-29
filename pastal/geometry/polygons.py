from __future__ import annotations

import math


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


def _orientation(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _proper_segments_cross(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float], eps: float=1e-9) -> bool:
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)
    return ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and ((o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps))


def edges(poly: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    return list(zip(poly, poly[1:] + poly[:1]))


def simple_contour(poly: list[tuple[float, float]]) -> bool:
    if len(set(poly)) != len(poly):
        return False

    def on_segment(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> bool:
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


def polygons_overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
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
    def intervals(poly_edges: list[tuple[tuple[float, float], tuple[float, float]]], y: float) -> list[tuple[float, float]]:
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


def point_segment_distance(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    squared = dx * dx + dy * dy
    if not squared:
        return math.dist(point, a)
    t = max(0, min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / squared))
    return math.dist(point, (a[0] + t * dx, a[1] + t * dy))

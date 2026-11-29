from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property
from pastal.geometry.polygons import polygon_area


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
    rotation: str = "None"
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
    def counts(self) -> tuple[int, int, int]:
        return self.normal, self.mirror_x, self.mirror_y


@dataclass
class RulData:
    version: str
    units: str
    sample_size: int
    sizes: list[int]
    rules: dict[int, list[float]]


@dataclass(frozen=True)
class RotatedContour:
    piece: Piece
    angle: int

    @cached_property
    def matrix(self) -> tuple[float, float]:
        radians = math.radians(self.angle)
        cosine, sine = math.cos(radians), math.sin(radians)
        if self.angle % 90 == 0:
            cosine, sine = round(cosine), round(sine)
        return cosine, sine

    @cached_property
    def pivot(self) -> tuple[float, float]:
        if self.piece.grainline is None:
            return 0.0, 0.0
        return tuple((a + b) / 2 for a, b in zip(*self.piece.grainline))

    def rotate(self, point: tuple[float, float]) -> tuple[float, float]:
        x, y = (value - axis for value, axis in zip(point, self.pivot))
        cosine, sine = self.matrix
        return cosine * x - sine * y, sine * x + cosine * y

    @cached_property
    def bbox(self) -> tuple[float, float, float, float]:
        x, y = zip(*(self.rotate(point) for point in self.piece.vertices))
        return min(x), min(y), max(x), max(y)

    @cached_property
    def width(self) -> float:
        return self.bbox[2] - self.bbox[0]

    @cached_property
    def height(self) -> float:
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
    def shape(self) -> RotatedContour:
        return RotatedContour(self.piece, self.angle)

    def transform(self, point: tuple[float, float]) -> tuple[float, float]:
        min_x, min_y, max_x, max_y = self.shape.bbox
        px, py = self.shape.rotate(point)
        return (
            self.x + (max_x - px if self.kind == "X" else px - min_x),
            self.y + (max_y - py if self.kind == "Y" else py - min_y),
        )

    @cached_property
    def contour(self) -> list[tuple[float, float]]:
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
    def counts(self) -> tuple[int, int, int]:
        return self.normal, 0, self.mirror_y


@dataclass
class DpeStyleJob:
    parts: list[StylePart]
    contours: dict
    sizes: tuple[str, ...]
    width: float

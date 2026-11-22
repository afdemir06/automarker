"""Load and cross-check a DXF pattern with its matching RUL data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pastal.geometry.transforms import unfold_piece
from pastal.models import ParseError, Piece, RulData
from pastal.sources.dxf import parse_dxf
from pastal.sources.rul import parse_rul


@dataclass
class DxfRulLoad:
    pieces: list[Piece]
    rul: RulData
    labels: set[int]
    diagnostics: dict


def load_dxf_rul(dxf_path: Path, rul_path: Path) -> DxfRulLoad:
    pieces, labels, diagnostics = parse_dxf(dxf_path)
    pieces = [unfold_piece(piece) for piece in pieces]
    rul = parse_rul(rul_path)
    if not pieces or any(piece.size != rul.sample_size for piece in pieces):
        raise ParseError("DXF parça bedenleri RUL numune bedeniyle uyuşmuyor.")
    if labels != set(rul.rules):
        raise ParseError("DXF etiketleri ile RUL kural numaraları uyuşmuyor.")
    return DxfRulLoad(pieces, rul, labels, diagnostics)

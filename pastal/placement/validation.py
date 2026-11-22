from __future__ import annotations

import math
import re
from pastal.config import ROTATIONS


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


def fabric_length_mm(value):
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", value.strip()):
        raise ValueError("Kumaş boyunu metre cinsinden sayı olarak girin.")
    metres = float(value.replace(",", "."))
    if not 1 <= metres <= 100:
        raise ValueError("Kumaş boyu 1 ile 100 metre arasında olmalı.")
    return metres * 1000


def duration_from_minutes(raw):
    if not re.fullmatch(r"[0-9]+", raw.strip()):
        raise ValueError("Yerleştirme süresi 1–60 dakika arasında bir tam sayı olmalı.")
    minutes = int(raw)
    if not 1 <= minutes <= 60:
        raise ValueError("Yerleştirme süresi 1–60 dakika arasında olmalı.")
    return minutes * 60

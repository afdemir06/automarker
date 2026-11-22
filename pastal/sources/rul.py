from __future__ import annotations

import math
from pathlib import Path
from pastal.models import ParseError, RulData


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

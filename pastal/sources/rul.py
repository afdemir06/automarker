from __future__ import annotations

import math
from pathlib import Path
from pastal.models import ParseError, RulData


def parse_rul(path: Path) -> RulData:
    try:
        lines = path.read_text(encoding="ascii", errors="replace").splitlines()
    except OSError as exc:
        raise ParseError(f"The RUL file could not be read: {exc}") from exc
    headers: dict[str, str] = {}
    rules: dict[int, list[float]] = {}
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.upper().startswith("RULE: DELTA"):
            parts = line.split()
            if len(parts) < 4:
                raise ParseError(f"Incomplete RUL rule line: {line[:80]}")
            try:
                rule_id = int(parts[2])
                values = [float(x) for x in parts[3:]]
            except ValueError as exc:
                raise ParseError(f"The RUL rule line could not be parsed as numbers: {line[:80]}") from exc
            if not all(math.isfinite(value) for value in values):
                raise ParseError(f"RUL {rule_id} contains a non-finite value.")
            if rule_id in rules:
                raise ParseError(f"Duplicate rule number in RUL: {rule_id}")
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
        raise ParseError("RUL headers have missing or invalid UNITS, SAMPLE SIZE, NUMBER OF SIZES, or SIZE LIST.") from exc
    if len(sizes) != expected_count:
        raise ParseError(f"The RUL size list contains {len(sizes)} sizes; the header says {expected_count}.")
    if sample_size not in sizes:
        raise ParseError("The RUL sample size is not in the size list.")
    if units != "METRIC":
        raise ParseError(f"This prototype supports only METRIC units; the file specifies {units}.")
    if len(rules) == 0:
        raise ParseError("No DELTA rule was found in the RUL file.")
    for rule_id, values in rules.items():
        if len(values) != 2 * expected_count:
            raise ParseError(f"RUL {rule_id} requires {2 * expected_count} DELTA values.")
    sample_idx = sizes.index(sample_size)
    nonzero_sample = [rid for rid, vals in rules.items() if abs(vals[2 * sample_idx]) > 1e-8 or abs(vals[2 * sample_idx + 1]) > 1e-8]
    if nonzero_sample:
        raise ParseError(f"The sample size has {len(nonzero_sample)} nonzero RUL rules; the DXF/RUL match could not be verified.")
    return RulData(
        version=headers.get("VERSION", ""), units=units, sample_size=sample_size,
        sizes=sizes, rules=rules,
    )

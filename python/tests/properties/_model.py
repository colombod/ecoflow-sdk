"""Python transcriptions of the Lean reference definitions in ``lean/EcoflowModel``.

Each function names the Lean definition it transcribes. The property tests use
them as oracles; ``test_lean_vectors.py`` checks the Python SDK against the
values Lean itself computed, so a transcription slip here cannot hide a
mismatch between the SDK and the proofs.
"""

from __future__ import annotations

from datetime import datetime
from fractions import Fraction
from typing import Any, cast

Path = tuple[str, ...]


# --- EcoflowModel.Soc -------------------------------------------------------


def _positive(x: int | None) -> int | None:
    return x if x is not None and x > 0 else None


def soc_select(bms: int | None, pack: int | None, cms: int | None) -> int | None:
    """Lean: EcoflowModel.Soc.select"""
    for reading in (bms, pack, cms):
        chosen = _positive(reading)
        if chosen is not None:
            return chosen
    return 0 if bms == 0 or pack == 0 else None


# --- EcoflowModel.Merge -----------------------------------------------------


def leaves(tree: dict[str, Any], prefix: Path = ()) -> dict[Path, Any]:
    """The leaf view of a nested payload (paths are key tuples)."""
    out: dict[Path, Any] = {}
    for key, value in tree.items():
        path = (*prefix, key)
        if isinstance(value, dict):
            out.update(leaves(cast(dict[str, Any], value), path))
        else:
            out[path] = value
    return out


def _ppre(r: Path, q: Path) -> bool:
    return len(r) < len(q) and q[: len(r)] == r


def touches(d: dict[Path, Any], q: Path) -> bool:
    """Lean: EcoflowModel.Merge.touches"""
    return any(_ppre(r, q) or _ppre(q, r) for r in d)


def merge(s: dict[Path, Any], d: dict[Path, Any]) -> dict[Path, Any]:
    """Lean: EcoflowModel.Merge.merge"""
    out = dict(d)
    for q, v in s.items():
        if q not in d and not touches(d, q):
            out[q] = v
    return out


def compatible(a: dict[Path, Any], b: dict[Path, Any]) -> bool:
    """Lean: EcoflowModel.Merge.Compatible"""
    return not any(_ppre(x, y) or _ppre(y, x) for x in a for y in b)


def stamped(
    values: dict[Path, Any], times: dict[str, datetime]
) -> dict[Path, tuple[Any, datetime | None]]:
    """Pair each leaf with the receipt time Python records under its dotted path."""
    return {q: (v, times.get(".".join(q))) for q, v in values.items()}


# --- EcoflowModel.VoltFilter ------------------------------------------------

VOLT = "2_1.volt"


def put(s: dict[str, Any], d: dict[str, Any]) -> dict[str, Any]:
    """Lean: EcoflowModel.VoltFilter.put"""
    return {**s, **d}


def seed(mqtt: dict[str, Any], rest: dict[str, Any]) -> dict[str, Any]:
    """Lean: EcoflowModel.VoltFilter.seed"""
    return put(mqtt, {k: v for k, v in rest.items() if k not in mqtt})


def filter_volt(mqtt: dict[str, Any], push: dict[str, Any]) -> dict[str, Any]:
    """Lean: EcoflowModel.VoltFilter.filterVolt"""
    if push.get(VOLT) == 0 and mqtt.get(VOLT, 0) != 0:
        return {k: v for k, v in push.items() if k != VOLT}
    return push


def on_message(mqtt: dict[str, Any], push: dict[str, Any]) -> dict[str, Any]:
    """Lean: EcoflowModel.VoltFilter.onMessage"""
    p = filter_volt(mqtt, push)
    return put(mqtt, p) if p else mqtt


# --- shared helpers ---------------------------------------------------------


def frac(text: str) -> Fraction:
    """Parse a Lean ``Rat`` exported as ``"num/den"``."""
    return Fraction(text)


def close(actual: float, expected: Fraction) -> bool:
    """Float result equals the exact rational up to float rounding."""
    return abs(Fraction(actual) - expected) <= Fraction(1, 10**9) * max(
        1, abs(expected)
    )

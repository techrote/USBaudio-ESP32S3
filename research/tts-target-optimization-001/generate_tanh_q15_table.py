#!/usr/bin/env python3
"""Generate the fixed Q1.15 tanh table with Decimal arithmetic."""

from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path


HERE = Path(__file__).resolve().parent
TABLE = HERE / "tanh_q15_table.inc"
COUNT = 513
SCALE = Decimal(32767)


def render_table() -> str:
    values: list[int] = []
    with localcontext() as context:
        context.prec = 80
        context.rounding = ROUND_HALF_EVEN
        for index in range(COUNT):
            x = Decimal(index - 256) / Decimal(32)
            exponential = (Decimal(2) * x).exp()
            tanh = (exponential - Decimal(1)) / (exponential + Decimal(1))
            values.append(int((tanh * SCALE).to_integral_value(rounding=ROUND_HALF_EVEN)))

    rows = ["/* Q1.15 tanh(x), x=-8+i/32, generated with Python Decimal. */"]
    for offset in range(0, len(values), 12):
        rows.append("    " + ", ".join(str(value) for value in values[offset:offset + 12]) + ",")
    return "\n".join(rows) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail unless the checked-in table is current")
    args = parser.parse_args()
    generated = render_table()
    if args.check:
        if not TABLE.exists() or TABLE.read_text(encoding="utf-8") != generated:
            print("tanh_q15_table.inc differs from deterministic Decimal output")
            return 1
        print("tanh_q15_table.inc deterministic regeneration PASS")
        return 0
    TABLE.write_text(generated, encoding="utf-8", newline="\n")
    print(f"wrote {TABLE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

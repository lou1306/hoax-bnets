#!/usr/bin/env python3
"""Normalise an eager-timing CSV for the manuscript table.

The wall-timing harness now writes the compact schema directly.  This script
normalises older raw CSVs that still use
``tool,network,path,bound,run,seed,...`` with fixed-run and long-run step
counts.  The output schema is the one used in ``submitted/eager-timing-all.csv``:

    network,tool,bound,run,seed,total_s,startup_s,adjusted_s,per_step_s,status

It swaps the first two columns, drops ``path``, ``fixed_steps``,
``total_steps`` and ``hit_bound``, and preserves every remaining value.  Raw
files from before the startup rename (which use ``fixed_s`` instead of
``startup_s``) are accepted as input.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

FIELDS = [
    "network",
    "tool",
    "bound",
    "run",
    "seed",
    "total_s",
    "startup_s",
    "adjusted_s",
    "per_step_s",
    "status",
]


def process(src: Path, dst: Path) -> int:
    with src.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        input_fields = set(reader.fieldnames or [])
        missing = set(FIELDS) - input_fields - {"startup_s"}
        if missing:
            raise ValueError(
                f"{src}: missing columns: {', '.join(sorted(missing))}")
        if "startup_s" in input_fields:
            startup_field = "startup_s"
        elif "fixed_s" in input_fields:
            startup_field = "fixed_s"
        else:
            raise ValueError(f"{src}: missing columns: startup_s")
        rows = [
            {name: row[startup_field if name == "startup_s" else name]
             for name in FIELDS}
            for row in reader
        ]

    with dst.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Convert an eager-timing raw CSV to the compact schema.")
    parser.add_argument(
        "input", type=Path,
        nargs="?", default=Path("submitted/eager-timing-all.csv"),
        help="Input CSV (default: submitted/eager-timing-all.csv).")
    parser.add_argument(
        "output", type=Path, nargs="?",
        help="Output CSV; defaults to overwriting the input.")
    args = parser.parse_args(argv)
    dst = args.output if args.output is not None else args.input
    count = process(args.input, dst)
    print(f"{args.input} -> {dst} ({count} rows)", flush=True)


if __name__ == "__main__":
    main()

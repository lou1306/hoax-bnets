"""Canonical short names for the benchmark networks.

The benchmark directories keep their original ``[id-...]__[var-...]`` names.
Every user-facing model/network label goes through :func:`canonical_name`.
"""

from __future__ import annotations

from pathlib import Path

CANONICAL_NAMES = {
    "breast-cancer-signalling-pathways-bt549-complete": "breast-cancer-bt549",
    "breast-cancer-signalling-pathways-mdamb231-complete": "breast-cancer-mdamb231",
    "budding-yeast-cell-cycle-2009": "budding-yeast-cell-cycle",
    "epithelial-derived-cancer-cells": "epithelial",
    "mammalian-cell-cycle-2006": "mammalian-cell-cycle",
    "immune-system": "immune-system",
    "merge-hematopoiesis-177-271": "merge-hematopoiesis",
    "pancreatic-cancer-microenvironment-reduced": "pancreatic-cancer-reduced",
    "tournier_apoptosis": "tournier-apoptosis",
}

CANONICAL_ORDER = [
    "mammalian-cell-cycle",
    "budding-yeast-cell-cycle",
    "pancreatic-cancer-reduced",
    "merge-hematopoiesis",
    "tournier-apoptosis",
    "immune-system",
    "epithelial",
    "breast-cancer-mdamb231",
    "breast-cancer-bt549",
]


def canonical_name(name: str) -> str:
    """Map a benchmark model key to its canonical short name."""
    return CANONICAL_NAMES.get(name, name)


def canonical_from_path(path: str | Path) -> str:
    """Map a ``.bnet`` path or benchmark directory to a canonical name."""
    path = Path(path)
    stem = path.stem
    if stem == "model":
        raw = path.parent.name.split("__")[-1]
        raw = raw.lower().replace("[", "").replace("]", "")
    else:
        raw = stem
    return canonical_name(raw)

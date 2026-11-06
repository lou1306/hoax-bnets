"""Shared small benchmark networks used by the validation scripts.

The V3 script enumerates full state spaces, so every network here has
``n <= 12`` variables.  ``networks()`` returns the keys it uses:
``tiny``, ``ring6``, ``toggle``, ``mammalian-cell-cycle`` (the BBM mammalian
cell-cycle model, ``id-023``) and ``tournier-apoptosis``.

``hetero_weights`` returns a fixed per-variable weight pattern (with
``p_i = 1 - exp(-lambda_i h)`` as the per-variable rate profile in V3).
"""

from __future__ import annotations

from pathlib import Path

from hoax.bnet import BNet, parse_bnet, parse_bnet_file

BENCH = Path(__file__).resolve().parents[1] / "benchmarks"

TINY = """
targets, factors
a, !a
b, a & !b
"""

# Six-node ring of negations: alternating states are fixed points, the other
# states have every variable unstable (and firing one variable makes it stable).
RING6 = """
targets, factors
a, !b
b, !c
c, !d
d, !e
e, !f
f, !a
"""

TOGGLE = """
targets, factors
a, !b
b, !a
"""


def _find_bnet(needle: str) -> Path:
    """Locate a benchmark directory containing ``needle`` in its name."""
    for directory in BENCH.iterdir():
        if directory.is_dir() and needle in directory.name:
            bnet = directory / "model.bnet"
            if bnet.exists():
                return bnet
    raise FileNotFoundError(f"no benchmark directory matching {needle!r}")


BENCHMARK_DIRS = {
    "mammalian-cell-cycle": "[id-023]",
    "budding-yeast-cell-cycle": "[id-026]",
    "immune-system": "[id-078]",
    "pancreatic-cancer-reduced": "[id-102]",
    "epithelial": "[id-211]",
    "breast-cancer-mdamb231": "[id-235]",
    "breast-cancer-bt549": "[id-236]",
    "merge-hematopoiesis": "[id-274]",
}


def model_path(name: str) -> Path:
    """The ``.bnet`` file for a canonical benchmark name."""
    if name == "tournier-apoptosis":
        return BENCH / "tournier_apoptosis" / "tournier_apoptosis.bnet"
    return _find_bnet(BENCHMARK_DIRS[name])


def networks() -> dict[str, BNet]:
    return {
        "tiny": parse_bnet(TINY),
        "ring6": parse_bnet(RING6),
        "toggle": parse_bnet(TOGGLE),
        "mammalian-cell-cycle": parse_bnet_file(_find_bnet("[id-023]")),
        "tournier-apoptosis": parse_bnet_file(model_path("tournier-apoptosis")),
    }


def benchmark_networks() -> dict[str, BNet]:
    """All benchmark-directory networks, including the large ones."""
    nets = {name: parse_bnet_file(model_path(name))
            for name in BENCHMARK_DIRS}
    nets["tournier-apoptosis"] = parse_bnet_file(
        model_path("tournier-apoptosis"))
    return nets


def generic_subspaces(net: BNet) -> list[tuple[str, str]]:
    """Two complementary one-variable subspaces, for networks without a table."""
    order = tuple(sorted(net.names))
    return [
        (f"{order[0]}=0", "0" + "x" * (len(order) - 1)),
        (f"{order[0]}=1", "1" + "x" * (len(order) - 1)),
    ]


def hetero_weights(net: BNet) -> dict[str, float]:
    """Fixed per-variable weight pattern, so the profile is a stable ray."""
    levels = [0.25, 0.5, 0.75, 1.0]
    return {name: levels[i % len(levels)]
            for i, name in enumerate(sorted(net.names))}


def uniform_weights(net: BNet) -> dict[str, float]:
    """The all-one profile: every variable has the same rate."""
    return {name: 1.0 for name in net.names}


# ---------------------------------------------------------------------------
# Monitoring subspace helper
# ---------------------------------------------------------------------------

def subspace_mask(net: BNet, pattern: str) -> set[int]:
    """The set of states matched by ``pattern`` (sorted-name order)."""
    from hoax.bnet_acceptance import Pattern
    p = Pattern.from_text(pattern, tuple(sorted(net.names)), net.index)
    return {state for state in range(1 << net.n) if p.matches(state)}

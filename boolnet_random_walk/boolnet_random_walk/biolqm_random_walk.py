import os
import re
import stat
import sys
import tempfile
from datetime import datetime
from importlib import resources
from pathlib import Path
from random import choice
from subprocess import PIPE, Popen

from .util import parse_args, printout, seed_from_env


DEFAULT_JAR = "bioLQM-0.8.1.jar"
IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
HEADER_RE = re.compile(r"targets\s*,\s*factors", re.IGNORECASE)


def stdout_is_devnull() -> bool:
    """Whether the wrapper's stdout is the null device."""
    try:
        stdout_stat = os.fstat(sys.stdout.fileno())
        null_stat = os.stat(os.devnull)
    except (AttributeError, OSError, ValueError):
        return False
    return (
        stat.S_ISCHR(stdout_stat.st_mode)
        and stdout_stat.st_rdev == null_stat.st_rdev
    )


def find_jar() -> str:
    """Use BIOLQM_JAR when set, otherwise the bundled 0.8.1 jar."""
    override = os.environ.get("BIOLQM_JAR")
    if override:
        jar = Path(override).expanduser()
        if not jar.is_file():
            print(f"BIOLQM_JAR does not exist: {jar}", file=sys.stderr)
            sys.exit(1)
        return str(jar)

    jar = resources.files("boolnet_random_walk").joinpath(
        "jars", "biolqm", DEFAULT_JAR)
    if not jar.is_file():
        print(f"bundled BioLQM jar not found: {jar}", file=sys.stderr)
        sys.exit(1)
    return str(jar)


def _bnet_names(text: str) -> tuple[set[str], set[str]]:
    """Return the target and right-hand-side names in a .bnet text."""
    targets: set[str] = set()
    referenced: set[str] = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or "," not in line:
            continue
        target, expression = line.split(",", 1)
        target = target.strip()
        if target.lower() == "targets" and \
                expression.strip().lower() == "factors":
            continue
        targets.add(target)
        referenced.update(IDENTIFIER_RE.findall(expression))
    return targets, referenced


def _normalize_bnet(fname: str) -> tuple[Path, Path | None]:
    """Materialize RHS-only inputs as identity rules for BioLQM.

    BioLQM's importer builds its operand table from the left-hand-side targets
    only.  A variable that occurs exclusively on the right-hand side therefore
    fails with ``Operand could not be created``.  It also does not recognize
    the header when it is written without a space (``targets,factors``).
    Normalizing the header and appending identity rules gives BioLQM the same
    fixed-input semantics that hoax, AEON and PyBoolNet use, and makes the rule
    count equal the true state width.

    Returns the path to use and a temporary path that must be removed by the
    caller, or ``None`` when no normalization is needed.
    """
    path = Path(fname)
    if path.suffix.lower() != ".bnet":
        return path, None

    lines = path.read_text().splitlines()
    changed = False
    for index, line in enumerate(lines):
        stripped = line.split("#", 1)[0].strip()
        if not stripped:
            continue
        if HEADER_RE.fullmatch(stripped):
            if line != "targets, factors":
                lines[index] = "targets, factors"
                changed = True
        break

    targets, referenced = _bnet_names("\n".join(lines))
    missing = sorted(referenced - targets)
    if missing:
        lines.extend(f"{name}, {name}" for name in missing)
        changed = True
    if not changed:
        return path, None

    normalized = "\n".join(lines) + "\n"
    temporary = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".bnet",
        prefix="biolqm-", delete=False)
    try:
        temporary.write(normalized)
    finally:
        temporary.close()

    return Path(temporary.name), Path(temporary.name)


def bnet_state_size(fname: str) -> int:
    """Return the number of components in a normalized .bnet file.

    BioLQM's state size is the number of rule lines.  Counting it here avoids
    a second JVM solely to discover the output width.  Call
    :func:`_normalize_bnet` first so right-hand-side-only inputs have identity
    rules and contribute to the count.
    """
    path = Path(fname)
    if path.suffix.lower() != ".bnet":
        raise SystemExit("BioLQM walker only supports .bnet inputs")

    size = 0
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "," in stripped:
            target, rest = stripped.split(",", 1)
        else:
            target, rest = stripped, ""
        if target.strip().lower() == "targets" and \
                rest.split("#", 1)[0].strip().lower() == "factors":
            continue
        size += 1
    if size == 0:
        raise SystemExit(f"no components found in {path}")
    return size


def main():
    fname, bound = parse_args()
    seed_from_env()
    seed = os.environ.get("WALK_SEED")
    seed = int(seed) if seed is not None else None

    jar = find_jar()
    input_path, temporary = _normalize_bnet(fname)

    try:
        def command(steps: int, initial: str | None = None) -> list[str]:
            cmd = ["java", "-jar", jar, str(input_path),
                   "-r", "random", "-m", str(steps)]
            if seed is not None:
                cmd += ["-s", str(seed)]
            if initial is not None:
                cmd += ["-i", initial]
            return cmd

        s0 = "".join(choice("01") for _ in range(bnet_state_size(input_path)))

        tic = datetime.now()
        biolqm = Popen(command(bound - 1, s0), stdout=PIPE, text=True)
        assert biolqm.stdout is not None
        lines = 0
        if not stdout_is_devnull():
            for line in biolqm.stdout:
                sys.stdout.write(line)
                lines += 1
        else:
            while True:
                chunk = biolqm.stdout.read(1 << 20)
                if not chunk:
                    break
                lines += chunk.count("\n")
        returncode = biolqm.wait()
        toc = datetime.now()
        if returncode != 0:
            sys.exit(returncode)
        printout("biolqm", Path(fname), lines, toc - tic)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

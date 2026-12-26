#!/usr/bin/env python3
"""Which checkpoints read `/kickoff`'s derived documents, and are they blocking?

SPEC-134's decision rests on this count, and its first version got it wrong by
measuring NINE checkpoints chosen by hand and writing the result up as a total.
This walks the registry instead, so the denominator is whatever `VERIFIERS`
actually holds.

    python3 scripts/measure_derived_doc_readers.py

Prints a table and exits 0. Nothing here mutates anything; it is a generator for
a number that belongs in a document, which is this repository's rule for any
number that belongs in a document.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

#: The documents `/kickoff` derives from the PRD and `--issues-only` may skip.
DERIVED = ("requirements.md", "ux_spec.md", "architecture.md", "data_model.md")


def _load(name: str):
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _function_bodies(source: str) -> dict[str, str]:
    """Each top-level `def`'s text, so "reads X" means "X appears in THIS one"."""
    bodies: dict[str, str] = {}
    starts = [(m.group(1), m.start()) for m in re.finditer(r"^def (\w+)\(",
                                                           source, re.M)]
    for index, (name, start) in enumerate(starts):
        end = starts[index + 1][1] if index + 1 < len(starts) else len(source)
        bodies[name] = source[start:end]
    return bodies


def main() -> int:
    scripts = Path(__file__).resolve().parent
    source = (scripts / "verify_checkpoint.py").read_text(encoding="utf-8")
    vc = _load("verify_checkpoint")
    bodies = _function_bodies(source)

    rows = []
    for (skill, phase), fn in vc.VERIFIERS.items():
        hit = [doc for doc in DERIVED if doc in bodies.get(fn.__name__, "")]
        if hit:
            blocking = (skill, phase) not in vc.ADVISORY_PHASES
            rows.append((skill, phase, fn.__name__, hit, blocking))

    rows.sort()
    print(f"registry entries              : {len(vc.VERIFIERS)}")
    print(f"verifiers reading a derived doc: {len(rows)}")
    print(f"of those, BLOCKING             : "
          f"{sum(1 for r in rows if r[4])}\n")
    print(f"  {'checkpoint':26s} {'document(s)':34s} blocking")
    for skill, phase, _, hit, blocking in rows:
        print(f"  {skill + '/' + phase:26s} {', '.join(hit):34s} "
              f"{'yes' if blocking else 'no'}")

    outside = [r for r in rows if r[0] != "kickoff"]
    print(f"\n  outside /kickoff: {len(outside)}")
    for skill, phase, _, hit, blocking in outside:
        print(f"    {skill}/{phase} — {', '.join(hit)}"
              f"{' [BLOCKING]' if blocking else ''}")

    ux = [r for r in rows if "ux_spec.md" in r[3] and r[0] != "kickoff"]
    print(f"\n  ux_spec.md readers outside /kickoff: {len(ux)} — this is why "
          f"`ux-designer`\n  is NOT skipped by `--issues-only`; `/kickoff`'s own "
          f"step 8 suggests those skills.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

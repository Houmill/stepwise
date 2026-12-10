"""Regenerate the held-out splits from their seeds and check them against the committed manifest (review item D5).

    python scripts/make_data.py            # or: make data

The sessions and truth files of `test`, `test2`, `final`, `classroom` and `final2` are not committed (only five sample students per split,
for inspection). They are deterministic: this script regenerates them and fails unless every file is byte-identical
to the one that was evaluated, as recorded in data/MANIFEST.sha256. `dev` stays committed (tests and `make eval`
read it) and is checked too.

    python scripts/make_data.py --write-manifest   # only when the generator legitimately changes (log it)
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stepwise.synth.variants import generate_split  # noqa: E402

MANIFEST = ROOT / "data" / "MANIFEST.sha256"
SPLITS = ("dev", "test", "test2", "final", "classroom", "final2")
REGENERATE = ("test", "test2", "final", "classroom", "final2")


def files(splits=SPLITS):
    for split in splits:
        for kind in ("synth", "truth"):
            yield from sorted((ROOT / "data" / kind / split).glob("*.json*"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_manifest() -> dict:
    out = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        h, name = line.split("  ", 1)
        out[name] = h
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write-manifest", action="store_true")
    a = ap.parse_args(argv)
    for split in REGENERATE:
        generate_split(split)
        print(f"generated {split}")
    current = {p.relative_to(ROOT).as_posix(): digest(p) for p in files()}
    if a.write_manifest:
        MANIFEST.write_bytes("".join(f"{h}  {n}\n" for n, h in sorted(current.items())).encode("utf-8"))
        print(f"wrote {MANIFEST.relative_to(ROOT)} ({len(current)} files)")
        return 0
    expected = read_manifest()
    missing = sorted(set(expected) - set(current))
    extra = sorted(set(current) - set(expected))
    changed = sorted(n for n in set(expected) & set(current) if expected[n] != current[n])
    for label, names in (("missing", missing), ("not in manifest", extra), ("different", changed)):
        for n in names[:10]:
            print(f"{label}: {n}", file=sys.stderr)
    if missing or extra or changed:
        print(f"FAIL: {len(missing)} missing, {len(extra)} unexpected, {len(changed)} different", file=sys.stderr)
        return 1
    print(f"OK: all {len(current)} files of {', '.join(SPLITS)} match data/MANIFEST.sha256")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Clone external benchmark repositories to CI_DATA_DIR (static checkout only).

Does not run npm/pip install or build scripts. Uses ``git clone --depth 1`` at the
pinned commit from ``repos/matrix.yaml``.

  uv run python benchmarks/benchmark_clone.py --slug microblog
  uv run python benchmarks/benchmark_clone.py --all-enabled-external
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parent
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness.checkout import CheckoutError, ensure_pinned_checkout
from harness.manifest import RepoEntry, load_manifest

from ci_core.config import get_data_dir


def clone_at_pin(entry: RepoEntry, *, force: bool) -> Path:
    """Clone or refresh a pinned checkout (delegates to harness.checkout)."""
    path, _head = ensure_pinned_checkout(
        entry,
        force=force,
        clone_if_missing=True,
    )
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, default=BENCH / "repos" / "matrix.yaml")
    parser.add_argument("--slug", action="append")
    parser.add_argument("--all-enabled-external", action="store_true")
    parser.add_argument("--force", action="store_true", help="Re-clone if directory exists")
    args = parser.parse_args()

    version, repos, errors = load_manifest(args.manifest)
    if errors:
        for e in errors:
            print(e, file=sys.stderr)
        return 2

    targets: list[RepoEntry] = []
    if args.all_enabled_external:
        targets = [r for r in repos if r.enabled and r.kind in ("external", "smoke_baseline")]
    elif args.slug:
        by_slug = {r.slug: r for r in repos}
        for s in args.slug:
            if s not in by_slug:
                print(f"unknown slug {s!r}", file=sys.stderr)
                return 2
            targets.append(by_slug[s])
    else:
        parser.print_help()
        return 2

    rc = 0
    print(f"manifest v{version}; data dir {get_data_dir()}")
    for entry in targets:
        try:
            path, head = ensure_pinned_checkout(entry, force=args.force, clone_if_missing=True)
            print(f"[ok] {entry.slug} -> {path} @ {head[:12]}")
        except CheckoutError as exc:
            print(f"[fail] {entry.slug}: {exc}", file=sys.stderr)
            rc = 1
        except Exception as exc:
            print(f"[fail] {entry.slug}: {exc}", file=sys.stderr)
            rc = 1
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Verify matrix-declared SPDX licenses against files at pinned commits.

Uses exact 40-char SHAs from ``repos/matrix.yaml`` (never ``HEAD``). Probes
``LICENSE``, ``LICENSE.md``, and ``license.md`` on raw.githubusercontent.com.

  uv run python benchmarks/benchmark_verify_licenses.py
  uv run python benchmarks/benchmark_verify_licenses.py --slug microblog --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parent
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness.license_verify import LicenseVerifyResult, verify_entry_license
from harness.manifest import load_manifest


def _format_row(r: LicenseVerifyResult) -> str:
    sha = r.commit or ""
    sha_short = sha[:12] if len(sha) >= 12 else sha
    file_part = r.license_file or "-"
    detail = f" ({r.detail})" if r.detail else ""
    return (
        f"{r.slug}: {r.status} | declared={r.declared_spdx} | file={file_part} | "
        f"inferred={r.inferred_spdx or '-'} | sha={sha_short}{detail}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, default=BENCH / "repos" / "matrix.yaml")
    parser.add_argument("--slug", action="append", help="Limit to slug(s)")
    parser.add_argument("--external-only", action="store_true", default=True)
    parser.add_argument("--include-smoke", action="store_true", help="Also verify smoke_baseline entries")
    parser.add_argument("--json", type=Path, help="Write JSON array of results")
    args = parser.parse_args()

    _version, repos, errors = load_manifest(args.manifest)
    if errors:
        for e in errors:
            print(f"manifest error: {e}", file=sys.stderr)
        return 2

    if args.slug:
        by_slug = {r.slug: r for r in repos}
        targets = [by_slug[s] for s in args.slug if s in by_slug]
        for s in args.slug:
            if s not in by_slug:
                print(f"unknown slug {s!r}", file=sys.stderr)
                return 2
    else:
        kinds = {"external"}
        if args.include_smoke:
            kinds.add("smoke_baseline")
        targets = [r for r in repos if r.kind in kinds and r.url and r.commit]

    results = [verify_entry_license(e) for e in targets]
    payload = [r.to_dict() for r in results]

    for r in results:
        print(_format_row(r))

    if args.json:
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Wrote {args.json}")

    failed = [
        r for r in results if r.status in ("MISMATCH", "MISSING", "UNKNOWN") and r.declared_spdx not in (None, "N/A")
    ]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Evaluate ground-truth assertions for indexed projects (fixtures or external clones).

Run from ``backend/``::

  uv run python benchmarks/benchmark_assert.py --slug fullstack_app --index
  uv run python benchmarks/benchmark_assert.py --all-fixtures --index
  uv run python benchmarks/benchmark_assert.py --slug fullstack_app --json out.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parent
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness.evaluate import calibration_failed, evaluate_assertions, summarize
from harness.manifest import RepoEntry, load_assertions, load_manifest, resolve_repo_root
from harness.run_repo import index_repo_once
from harness.sample_edges import precision_from_labels, sample_edges, write_samples_csv, write_samples_jsonl

from ci_ai.tools import GraphTools
from ci_indexer import create_project_from_path


def _index_fixture(root: Path) -> GraphTools:
    _project_id, tools, _perf = index_repo_once(root)
    return tools


def _run_slug(entry: RepoEntry, *, index: bool, sample: bool, sample_dir: Path | None) -> dict:
    root = resolve_repo_root(entry)
    if index or entry.kind == "fixture":
        tools = _index_fixture(root)
    else:
        project = create_project_from_path(root)
        tools = GraphTools(project.id)

    doc = load_assertions(entry.slug, BENCH / entry.assertions)
    outcomes = evaluate_assertions(tools, doc)
    summary = summarize(outcomes)
    summary["slug"] = entry.slug
    summary["kind"] = entry.kind
    summary["root"] = str(root)

    if sample and sample_dir:
        rows = sample_edges(tools, per_type=10)
        slug_dir = sample_dir / entry.slug
        write_samples_jsonl(rows, slug_dir / "edge_samples.jsonl")
        write_samples_csv(rows, slug_dir / "edge_samples.csv")
        summary["precision"] = precision_from_labels(rows)
        summary["sample_count"] = len(rows)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, default=BENCH / "repos" / "matrix.yaml")
    parser.add_argument("--slug", action="append", help="Run one repo slug (repeatable)")
    parser.add_argument("--all-fixtures", action="store_true", help="All enabled fixture/calibration entries")
    parser.add_argument("--index", action="store_true", help="Run full index before assert (default for fixtures)")
    parser.add_argument("--sample", action="store_true", help="Export edge review samples")
    parser.add_argument("--sample-dir", type=Path, default=None)
    parser.add_argument("--json", type=Path, help="Write combined JSON results")
    args = parser.parse_args()

    version, repos, errors = load_manifest(args.manifest)
    if errors:
        for e in errors:
            print(f"manifest error: {e}", file=sys.stderr)
        return 2

    targets: list[RepoEntry] = []
    if args.all_fixtures:
        targets = [r for r in repos if r.enabled and r.kind == "fixture"]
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

    sample_dir = args.sample_dir
    results = []
    exit_code = 0
    for entry in targets:
        try:
            summary = _run_slug(
                entry, index=args.index or entry.kind == "fixture", sample=args.sample, sample_dir=sample_dir
            )
            results.append(summary)
            failed_cal = calibration_failed(summary)
            req = summary.get("required_passed", 0)
            tot = summary.get("required_total", 0)
            mf = summary.get("must_find_passed", 0)
            mft = summary.get("must_find_total", 0)
            mn = summary.get("must_not_passed", 0)
            mnt = summary.get("must_not_total", 0)
            print(
                f"[{'PASS' if not failed_cal else 'FAIL'}] {entry.slug}: "
                f"{req}/{tot} required (must_find {mf}/{mft}, must_not_find {mn}/{mnt})"
            )
            for o in summary.get("outcomes") or []:
                if o.get("status") not in ("passed", "optional_skipped"):
                    print(f"  - {o['id']}: {o['status']} {o.get('message') or ''}")
            if failed_cal:
                exit_code = 1
        except Exception as exc:
            print(f"[ERROR] {entry.slug}: {exc}", file=sys.stderr)
            exit_code = 1
            results.append({"slug": entry.slug, "status": "error", "error": str(exc)})

    payload = {"manifest_version": version, "repos": results}
    if args.json:
        args.json.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

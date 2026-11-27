#!/usr/bin/env python3
"""Full benchmark run: fixtures calibration, optional external batch, reports."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

BENCH = Path(__file__).resolve().parent
REPO_ROOT = BENCH.parent.parent  # repo root (parent of backend/)
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness.assertion_policy import assertion_execution_policy
from harness.checkout import CheckoutError, ensure_pinned_checkout
from harness.evaluate import calibration_failed, evaluate_assertions, summarize
from harness.license_verify import verify_entry_license
from harness.manifest import RepoEntry, load_assertions, load_manifest, resolve_repo_root
from harness.report import write_run_reports
from harness.run_repo import index_repo_once
from harness.sample_edges import precision_from_labels, sample_edges, write_samples_jsonl


def _external_targets(repos: list[RepoEntry]) -> list[RepoEntry]:
    return [r for r in repos if r.enabled and r.kind in ("external", "smoke_baseline")]


def _overall_status(*, index_status: str, assertions_status: str) -> str:
    if index_status == "error":
        return "error"
    if assertions_status == "not_run":
        return "smoke_only"
    if assertions_status == "failed":
        return "failed"
    return "passed"


def _run_fixture(entry: RepoEntry, *, sample: bool, sample_dir: Path | None) -> dict:
    root = resolve_repo_root(entry)
    doc = load_assertions(entry.slug, BENCH / entry.assertions, validate=True)
    _project_id, tools, perf = index_repo_once(root)
    assertions = summarize(evaluate_assertions(tools, doc))
    repo_result: dict = {
        "slug": entry.slug,
        "kind": entry.kind,
        "tier": entry.tier,
        "status": "fail" if calibration_failed(assertions) else "pass",
        "project_id": _project_id,
        "performance": perf,
        "assertions": assertions,
    }
    if sample:
        rows = sample_edges(tools, per_type=8)
        prec = precision_from_labels(rows)
        repo_result["sample_count"] = len(rows)
        if prec.get("reviewed_count"):
            repo_result["precision"] = prec
        if sample_dir:
            slug_dir = sample_dir / entry.slug
            write_samples_jsonl(rows, slug_dir / "edge_samples.jsonl")
    return repo_result


def _run_external(
    entry: RepoEntry,
    *,
    clone: bool,
    force: bool,
    license_by_slug: dict[str, dict] | None,
) -> dict:
    result: dict = {
        "slug": entry.slug,
        "kind": entry.kind,
        "url": entry.url,
        "matrix_commit": entry.commit,
        "checked_out_sha": None,
        "index_status": "error",
        "assertions_status": "not_run",
        "assertions_skip_reason": None,
        "overall_status": "error",
        "performance": None,
        "assertions": None,
        "error_stage": None,
        "error_message": None,
    }
    if license_by_slug is not None:
        result["license"] = license_by_slug.get(entry.slug)

    try:
        path, head = ensure_pinned_checkout(
            entry,
            force=force,
            clone_if_missing=clone,
        )
        result["checked_out_sha"] = head
        root = path
    except CheckoutError as exc:
        result["error_stage"] = getattr(exc, "stage", "checkout")
        result["error_message"] = str(exc)
        result["overall_status"] = "error"
        return result
    except Exception as exc:
        result["error_stage"] = "checkout"
        result["error_message"] = str(exc)
        result["overall_status"] = "error"
        return result

    try:
        project_id, tools, perf = index_repo_once(root)
        result["project_id"] = project_id
        result["performance"] = perf
        result["index_status"] = "passed"
    except Exception as exc:
        result["index_status"] = "error"
        result["error_stage"] = "index"
        result["error_message"] = str(exc)
        result["overall_status"] = "error"
        return result

    doc = load_assertions(entry.slug, BENCH / entry.assertions, validate=True)
    policy = assertion_execution_policy(doc, for_external=True)
    if policy.mode == "not_run":
        result["assertions_status"] = "not_run"
        result["assertions_skip_reason"] = policy.reason
        result["overall_status"] = _overall_status(
            index_status=result["index_status"],
            assertions_status="not_run",
        )
        return result

    try:
        assertions = summarize(evaluate_assertions(tools, doc))
        result["assertions"] = assertions
        failed = calibration_failed(assertions)
        result["assertions_status"] = "failed" if failed else "passed"
        result["overall_status"] = _overall_status(
            index_status=result["index_status"],
            assertions_status=result["assertions_status"],
        )
    except Exception as exc:
        result["assertions_status"] = "failed"
        result["error_stage"] = "assertions"
        result["error_message"] = str(exc)
        result["overall_status"] = "error"
    return result


def _license_section(repos: list[RepoEntry]) -> dict:
    targets = [r for r in repos if r.kind in ("external", "smoke_baseline") and r.url and r.commit]
    results = [verify_entry_license(e).to_dict() for e in targets]
    failed = [r for r in results if r["status"] not in ("VERIFIED",) and r.get("declared_spdx") not in (None, "N/A")]
    by_slug = {r["slug"]: r for r in results}
    return {
        "ran": True,
        "repos": len(results),
        "verified": sum(1 for r in results if r["status"] == "VERIFIED"),
        "failed": len(failed),
        "summary": f"{len(results) - len(failed)}/{len(results)} verified" if results else "no targets",
        "results": results,
        "by_slug": by_slug,
    }


def _external_smoke_summary(targets: list[RepoEntry], results: list[dict]) -> dict:
    counts = {"passed": 0, "failed": 0, "smoke_only": 0, "error": 0}
    for r in results:
        st = r.get("overall_status") or "error"
        if st in counts:
            counts[st] += 1
    note = "External smoke indexing executed for enabled matrix entries."
    if not targets:
        note = "Zero enabled external/smoke repositories selected; no external indexing performed."
    return {
        "ran": True,
        "selected": len(targets),
        "results_count": len(results),
        **counts,
        "note": note,
        "exit_policy": (
            "Non-zero exit when fixture calibration fails, or any external index/checkout error, "
            "or reviewed assertion failures. smoke_only is indexing-only success (not an accuracy pass)."
        ),
    }


def _compute_exit(
    *,
    fixture_failures: int,
    external_results: list[dict],
) -> int:
    if fixture_failures:
        return 1
    for r in external_results:
        st = r.get("overall_status")
        if st in ("error", "failed"):
            return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=BENCH / "repos" / "matrix.yaml")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--sample", action="store_true", help="Export unlabeled edge review samples")
    parser.add_argument(
        "--verify-licenses",
        action="store_true",
        help="HTTP license check for external/smoke matrix entries (pinned SHA; no clone)",
    )
    parser.add_argument(
        "--external",
        action="store_true",
        help="Index enabled external/smoke_baseline entries (checkout must exist or pass --clone)",
    )
    parser.add_argument(
        "--clone",
        action="store_true",
        help="Clone missing external checkouts (network); no effect without --external",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-clone external checkouts at matrix pin (with --external)",
    )
    args = parser.parse_args()

    version, repos, errors = load_manifest(args.manifest)
    if errors:
        print(errors, file=sys.stderr)
        return 2

    run_id = args.run_id or datetime.now(UTC).strftime("%Y-%m-%dT%H%M%SZ")
    run_dir = REPO_ROOT / "reports" / "benchmark-runs" / run_id
    if args.sample:
        (run_dir / "samples").mkdir(parents=True, exist_ok=True)

    fixtures = [r for r in repos if r.enabled and r.kind == "fixture"]
    fixture_results = [
        _run_fixture(entry, sample=args.sample, sample_dir=run_dir / "samples" if args.sample else None)
        for entry in fixtures
    ]
    failures = sum(1 for r in fixture_results if calibration_failed(r.get("assertions") or {}))

    license_verification: dict = {"ran": False}
    license_by_slug: dict[str, dict] | None = None
    if args.verify_licenses:
        license_verification = _license_section(repos)
        license_by_slug = license_verification.get("by_slug") or {}

    external_results: list[dict] = []
    external_smoke: dict
    if args.external:
        targets = _external_targets(repos)
        for entry in targets:
            external_results.append(
                _run_external(
                    entry,
                    clone=args.clone,
                    force=args.force,
                    license_by_slug=license_by_slug if args.verify_licenses else None,
                )
            )
        external_smoke = _external_smoke_summary(targets, external_results)
    else:
        external_smoke = {
            "ran": False,
            "note": "External batch not requested (pass --external after enabling matrix entries).",
        }

    summary = {
        "run_id": run_id,
        "manifest_version": version,
        "fixture_assertions": {
            "repos": len(fixture_results),
            "failed": failures,
            "passed": len(fixture_results) - failures,
        },
        "external_smoke": external_smoke,
        "external_results": external_results,
        "license_verification": license_verification,
        "precision_review": {
            "ran": False,
            "note": "Precision reported only when edge samples include reviewer_label TP/FP",
        },
        "workflow_verification": {
            "status": "not_run",
            "note": "CLI/MCP/dashboard checks are separate acceptance tests",
        },
        "repos": fixture_results,
    }

    md_path, json_path = write_run_reports(
        run_dir,
        summary=summary,
        markdown_sections=[
            "Fixture calibration uses one index pass per repository (`index_repo_once`).",
            "External smoke indexing never runs package installs or repository build scripts.",
            "",
        ],
    )
    print(f"Wrote {json_path} and {md_path}")
    return _compute_exit(fixture_failures=failures, external_results=external_results)


if __name__ == "__main__":
    raise SystemExit(main())

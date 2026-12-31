from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

BENCH = Path(__file__).resolve().parents[3] / "benchmarks"
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness.evaluate import AssertionOutcome, calibration_failed, evaluate_assertions, summarize
from harness.manifest import load_assertions, load_manifest
from harness.sample_edges import precision_from_labels
from ci_ai.tools import GraphTools
from ci_indexer import create_project_from_path, run_index_job


@pytest.fixture
def manifest():
    version, repos, errors = load_manifest(BENCH / "repos" / "matrix.yaml")
    assert not errors
    return version, repos


def test_manifest_parses(manifest):
    version, repos = manifest
    assert version == 1
    slugs = {r.slug for r in repos}
    assert "fullstack_app" in slugs
    for r in repos:
        if r.kind != "fixture" and r.enabled and r.commit:
            assert len(r.commit) == 40


def test_fullstack_fixture_assertions_pass(data_dir, manifest):
    _, repos = manifest
    entry = next(r for r in repos if r.slug == "fullstack_app")
    root = (BENCH / "fixtures" / "fullstack_app").resolve()
    project = create_project_from_path(root)
    job = run_index_job(project.id)
    assert job.status.value == "completed"
    tools = GraphTools(project.id)
    doc = load_assertions("fullstack_app", BENCH / entry.assertions)
    summary = summarize(evaluate_assertions(tools, doc))
    assert not calibration_failed(summary), summary


def test_precision_only_from_labeled_rows():
    rows = [
        {"reviewer_label": "true_positive"},
        {"reviewer_label": "false_positive"},
        {"reviewer_label": ""},
    ]
    p = precision_from_labels(rows)
    assert p["precision"] == 0.5
    assert p["not_reviewed"] == 1


def test_assertion_schema_required_fields():
    path = BENCH / "repos" / "fullstack_app" / "assertions.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert doc.get("version") == 1
    for a in doc["assertions"]:
        assert "id" in a and "kind" in a and "classification" in a


@pytest.mark.parametrize(
    "slug",
    [
        "fullstack_app",
        "synthetic_django",
        "layered_fastapi",
        "mixed_monorepo",
        "duplicate_routes_monorepo",
        "next_app_router_min",
        "next_pages_router",
        "workspace_npm",
        "workspace_pnpm",
    ],
)
def test_all_calibration_fixtures_pass_assertions(data_dir, manifest, slug):
    _, repos = manifest
    entry = next(r for r in repos if r.slug == slug)
    root = (BENCH / "fixtures" / slug).resolve()
    project = create_project_from_path(root)
    job = run_index_job(project.id)
    assert job.status.value == "completed"
    tools = GraphTools(project.id)
    doc = load_assertions(slug, BENCH / entry.assertions)
    summary = summarize(evaluate_assertions(tools, doc))
    assert not calibration_failed(summary), summary


def test_negative_assertion_duplicate_routes(data_dir, manifest):
    _, repos = manifest
    entry = next(r for r in repos if r.slug == "duplicate_routes_monorepo")
    root = (BENCH / "fixtures" / "duplicate_routes_monorepo").resolve()
    project = create_project_from_path(root)
    run_index_job(project.id)
    tools = GraphTools(project.id)
    doc = load_assertions(entry.slug, BENCH / entry.assertions)
    outcomes = {o.id: o for o in evaluate_assertions(tools, doc)}
    neg = outcomes["dup-shop-not-billing-route"]
    assert neg.status == "passed"


def test_ambiguous_must_find_counts_as_failed(data_dir):
    """Resolver ambiguity must not pass silently for must_find."""
    root = (BENCH / "fixtures" / "layered_fastapi").resolve()
    project = create_project_from_path(root)
    run_index_job(project.id)
    tools = GraphTools(project.id)
    doc = {
        "version": 1,
        "assertions": [
            {
                "id": "ambiguous-endpoint",
                "kind": "node_exists",
                "classification": "must_find",
                "spec": {"entity": {"type": "Endpoint", "name": "/v1/widgets"}},
            }
        ],
    }
    outcome = summarize(evaluate_assertions(tools, doc))
    assert outcome["required_failed"] == 1
    assert calibration_failed(outcome)


def test_duplicate_routes_required_includes_must_not(data_dir, manifest):
    """Required total must include must_not_find (3/3), not misleading 2/2."""
    _, repos = manifest
    entry = next(r for r in repos if r.slug == "duplicate_routes_monorepo")
    root = (BENCH / "fixtures" / "duplicate_routes_monorepo").resolve()
    project = create_project_from_path(root)
    run_index_job(project.id)
    tools = GraphTools(project.id)
    doc = load_assertions(entry.slug, BENCH / entry.assertions)
    summary = summarize(evaluate_assertions(tools, doc))
    assert summary["must_not_total"] == 1
    assert summary["required_total"] == 3
    assert summary["must_not_passed"] == 1
    assert not calibration_failed(summary)


def _outcome(classification: str, status: str, *, id: str = "t1", kind: str = "node_exists") -> AssertionOutcome:
    return AssertionOutcome(
        id=id,
        kind=kind,
        classification=classification,
        reviewer_status="test",
        status=status,
    )


def test_summarize_must_find_pass_and_fail():
    outcomes = [_outcome("must_find", "passed", id="a"), _outcome("must_find", "failed", id="b")]
    s = summarize(outcomes)
    assert s["must_find_passed"] == 1 and s["must_find_failed"] == 1
    assert calibration_failed(s)


def test_summarize_must_not_find_pass_and_fail():
    outcomes = [_outcome("must_not_find", "passed", id="neg-ok"), _outcome("must_not_find", "failed", id="neg-bad")]
    s = summarize(outcomes)
    assert s["must_not_passed"] == 1 and s["must_not_failed"] == 1
    assert calibration_failed(s)


def test_summarize_optional_skipped_does_not_fail_calibration():
    outcomes = [
        _outcome("must_find", "passed", id="req"),
        _outcome("optional", "optional_skipped", id="opt"),
    ]
    s = summarize(outcomes)
    assert s["optional_skipped"] == 1
    assert not calibration_failed(s)


def test_summarize_ambiguous_required_counts_as_failed():
    outcomes = [_outcome("must_find", "failed", id="amb", kind="edge_exists")]
    s = summarize(outcomes)
    assert s["must_find_failed"] == 1
    assert calibration_failed(s)


def test_summarize_unsupported_required_fails_calibration():
    outcomes = [_outcome("must_find", "unsupported", id="u", kind="edge_exists")]
    s = summarize(outcomes)
    assert s["unsupported"] == 1
    assert s["must_find_failed"] == 1
    assert calibration_failed(s)


def test_summarize_overall_calibration_clear_pass():
    outcomes = [
        _outcome("must_find", "passed", id="a"),
        _outcome("must_not_find", "passed", id="b"),
        _outcome("optional", "optional_skipped", id="c"),
    ]
    s = summarize(outcomes)
    assert s["required_passed"] == 2 and s["required_total"] == 2
    assert not calibration_failed(s)

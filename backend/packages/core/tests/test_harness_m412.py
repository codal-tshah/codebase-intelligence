from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

BENCH = Path(__file__).resolve().parents[3] / "benchmarks"
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness.assertion_schema import validate_assertions_document
from harness.evaluate import evaluate_one
from harness.manifest import load_assertions
from harness.report import write_run_reports
from harness.resolve_entity import resolve_entity, resolve_endpoint
from harness.run_repo import index_repo_once
from ci_ai.tools import GraphTools
from ci_core.models import NodeType
from ci_indexer import create_project_from_path, run_index_job


FIXTURE_SLUGS = [
    "fullstack_app",
    "synthetic_django",
    "layered_fastapi",
    "mixed_monorepo",
    "duplicate_routes_monorepo",
    "next_app_router_min",
    "next_pages_router",
    "workspace_npm",
    "workspace_pnpm",
]


@pytest.mark.parametrize("slug", FIXTURE_SLUGS)
def test_fixture_assertion_yaml_validates(slug):
    path = BENCH / "repos" / slug / "assertions.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    errors = validate_assertions_document(doc, slug=slug)
    assert not errors, errors
    load_assertions(slug, path, validate=True)


def test_schema_rejects_duplicate_ids():
    doc = {
        "version": 1,
        "assertions": [
            {"id": "x", "kind": "node_exists", "classification": "must_find", "spec": {"entity": {"name": "a"}}},
            {"id": "x", "kind": "node_exists", "classification": "must_find", "spec": {"entity": {"name": "b"}}},
        ],
    }
    assert any("duplicate" in e for e in validate_assertions_document(doc))


def test_schema_allows_explicit_unsupported():
    doc = {
        "version": 1,
        "assertions": [
            {
                "id": "future",
                "kind": "custom_kind",
                "classification": "optional",
                "unsupported": "not implemented",
            },
        ],
    }
    assert not validate_assertions_document(doc)


def test_index_repo_once_invokes_single_index_job(data_dir):
    root = (BENCH / "fixtures" / "next_pages_router").resolve()
    calls: list[str] = []

    real_job = __import__("ci_indexer", fromlist=["run_index_job"]).run_index_job

    def counting(pid):
        calls.append(pid)
        return real_job(pid)

    with patch("harness.run_repo.run_index_job", side_effect=counting):
        _pid, tools, perf = index_repo_once(root)
    assert len(calls) == 1
    assert perf["index_wall_seconds"] is not None
    assert len(tools.index.nodes) > 0


def test_run_fixture_calibration_single_index_per_repo(data_dir):
    import benchmark_run

    calls: list[str] = []
    real_job = __import__("ci_indexer", fromlist=["run_index_job"]).run_index_job

    def counting(pid):
        calls.append(pid)
        return real_job(pid)

    from harness.manifest import load_manifest

    _, repos, _ = load_manifest(BENCH / "repos" / "matrix.yaml")
    entry = next(r for r in repos if r.slug == "workspace_pnpm")

    with patch("harness.run_repo.run_index_job", side_effect=counting):
        benchmark_run._run_fixture(entry, sample=False, sample_dir=None)
    assert len(calls) == 1


def test_report_sections(tmp_path):
    summary = {
        "run_id": "test-run",
        "manifest_version": 1,
        "fixture_assertions": {"repos": 1, "passed": 1, "failed": 0},
        "external_smoke": {"ran": False, "note": "not run"},
        "license_verification": {"ran": False},
        "precision_review": {"ran": False},
        "workflow_verification": {"status": "not_run"},
        "repos": [
            {
                "slug": "workspace_pnpm",
                "tier": "calibration",
                "kind": "fixture",
                "status": "pass",
                "assertions": {
                    "required_passed": 1,
                    "required_total": 1,
                    "must_find_passed": 1,
                    "must_find_total": 1,
                    "must_not_passed": 0,
                    "must_not_total": 0,
                    "optional_skipped": 0,
                    "unsupported": 0,
                    "ambiguous": 0,
                    "outcomes": [{"id": "w", "classification": "must_find", "kind": "node_exists", "status": "passed"}],
                },
            }
        ],
    }
    md, js = write_run_reports(tmp_path, summary=summary)
    text = md.read_text(encoding="utf-8")
    assert "license_verification" in text.lower() or "License verification" in text
    assert "not run" in text
    assert js.is_file()


@pytest.fixture
def layered_tools(data_dir):
    root = (BENCH / "fixtures" / "layered_fastapi").resolve()
    project = create_project_from_path(root)
    run_index_job(project.id)
    return GraphTools(project.id)


def test_resolve_entity_qualified_name(layered_tools):
    res = resolve_entity(layered_tools, {"qualified_name": "app.routers.v1.widgets.list_widgets"})
    assert res.status == "ok" and res.node is not None


def test_resolve_endpoint_methods_disambiguate(layered_tools):
    res = resolve_endpoint(layered_tools, {"type": "Endpoint", "name": "/v1/widgets", "methods": ["GET"]})
    assert res.status == "ok"


def test_resolve_entity_ambiguous_without_methods(layered_tools):
    res = resolve_endpoint(layered_tools, {"type": "Endpoint", "name": "/v1/widgets"})
    assert res.status == "ambiguous"


def test_resolve_endpoint_line_disambiguates_same_path(data_dir):
    root = (BENCH / "fixtures" / "duplicate_routes_monorepo").resolve()
    project = create_project_from_path(root)
    run_index_job(project.id)
    tools = GraphTools(project.id)
    orders = [n for n in tools.index.nodes.values() if n.node_type == NodeType.ENDPOINT and n.name == "/orders"]
    assert len(orders) == 2
    shop = next(n for n in orders if "shop" in (n.source_path or ""))
    billing = next(n for n in orders if "billing" in (n.source_path or ""))
    assert shop.start_line != billing.start_line or shop.source_path != billing.source_path
    res_shop = resolve_endpoint(
        tools,
        {
            "type": "Endpoint",
            "name": "/orders",
            "methods": ["GET"],
            "path": shop.source_path,
            "line": shop.start_line,
        },
    )
    assert res_shop.status == "ok" and res_shop.node is not None
    assert res_shop.node.id == shop.id
    res_billing = resolve_endpoint(
        tools,
        {
            "type": "Endpoint",
            "name": "/orders",
            "methods": ["GET"],
            "path": billing.source_path,
            "line": billing.start_line,
        },
    )
    assert res_billing.status == "ok" and res_billing.node.id == billing.id


def test_evaluate_unsupported_assertion(layered_tools):
    out = evaluate_one(
        layered_tools,
        {"id": "u", "kind": "node_exists", "classification": "must_find", "unsupported": "future"},
    )
    assert out.status == "unsupported"


def test_evaluate_evidence_kind_on_node(layered_tools):
    out = evaluate_one(
        layered_tools,
        {
            "id": "ev",
            "kind": "evidence",
            "classification": "optional",
            "spec": {"entity": {"qualified_name": "app.routers.v1.widgets.list_widgets"}},
        },
    )
    assert out.status in ("passed", "failed", "optional_skipped")


def test_evaluate_edge_direction_both_synthetic(data_dir):
    root = (BENCH / "fixtures" / "synthetic_django").resolve()
    project = create_project_from_path(root)
    run_index_job(project.id)
    tools = GraphTools(project.id)
    out = evaluate_one(
        tools,
        {
            "id": "fk-both",
            "kind": "edge_exists",
            "classification": "optional",
            "spec": {
                "source": {"name": "Order", "type": "Model"},
                "target": {"name": "Item", "type": "Model"},
                "edge": {"type": "FK_TO", "direction": "both"},
            },
        },
    )
    assert out.status == "passed"
    assert out.detail.get("edge_id")


def test_invalid_assertion_kind_rejected_by_schema():
    doc = {"version": 1, "assertions": [{"id": "bad", "kind": "bogus", "classification": "must_find"}]}
    errors = validate_assertions_document(doc)
    assert errors

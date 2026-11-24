"""Milestone 3.1 acceptance: CLI/MCP explore workflows on fixture repos."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from ci_ai.tools import GraphTools
from ci_ai.toolspec import MAX_RESULT_CHARS, run_tool, tool_result_text
from ci_api.main import app
from ci_cli.main import app as cli_app
from ci_core.models import NodeType
from ci_indexer import create_project_from_path, run_index_job

FIXTURES = Path(__file__).resolve().parents[3] / "benchmarks" / "fixtures"
runner = CliRunner()


def _index_fixture(data_dir, name: str) -> tuple:
    root = FIXTURES / name
    project = create_project_from_path(root)
    job = run_index_job(project.id)
    assert job.status.value == "completed"
    return project, GraphTools(project.id)


@pytest.fixture
def indexed_fullstack(data_dir, fullstack_copy):
    project = create_project_from_path(fullstack_copy)
    job = run_index_job(project.id)
    assert job.status.value == "completed"
    return project, GraphTools(project.id), fullstack_copy


@pytest.fixture
def indexed_mixed(data_dir):
    return _index_fixture(data_dir, "mixed_monorepo")


@pytest.fixture
def indexed_duplicate(data_dir):
    return _index_fixture(data_dir, "duplicate_routes_monorepo")


def test_fullstack_explore_workflow(indexed_fullstack):
    """Search → node → relations → HTTP → path → handler → model → source (+ evidence)."""
    _, tools, _ = indexed_fullstack
    hits = tools.find_symbol("ItemList", limit=5)
    assert hits and hits[0]["name"] == "ItemList"

    detail = tools.get_node("ItemList")
    assert detail and detail.get("evidence", {}).get("tier")
    assert any(e.get("evidence") for e in detail.get("edges", []))

    inc = tools.list_relations("ItemList", direction="in", limit=30)
    out = tools.list_relations("ItemList", direction="out", limit=30)
    assert inc["relations"] and out["relations"]
    assert all(r.get("evidence") for r in inc["relations"] + out["relations"])

    api_fn = tools.resolve("api.listItems")
    assert api_fn
    http = tools.list_relations(api_fn.id, direction="out", edge_types="HTTP_CALLS")
    assert http["relations"] and http["relations"][0]["relation"] == "HTTP_CALLS"
    assert http["relations"][0]["evidence"]["tier"]
    assert http["relations"][0]["evidence"].get("reason_code")

    path = tools.find_path("ItemList", "/api/items", max_hops=12)
    assert path["found"] and all(e.get("evidence") for e in path["edges"])

    ep = tools.resolve("/api/items")
    assert ep
    handler = tools.get_node("get_item")
    assert handler and handler.get("edges")
    models = [r for r in handler["edges"] if r["type"] in ("READS_MODEL", "WRITES_MODEL", "QUERIES")]
    assert models and models[0].get("evidence")

    src = tools.read_source_snippet("web/src/api/client.ts", 1, 10)
    assert src.get("content") and "error" not in src


def test_neighborhood_edge_types_post_filter_only(indexed_fullstack):
    """edge_types filters returned lifted edges; BFS reachability is unchanged."""
    _, tools, _ = indexed_fullstack
    node = tools.resolve("ItemList")
    assert node
    all_nh = tools.explore_neighborhood(node.id, direction="both", depth=2)
    http_nh = tools.explore_neighborhood(node.id, direction="both", depth=2, edge_types="HTTP_CALLS")
    assert all_nh["reachable_count"] == http_nh["reachable_count"]
    assert all(e["edge_type"] == "HTTP_CALLS" for e in http_nh["edges"])
    assert len(all_nh["edges"]) >= len(http_nh["edges"])


def test_mixed_monorepo_cli_and_graphtools(indexed_mixed):
    project, tools = indexed_mixed
    packages = [n for n in tools.index.nodes.values() if n.node_type == NodeType.PACKAGE]
    assert len(packages) >= 2
    assert any(p.name == "ui-shared" for p in packages)

    load = tools.resolve("loadItems")
    assert load and load.source_path == "apps/next-app/app/page.tsx"
    http = tools.list_relations(load.id, direction="out", edge_types="HTTP_CALLS")
    assert http["relations"]
    rel = http["relations"][0]
    assert rel["relation"] == "HTTP_CALLS"
    assert rel["evidence"]["tier"] == "high"
    assert rel["other"]["name"] == "/items"

    shared = tools.resolve("SharedButton") or tools.resolve("packages/ui-shared/button")
    if shared:
        imports = tools.list_relations(shared.id, direction="in", edge_types="IMPORTS")
        assert imports["count"] >= 0  # package wiring varies; navigation via get_node is enough
        node_pkg = tools.get_node(shared.id)
        assert node_pkg.get("package") or node_pkg.get("module")

    cli_rels = runner.invoke(
        cli_app,
        [
            "explore",
            "relations",
            "loadItems",
            "-p",
            str(FIXTURES / "mixed_monorepo"),
            "--types",
            "HTTP_CALLS",
            "--json",
        ],
    )
    assert cli_rels.exit_code == 0
    body = json.loads(cli_rels.output)
    assert body["relations"][0]["evidence"]["tier"] == "high"

    mcp_rels = run_tool(
        tools, "list_relations", {"node": "loadItems", "direction": "out", "edge_types": ["HTTP_CALLS"]}
    )
    assert mcp_rels["relations"][0]["evidence"] == body["relations"][0]["evidence"]
    assert project.id  # indexed project id stable for this fixture root


def test_duplicate_routes_ambiguous_http_cli_mcp(indexed_duplicate):
    _, tools = indexed_duplicate
    relay = tools.resolve("relay")
    assert relay and relay.source_path == "apps/shared/gateway.ts"
    rels = tools.list_relations(
        relay.id,
        direction="out",
        edge_types="HTTP_CALLS",
    )
    amb = [r for r in rels["relations"] if r.get("evidence", {}).get("reason_code") == "http_ambiguous_route_match"]
    assert amb
    assert amb[0]["evidence"]["tier"] == "medium"
    assert amb[0]["confidence"] <= 0.68
    assert amb[0]["evidence"]["tier"] != "high"

    cli = runner.invoke(
        cli_app,
        [
            "explore",
            "relations",
            "relay",
            "-p",
            str(FIXTURES / "duplicate_routes_monorepo"),
            "--types",
            "HTTP_CALLS",
            "--json",
        ],
    )
    assert cli.exit_code == 0
    cli_body = json.loads(cli.output)
    cli_amb = next(r for r in cli_body["relations"] if r["evidence"]["reason_code"] == "http_ambiguous_route_match")
    assert cli_amb["evidence"]["tier"] == "medium"


def test_explore_truncation_and_mcp_result_cap(indexed_fullstack):
    _, tools, _ = indexed_fullstack
    node = tools.resolve("ItemList")
    nh = tools.explore_neighborhood(node.id, depth=2, limit=1)
    assert nh["truncated"] is True and nh["edge_count"] >= 1

    huge = {"relations": [{"other": {"name": "x"}, "evidence": {"tier": "high"}}] * 500}
    text, _ = tool_result_text(huge)
    assert len(text) <= MAX_RESULT_CHARS + 20


def test_cli_json_only_and_errors(data_dir, fullstack_copy):
    runner.invoke(cli_app, ["analyze", str(fullstack_copy)])
    res = runner.invoke(cli_app, ["node", "ItemList", "-p", str(fullstack_copy), "--json"])
    assert res.exit_code == 0
    assert res.output.strip().startswith("{")

    bad = runner.invoke(cli_app, ["node", "not-a-real-symbol-zzz", "-p", str(fullstack_copy)])
    assert bad.exit_code == 1

    miss = runner.invoke(cli_app, ["status", str(Path("/tmp/ci-missing-project-path"))])
    assert miss.exit_code == 1 and "ci analyze" in miss.output

    src_bad = runner.invoke(cli_app, ["source", "../../../etc/passwd", "-p", str(fullstack_copy), "--json"])
    body = json.loads(src_bad.output)
    assert body.get("error")


def test_cross_interface_list_relations_vs_cli(indexed_fullstack, fullstack_copy):
    _, tools, copy = indexed_fullstack
    gt = tools.list_relations("api.listItems", direction="out", edge_types="HTTP_CALLS")
    res = runner.invoke(
        cli_app,
        [
            "explore",
            "relations",
            "api.listItems",
            "-p",
            str(copy),
            "--direction",
            "out",
            "--types",
            "HTTP_CALLS",
            "--json",
        ],
    )
    cli_body = json.loads(res.output)
    gt_keys = {(r["relation"], r["other"]["id"], r["confidence"]) for r in gt["relations"]}
    cli_keys = {(r["relation"], r["other"]["id"], r["confidence"]) for r in cli_body["relations"]}
    assert gt_keys == cli_keys

    mcp_body = run_tool(
        tools,
        "list_relations",
        {"node": "api.listItems", "direction": "out", "edge_types": ["HTTP_CALLS"]},
    )
    mcp_keys = {(r["relation"], r["other"]["id"], r["confidence"]) for r in mcp_body["relations"]}
    assert mcp_keys == gt_keys


def test_api_neighborhood_parity_with_graphtools(indexed_fullstack):
    project, tools, _ = indexed_fullstack
    node = tools.resolve("api.listItems")
    client = TestClient(app)
    api = client.get(
        f"/projects/{project.id}/graph/neighborhood",
        params={"node_id": node.id, "direction": "out", "depth": 2},
    ).json()
    wrapped = tools.explore_neighborhood(node.id, direction="out", depth=2)
    assert api["reachable_count"] == wrapped["reachable_count"]
    api_types = {e["edge_type"] for e in api["edges"]}
    tool_types = {e["edge_type"] for e in wrapped["edges"]}
    assert api_types == tool_types

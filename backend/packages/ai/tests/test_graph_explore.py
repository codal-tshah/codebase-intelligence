from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from ci_ai.tools import GraphTools, parse_relation_edge_types
from ci_ai.toolspec import run_tool
from ci_api.main import app
from ci_cli.main import app as cli_app
from ci_core.insights import neighborhood_subgraph
from ci_indexer import create_project_from_path, run_index_job

runner = CliRunner()


@pytest.fixture
def indexed_fullstack(data_dir, fullstack_copy):
    project = create_project_from_path(fullstack_copy)
    job = run_index_job(project.id)
    assert job.status.value == "completed"
    return project, GraphTools(project.id)


def test_parse_relation_edge_types_rejects_unknown():
    allowed, invalid = parse_relation_edge_types("CALLS,NOT_A_REAL_EDGE")
    assert allowed is None and "NOT_A_REAL_EDGE" in invalid


def test_list_relations_http_and_evidence(indexed_fullstack):
    _, tools = indexed_fullstack
    rels = tools.list_relations("api.listItems", direction="out", edge_types="HTTP_CALLS", limit=20)
    assert "error" not in rels
    assert rels["center"]["name"] == "api.listItems"
    http = [r for r in rels["relations"] if r["relation"] == "HTTP_CALLS"]
    assert http
    assert http[0].get("evidence", {}).get("tier")
    assert http[0].get("confidence") is not None


def test_explore_neighborhood_matches_api(indexed_fullstack, fullstack_copy):
    project, tools = indexed_fullstack
    node = tools.resolve("ItemList")
    assert node is not None
    api = TestClient(app).get(
        f"/projects/{project.id}/graph/neighborhood",
        params={"node_id": node.id, "direction": "both", "depth": 2},
    )
    assert api.status_code == 200
    via_tools = tools.explore_neighborhood(node.id, direction="both", depth=2)
    api_edges = {(e["source"], e["target"], e["edge_type"]) for e in api.json()["edges"]}
    tool_edges = {(e["source"], e["target"], e["edge_type"]) for e in via_tools["edges"]}
    assert api_edges == tool_edges
    assert via_tools["reachable_count"] == api.json()["reachable_count"]


def test_neighborhood_subgraph_parity_direct(indexed_fullstack):
    _, tools = indexed_fullstack
    node = tools.resolve("get_item")
    assert node
    direct = neighborhood_subgraph(tools.index, node.id, direction="out", depth=1)
    wrapped = tools.explore_neighborhood(node.name, direction="out", depth=1)
    assert direct["reachable_count"] == wrapped["reachable_count"]


def test_find_path_max_hops_and_evidence(indexed_fullstack):
    _, tools = indexed_fullstack
    result = tools.find_path("ItemList", "/api/items", max_hops=12)
    assert result.get("found") is True
    assert result.get("edges")
    assert result["edges"][0].get("evidence")


def test_get_callers_include_evidence(indexed_fullstack):
    _, tools = indexed_fullstack
    target = tools.resolve("api.listItems")
    assert target
    callers = tools.get_callers(target.id)
    assert callers
    assert callers[0].get("evidence", {}).get("tier")


def test_mcp_tools_explore_and_relations(indexed_fullstack):
    _, tools = indexed_fullstack
    nh = run_tool(tools, "explore_neighborhood", {"node": "ItemList", "depth": 2, "limit": 50})
    assert nh.get("center", {}).get("name") == "ItemList"
    rels = run_tool(
        tools, "list_relations", {"node": "api.listItems", "direction": "out", "edge_types": ["HTTP_CALLS"]}
    )
    assert rels.get("relations")


def test_cli_explore_json_contract(data_dir, fullstack_copy):
    runner.invoke(cli_app, ["analyze", str(fullstack_copy)])
    for cmd in (
        ["node", "ItemList", "-p", str(fullstack_copy), "--json"],
        ["explore", "neighborhood", "ItemList", "-p", str(fullstack_copy), "--json"],
        ["explore", "relations", "api.listItems", "-p", str(fullstack_copy), "--types", "HTTP_CALLS", "--json"],
        ["path", "ItemList", "/api/items", "-p", str(fullstack_copy), "--json"],
        ["refs", "get_item", "-p", str(fullstack_copy), "--json"],
        ["source", "web/src/api/client.ts", "-p", str(fullstack_copy), "--start", "1", "--end", "5", "--json"],
    ):
        res = runner.invoke(cli_app, cmd)
        assert res.exit_code == 0, res.output
        body = json.loads(res.output)
        assert isinstance(body, dict)


def test_list_relations_invalid_node(indexed_fullstack):
    _, tools = indexed_fullstack
    assert tools.list_relations("definitely-not-a-symbol-xyz")["error"]

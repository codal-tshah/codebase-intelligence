from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ci_ai.tools import GraphTools
from ci_core.models import NodeRecord, NodeType


@dataclass
class ResolveResult:
    status: str  # ok | not_found | ambiguous
    node: NodeRecord | None = None
    candidates: list[dict[str, Any]] | None = None
    message: str | None = None


def _matches_spec(node: NodeRecord, spec: dict[str, Any]) -> bool:
    if spec.get("type") and node.node_type.value != spec["type"]:
        return False
    if spec.get("name") and node.name != spec["name"]:
        return False
    path = spec.get("path")
    if path and (node.source_path or "") != path.replace("\\", "/"):
        return False
    qn = spec.get("qualified_name")
    if qn and (node.qualified_name or "") != qn:
        return False
    line = spec.get("line")
    return not (line is not None and node.start_line != line)


def resolve_entity(tools: GraphTools, spec: dict[str, Any]) -> ResolveResult:
    """Resolve assertion entity spec to a single node (strict before fuzzy)."""
    if not spec:
        return ResolveResult(status="not_found", message="empty entity spec")

    index = tools.index
    if spec.get("id"):
        node = index.nodes.get(spec["id"])
        if node is None:
            return ResolveResult(status="not_found", message=f"unknown id {spec['id']!r}")
        return ResolveResult(status="ok", node=node)

    if spec.get("qualified_name"):
        matches = [n for n in index.nodes.values() if n.qualified_name == spec["qualified_name"]]
        if len(matches) == 1:
            return ResolveResult(status="ok", node=matches[0])
        if len(matches) > 1:
            return ResolveResult(status="ambiguous", candidates=[{"id": m.id, "name": m.name} for m in matches])
        return ResolveResult(status="not_found", message=f"no qualified_name {spec['qualified_name']!r}")

    path = spec.get("path")
    if path:
        path = path.replace("\\", "/")
        matches = [n for n in index.nodes.values() if n.source_path == path]
        if spec.get("line") is not None:
            matches = [n for n in matches if n.start_line == spec["line"]]
        if spec.get("name"):
            matches = [n for n in matches if n.name == spec["name"]]
        if spec.get("type"):
            matches = [n for n in matches if n.node_type.value == spec["type"]]
        if len(matches) == 1:
            return ResolveResult(status="ok", node=matches[0])
        if len(matches) > 1:
            return ResolveResult(
                status="ambiguous",
                candidates=[{"id": m.id, "name": m.name, "line": m.start_line} for m in matches[:8]],
            )

    if spec.get("name") and spec.get("type"):
        matches = [n for n in index.nodes.values() if n.name == spec["name"] and n.node_type.value == spec["type"]]
        if path:
            matches = [n for n in matches if n.source_path == path]
        if len(matches) == 1:
            return ResolveResult(status="ok", node=matches[0])
        if len(matches) > 1:
            return ResolveResult(
                status="ambiguous",
                candidates=[{"id": n.id, "path": n.source_path, "name": n.name} for n in matches[:8]],
            )

    query = spec.get("resolve") or spec.get("name")
    if query:
        node, ambiguous = tools.resolve_node(str(query))
        if ambiguous:
            return ResolveResult(status="ambiguous", candidates=ambiguous)
        if path and node and (node.source_path or "") != path:
            return ResolveResult(
                status="not_found",
                message=f"resolved {query!r} but path mismatch (got {node.source_path!r})",
            )
        if node and _matches_spec(node, spec):
            return ResolveResult(status="ok", node=node)
        if node and not any(k in spec for k in ("path", "type", "line", "qualified_name")):
            return ResolveResult(status="ok", node=node)
        if node:
            return ResolveResult(
                status="not_found",
                message=f"resolved {query!r} to {node.name} but spec constraints not met",
            )
        return ResolveResult(status="not_found", message=f"no node for {query!r}")

    return ResolveResult(status="not_found", message="insufficient entity spec")


def resolve_endpoint(tools: GraphTools, spec: dict[str, Any]) -> ResolveResult:
    if spec.get("type") == "Endpoint" or spec.get("name", "").startswith("/"):
        name = spec.get("name", "")
        matches = [n for n in tools.index.nodes.values() if n.node_type == NodeType.ENDPOINT and n.name == name]
        if spec.get("methods"):
            want = set(spec["methods"])
            matches = [n for n in matches if want.intersection(set(n.properties.get("methods") or []))]
        path = spec.get("path") or spec.get("source_path")
        if path:
            path = path.replace("\\", "/")
            matches = [n for n in matches if (n.source_path or "") == path]
        line = spec.get("line")
        if line is not None:
            matches = [n for n in matches if n.start_line == line]
        if len(matches) == 1:
            return ResolveResult(status="ok", node=matches[0])
        if len(matches) > 1:
            return ResolveResult(
                status="ambiguous",
                candidates=[
                    {
                        "id": m.id,
                        "methods": m.properties.get("methods"),
                        "path": m.source_path,
                    }
                    for m in matches
                ],
            )
    return resolve_entity(tools, spec)

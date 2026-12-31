from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from ci_core.db import GraphStore
from ci_core.evidence import classify_edge, classify_http_call_record, classify_node
from ci_core.insights import (
    DEPENDENCY_EDGES,
    GraphIndex,
    build_tour,
    describe_endpoint,
    find_path,
    impact_for_request,
    list_endpoints,
    neighborhood_subgraph,
    search_nodes,
)
from ci_core.models import EdgeRecord, EdgeType, NodeRecord, NodeType
from ci_core.serializers import tool_node_brief
from ci_core.source import resolve_source_path
from ci_security import sanitize_for_llm


def _brief(n: NodeRecord) -> dict[str, Any]:
    return tool_node_brief(n)


# Dependency edges plus CONTAINS for package/module hierarchy in relation lists.
RELATION_EDGE_TYPES: frozenset[EdgeType] = frozenset(DEPENDENCY_EDGES) | frozenset({EdgeType.CONTAINS})


def parse_relation_edge_types(
    raw: str | list[str] | set[str] | None,
) -> tuple[frozenset[EdgeType] | None, list[str]]:
    """Parse comma-separated or list edge type names; return (allowed set, invalid names)."""
    if raw is None:
        return None, []
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",") if p.strip()]
    else:
        parts = [str(p).strip() for p in raw if str(p).strip()]
    if not parts:
        return None, []
    by_value = {e.value: e for e in EdgeType}
    by_name = {e.name: e for e in EdgeType}
    parsed: set[EdgeType] = set()
    invalid: list[str] = []
    for p in parts:
        key = p.replace("-", "_").upper()
        et = by_name.get(key) or by_value.get(p) or by_value.get(p.upper())
        if et is None or et not in RELATION_EDGE_TYPES:
            invalid.append(p)
            continue
        parsed.add(et)
    if invalid:
        return None, invalid
    return frozenset(parsed), []


class GraphTools:
    """Deterministic graph queries used as grounding for the assistant (and callable directly)."""

    def __init__(self, project_id: str):
        self.store = GraphStore(project_id)
        project = self.store.get_project()
        if project is None:
            raise ValueError("project not found")
        self.root = Path(project.root_path)
        self._index: GraphIndex | None = None
        self._allowed: set[str] | None = None

    @property
    def index(self) -> GraphIndex:
        if self._index is None:
            self._index = self.store.load_index()
        return self._index

    @property
    def allowed_paths(self) -> set[str]:
        if self._allowed is None:
            self._allowed = self.store.indexed_paths()
        return self._allowed

    # ---------------------------------------------------------------- lookup

    def resolve(self, query: str) -> NodeRecord | None:
        """A node id, an exact file path, or the best fuzzy match for a name."""
        node, _ambiguous = self.resolve_node(query)
        return node

    def resolve_node(self, query: str) -> tuple[NodeRecord | None, list[dict[str, Any]]]:
        """Resolve query to a node; second value is non-empty when multiple close matches exist."""
        q = (query or "").strip()
        if not q:
            return None, []
        if q in self.index.nodes:
            return self.index.nodes[q], []
        for n in self.index.nodes.values():
            if n.source_path == q and n.node_type in (NodeType.MODULE, NodeType.MIGRATION):
                return n, []
        hits = search_nodes(self.index.nodes.values(), q, limit=5)
        if not hits:
            return None, []
        if len(hits) == 1:
            return hits[0][0], []
        top, second = hits[0][1], hits[1][1]
        if top >= 0.95 or top - second >= 0.12:
            return hits[0][0], []
        cands = [{**_brief(n), "score": score} for n, score in hits[:5]]
        return None, cands

    def _containment_context(self, node_id: str) -> dict[str, Any]:
        module_brief: dict[str, Any] | None = None
        package_brief: dict[str, Any] | None = None
        parent_id = self.index.contains_parent.get(node_id)
        guard = 0
        while parent_id and guard < 64:
            guard += 1
            parent = self.index.nodes.get(parent_id)
            if parent is None:
                break
            if parent.node_type == NodeType.MODULE and module_brief is None:
                module_brief = _brief(parent)
            if parent.node_type == NodeType.PACKAGE and package_brief is None:
                package_brief = _brief(parent)
            parent_id = self.index.contains_parent.get(parent_id)
        return {"module": module_brief, "package": package_brief}

    def _relation_item(self, edge: EdgeRecord, focus_id: str) -> dict[str, Any]:
        other_id = edge.source_id if edge.target_id == focus_id else edge.target_id
        other = self.index.nodes.get(other_id)
        if other is None:
            return {}
        direction = "in" if edge.target_id == focus_id else "out"
        item: dict[str, Any] = {
            "relation": edge.edge_type.value,
            "direction": direction,
            "other": _brief(other),
            "confidence": edge.confidence,
            "extractor": edge.extractor,
            "source_path": edge.source_path,
            "line": edge.properties.get("line") or edge.start_line or other.start_line,
            "evidence": classify_edge(edge),
        }
        if edge.edge_type == EdgeType.HTTP_CALLS:
            item["method"] = edge.properties.get("method")
            item["url"] = edge.properties.get("url") or edge.properties.get("resolved_url")
        return item

    def find_symbol(self, name: str, limit: int = 12, types: set[str] | None = None) -> list[dict]:
        hits = search_nodes(self.index.nodes.values(), name, limit=limit, types=types)
        return [{**_brief(n), "score": score} for n, score in hits]

    def get_node(self, node_id: str) -> dict | None:
        node = self.index.nodes.get(node_id) or self.resolve(node_id)
        if node is not None:
            node_id = node.id
        if not node:
            return None
        edges = [
            *self.index.outgoing.get(node_id, []),
            *self.index.incoming.get(node_id, []),
        ]
        http_calls = []
        for call in node.properties.get("http_calls", [])[:10]:
            if isinstance(call, dict):
                http_calls.append({**call, "evidence": classify_http_call_record(call)})
            else:
                http_calls.append(call)
        return {
            **_brief(node),
            **self._containment_context(node_id),
            "lines": [node.start_line, node.end_line],
            "complexity": node.properties.get("complexity"),
            "tags": node.properties.get("tags", []),
            "role": node.properties.get("role"),
            "http_calls": http_calls,
            "methods": node.properties.get("methods"),
            "route": node.properties.get("route"),
            "confidence": node.confidence,
            "extractor": node.extractor,
            "evidence": classify_node(node),
            "edges": [
                {
                    "type": e.edge_type.value,
                    "source": e.source_id,
                    "target": e.target_id,
                    "other": self.index.nodes[e.target_id if e.source_id == node_id else e.source_id].name,
                    "confidence": e.confidence,
                    "extractor": e.extractor,
                    "source_path": e.source_path,
                    "start_line": e.start_line,
                    "evidence": classify_edge(e),
                }
                for e in edges
                if e.edge_type != EdgeType.CONTAINS
            ][:40],
        }

    def find_references(self, query: str, limit: int = 60) -> dict:
        """Every place that refers to a symbol: callers, importers, renderers, routes, DI, HTTP callers, model access."""
        node = self.index.nodes.get(query) or self.resolve(query)
        if node is None:
            return {"error": f"no node matches {query!r}"}
        refs = []
        for e in self.index.incoming.get(node.id, []):
            if e.edge_type == EdgeType.CONTAINS:
                continue
            src = self.index.nodes[e.source_id]
            refs.append(
                {
                    **_brief(src),
                    "relation": e.edge_type.value,
                    "confidence": e.confidence,
                    "extractor": e.extractor,
                    "line": e.properties.get("line") or e.start_line or src.start_line,
                    "evidence": classify_edge(e),
                }
            )
        refs.sort(key=lambda r: (r["relation"], r.get("path") or "", r.get("line") or 0))
        return {"target": _brief(node), "count": len(refs), "references": refs[:limit]}

    def build_context(
        self,
        query: str,
        max_snippets: int = 6,
        snippet_lines: int = 40,
        *,
        token_budget: int | None = None,
    ) -> dict:
        """One-call context pack for an agent: the node, its source, direct callers/callees with
        their source, models touched and (for endpoints) the end-to-end trace."""
        node = self.index.nodes.get(query) or self.resolve(query)
        if node is None:
            return {"error": f"no node matches {query!r}"}

        def snippet(n: NodeRecord) -> dict | None:
            if not n.source_path or not n.start_line or n.source_path not in self.allowed_paths:
                return None
            end = min(n.end_line or n.start_line + snippet_lines, n.start_line + snippet_lines)
            return {"name": n.name, **self.read_source_snippet(n.source_path, n.start_line, end)}

        out_edges = [e for e in self.index.outgoing.get(node.id, []) if e.edge_type != EdgeType.CONTAINS]
        in_edges = [e for e in self.index.incoming.get(node.id, []) if e.edge_type != EdgeType.CONTAINS]

        def relation_hop(other: NodeRecord, edge: EdgeRecord) -> dict[str, Any]:
            return {
                **_brief(other),
                "relation": edge.edge_type.value,
                "confidence": edge.confidence,
                "extractor": edge.extractor,
                "line": edge.properties.get("line") or edge.start_line or other.start_line,
                "evidence": classify_edge(edge),
            }

        caller_edges = [e for e in in_edges if e.edge_type in (EdgeType.CALLS, EdgeType.HTTP_CALLS, EdgeType.RENDERS)]
        callee_edges = [e for e in out_edges if e.edge_type in (EdgeType.CALLS, EdgeType.INJECTS, EdgeType.ROUTES_TO)]
        callers = [relation_hop(self.index.nodes[e.source_id], e) for e in caller_edges]
        callees = [relation_hop(self.index.nodes[e.target_id], e) for e in callee_edges]
        models = [
            {
                "name": self.index.nodes[e.target_id].name,
                "access": e.edge_type.value,
                "confidence": e.confidence,
                "extractor": e.extractor,
                "evidence": classify_edge(e),
            }
            for e in out_edges
            if e.edge_type in (EdgeType.READS_MODEL, EdgeType.WRITES_MODEL, EdgeType.QUERIES)
        ]
        related_nodes = [self.index.nodes[e.source_id] for e in caller_edges] + [
            self.index.nodes[e.target_id] for e in callee_edges
        ]
        related = [n for n in {n.id: n for n in related_nodes}.values() if n.id != node.id]
        snippets = [s for s in (snippet(n) for n in related) if s][: max(0, max_snippets - 1)]
        missing_evidence: list[str] = []
        if not node.source_path:
            missing_evidence.append(f"{node.name}: no source_path on node")
        if node.node_type == NodeType.ENDPOINT and not callers:
            missing_evidence.append(f"{node.name}: no HTTP_CALLS or CALLS callers in index (client may be dynamic)")
        char_budget = token_budget * 4 if token_budget and token_budget > 0 else None
        used = 0

        def snippet_text(sn: dict) -> tuple[str | None, str]:
            if "content" in sn:
                return "content", sn.get("content") or ""
            if "text" in sn:
                return "text", sn.get("text") or ""
            return None, ""

        def snippet_chars_in_context(snippets_out: list[dict], primary: dict | None) -> int:
            total = 0
            for sn in [primary, *snippets_out]:
                if not sn:
                    continue
                _, text = snippet_text(sn)
                total += len(text)
            return total

        def fit_snippet(sn: dict) -> dict:
            nonlocal used
            if char_budget is None:
                return sn
            if sn.get("error"):
                missing_evidence.append(f"{sn.get('name', '?')}: {sn['error']}")
                return sn
            key, text = snippet_text(sn)
            if key is None:
                missing_evidence.append(f"{sn.get('name', '?')}: no source snippet text")
                return sn
            remain = char_budget - used
            if remain <= 0:
                missing_evidence.append(f"{sn.get('name', '?')}: omitted (token_budget)")
                return {**sn, key: "", "truncated": True}
            if not text:
                return sn
            if len(text) <= remain:
                used += len(text)
                return sn
            missing_evidence.append(f"{sn.get('name', '?')}: source truncated to fit token_budget")
            trimmed = {**sn, key: text[:remain], "truncated": True}
            used += len(trimmed[key])
            return trimmed

        src = snippet(node)
        if src:
            src = fit_snippet(src)
        snippets = [fit_snippet(s) for s in snippets]
        context: dict = {
            "node": self.get_node(node.id),
            "source": src,
            "callers": callers[:20],
            "callees": callees[:20],
            "models": models[:20],
            "related_source": snippets,
            "missing_evidence": missing_evidence,
        }
        if token_budget is not None and token_budget > 0:
            context["token_budget"] = token_budget
            context["snippet_chars_used"] = snippet_chars_in_context(snippets, src)
            context["snippet_char_budget"] = char_budget
        if node.node_type == NodeType.ENDPOINT:
            context["trace"] = self.trace_endpoint(node.id)
        if node.properties.get("job"):
            context["job"] = node.properties["job"]
        return context

    def list_relations(
        self,
        query: str,
        *,
        direction: str = "both",
        edge_types: str | list[str] | set[str] | None = None,
        limit: int = 60,
    ) -> dict[str, Any]:
        """Incoming/outgoing graph relations with evidence (optional edge-type filter)."""
        limit = max(1, min(200, limit))
        direction = (direction or "both").lower()
        if direction not in {"in", "out", "both"}:
            return {"error": "direction must be in, out, or both"}
        allowed, invalid = parse_relation_edge_types(edge_types)
        if invalid:
            return {"error": "invalid edge types", "invalid_types": invalid}
        node, ambiguous = self.resolve_node(query)
        if ambiguous:
            return {"error": f"ambiguous match for {query!r}", "candidates": ambiguous}
        if node is None:
            return {"error": f"no node matches {query!r}"}

        type_filter = allowed or RELATION_EDGE_TYPES
        collected: list[EdgeRecord] = []
        if direction in ("in", "both"):
            for e in self.index.incoming.get(node.id, []):
                if e.edge_type in type_filter:
                    collected.append(e)
        if direction in ("out", "both"):
            for e in self.index.outgoing.get(node.id, []):
                if e.edge_type in type_filter:
                    collected.append(e)

        collected.sort(
            key=lambda e: (
                e.edge_type.value,
                self.index.nodes[e.source_id if e.target_id == node.id else e.target_id].name,
                e.source_path or "",
                e.start_line or 0,
            )
        )
        total = len(collected)
        truncated = total > limit
        relations = [r for e in collected[:limit] if (r := self._relation_item(e, node.id))]
        return {
            "center": {**_brief(node), "evidence": classify_node(node), "confidence": node.confidence},
            "direction": direction,
            "edge_types": sorted(t.value for t in type_filter) if allowed else None,
            "relations": relations,
            "count": total,
            "truncated": truncated,
        }

    def explore_neighborhood(
        self,
        query: str,
        *,
        direction: str = "both",
        depth: int = 1,
        edge_types: str | list[str] | set[str] | None = None,
        limit: int = 80,
    ) -> dict[str, Any]:
        """Bounded dependency neighborhood (same lifting as the API explore neighborhood)."""
        limit = max(1, min(200, limit))
        depth = max(1, min(3, depth))
        direction = (direction or "both").lower()
        if direction not in {"in", "out", "both"}:
            return {"error": "direction must be in, out, or both"}
        allowed, invalid = parse_relation_edge_types(edge_types)
        if invalid:
            return {"error": "invalid edge types", "invalid_types": invalid}

        node, ambiguous = self.resolve_node(query)
        if ambiguous:
            return {"error": f"ambiguous match for {query!r}", "candidates": ambiguous}
        if node is None:
            return {"error": f"no node matches {query!r}"}

        nh = neighborhood_subgraph(self.index, node.id, direction=direction, depth=depth)
        if nh.get("error"):
            return nh

        type_filter: set[str] | None = None
        if allowed is not None:
            type_filter = {t.value for t in allowed}

        edges = nh.get("edges", [])
        if type_filter is not None:
            edges = [e for e in edges if e.get("edge_type") in type_filter]
        total_edges = len(edges)
        truncated = total_edges > limit
        edges = edges[:limit]

        nodes_out = []
        for nid in nh.get("reachable_ids", [])[: min(len(nh.get("reachable_ids", [])), 120)]:
            n = self.index.nodes.get(nid)
            if n is not None:
                nodes_out.append(_brief(n))

        center = nh.get("center") or {}
        center = {
            **center,
            **self._containment_context(node.id),
            "evidence": classify_node(node),
            "confidence": node.confidence,
        }
        return {
            "center": center,
            "direction": nh.get("direction"),
            "depth": nh.get("depth"),
            "reachable_count": nh.get("reachable_count"),
            "nodes": nodes_out,
            "edges": edges,
            "neighbors_in": nh.get("neighbors_in", []),
            "neighbors_out": nh.get("neighbors_out", []),
            "edge_count": total_edges,
            "truncated": truncated,
        }

    def _neighbours(self, node_id: str, edge_type: EdgeType, *, incoming: bool) -> list[dict]:
        nid = node_id
        if nid not in self.index.nodes:
            resolved = self.resolve(node_id)
            if resolved is None:
                return []
            nid = resolved.id
        direction = "in" if incoming else "out"
        payload = self.list_relations(nid, direction=direction, edge_types={edge_type.value}, limit=80)
        if payload.get("error"):
            return []
        out: list[dict] = []
        for rel in payload.get("relations", []):
            other = rel.get("other") or {}
            out.append(
                {
                    "id": other.get("id"),
                    "name": other.get("name"),
                    "path": other.get("path"),
                    "line": rel.get("line") or other.get("line"),
                    "relation": rel.get("relation"),
                    "confidence": rel.get("confidence"),
                    "extractor": rel.get("extractor"),
                    "evidence": rel.get("evidence"),
                }
            )
        return out

    def get_callers(self, node_id: str) -> list[dict]:
        return self._neighbours(node_id, EdgeType.CALLS, incoming=True)

    def get_callees(self, node_id: str) -> list[dict]:
        return self._neighbours(node_id, EdgeType.CALLS, incoming=False)

    # ------------------------------------------------------------ flows

    def trace_endpoint(self, route: str) -> dict:
        needle = route.strip().strip("/").lower()
        endpoints = [n for n in self.index.nodes.values() if n.node_type == NodeType.ENDPOINT]
        matches = [n for n in endpoints if n.id == route] or [
            n for n in endpoints if needle and needle in n.name.lower().strip("/")
        ]
        if not matches:
            return {"error": "endpoint not found", "route": route}
        matches.sort(key=lambda n: (n.name.strip("/").lower() != needle, len(n.name)))
        ep = matches[0]
        chain = [{"type": "endpoint", "id": ep.id, "name": ep.name, "path": ep.source_path, "line": ep.start_line}]
        seen = {ep.id}
        frontier = [ep.id]
        follow = {
            EdgeType.ROUTES_TO,
            EdgeType.CALLS,
            EdgeType.READS_MODEL,
            EdgeType.WRITES_MODEL,
            EdgeType.DEPENDS_ON,
            EdgeType.INJECTS,
        }
        for _ in range(3):
            nxt: list[str] = []
            for cur in frontier:
                for e in self.index.outgoing.get(cur, []):
                    if e.edge_type in follow and e.target_id not in seen:
                        seen.add(e.target_id)
                        node = self.index.nodes[e.target_id]
                        chain.append(
                            {
                                "type": node.node_type.value.lower(),
                                "relation": e.edge_type.value,
                                "id": node.id,
                                "name": node.name,
                                "path": node.source_path,
                                "line": node.start_line,
                                "confidence": e.confidence,
                                "extractor": e.extractor,
                                "evidence": classify_edge(e),
                            }
                        )
                        nxt.append(node.id)
            frontier = nxt
        return {
            "route": ep.name,
            "methods": ep.properties.get("methods"),
            "chain": chain[:30],
            "others": [m.name for m in matches[1:6]],
        }

    def endpoints(self, query: str | None = None, limit: int = 60) -> list[dict]:
        return list_endpoints(self.index, query=query)[:limit]

    def endpoint_details(self, route: str, method: str | None = None) -> dict:
        """Best-matching endpoint with handler, guards, callers (frontend), models and a call chain."""
        from ci_core.analysis import match_endpoint

        eps = [n for n in self.index.nodes.values() if n.node_type == NodeType.ENDPOINT]
        node = self.index.nodes.get(route)
        if node is None or node.node_type != NodeType.ENDPOINT:
            hit = match_endpoint(route, method, eps)
            node = hit[0] if hit is not None else None
        if node is None:
            trace = self.trace_endpoint(route)
            return trace
        details = describe_endpoint(self.index, node)
        details["chain"] = self.trace_endpoint(node.id)["chain"] if node else []
        return details

    def models(self, limit: int = 80) -> list[dict]:
        """ORM models with fields, relations, and the code that reads/writes them."""
        out = []
        for m in sorted(
            (n for n in self.index.nodes.values() if n.node_type == NodeType.MODEL),
            key=lambda n: (-self.index.fan_in(n.id), n.name),
        )[:limit]:
            fields, relations, readers, writers = [], [], set(), set()
            for e in self.index.outgoing.get(m.id, []):
                target = self.index.nodes[e.target_id]
                if e.edge_type == EdgeType.CONTAINS and target.node_type == NodeType.FIELD:
                    fields.append(f"{target.name}: {target.properties.get('field_type', '')}")
                elif e.edge_type == EdgeType.FK_TO:
                    relations.append(
                        {
                            "to": target.name,
                            "to_id": target.id,
                            "field": e.properties.get("field"),
                            "relation": e.properties.get("relation"),
                        }
                    )
            for e in self.index.incoming.get(m.id, []):
                src = self.index.nodes[e.source_id].name
                if e.edge_type == EdgeType.READS_MODEL:
                    readers.add(src)
                elif e.edge_type == EdgeType.WRITES_MODEL:
                    writers.add(src)
            out.append(
                {
                    **_brief(m),
                    "table": m.properties.get("table") or m.properties.get("table_guess"),
                    "fields": fields[:40],
                    "relations": relations,
                    "read_by": sorted(readers)[:20],
                    "written_by": sorted(writers)[:20],
                }
            )
        return out

    def jobs(self) -> list[dict]:
        """Background/scheduled jobs and management commands with the models they write."""
        from ci_core.views.jobs import job_data_access, job_nodes

        out = []
        for j in job_nodes(self.index):
            reads, writes = job_data_access(self.index, j.id)
            out.append({**_brief(j), **j.properties["job"], "writes": writes, "reads": reads})
        return out

    def suggestions(self, limit: int = 40) -> list[dict]:
        """Optimization and reuse leads: hubs, large functions, duplicates, cycles, scattered writes, unused code."""
        from ci_core.suggestions import suggest

        return suggest(self.index, limit=limit)

    def overview(self) -> dict:
        project = self.store.get_project()
        project_node = next((n for n in self.index.nodes.values() if n.node_type == NodeType.PROJECT), None)
        counts: dict[str, int] = {}
        for n in self.index.nodes.values():
            counts[n.node_type.value] = counts.get(n.node_type.value, 0) + 1
        return {
            "name": project.name if project else None,
            "frameworks": project.framework if project else None,
            "summary": project_node.properties.get("summary") if project_node else None,
            "languages": project_node.properties.get("languages") if project_node else None,
            "counts": counts,
            "tour": [{"order": s["order"], "title": s["title"], "description": s["description"]} for s in self.tour()],
        }

    def list_models_for_view(self, view_name: str) -> list[dict]:
        hits = search_nodes(
            self.index.nodes.values(),
            view_name,
            types={NodeType.FUNCTION.value, NodeType.CLASS.value},
            limit=5,
        )
        models = []
        for view, _ in hits:
            for e in self.index.outgoing.get(view.id, []):
                if e.edge_type in (EdgeType.READS_MODEL, EdgeType.WRITES_MODEL):
                    model = self.index.nodes[e.target_id]
                    models.append(
                        {
                            "view": view.name,
                            "model": model.name,
                            "model_id": model.id,
                            "access": "write" if e.edge_type == EdgeType.WRITES_MODEL else "read",
                            "path": model.source_path,
                        }
                    )
        return models

    def find_path(self, source_query: str, target_query: str, *, max_hops: int = 12) -> dict:
        max_hops = max(1, min(30, max_hops))
        a, amb_a = self.resolve_node(source_query)
        b, amb_b = self.resolve_node(target_query)
        if amb_a:
            return {"found": False, "reason": "ambiguous source", "candidates": amb_a}
        if amb_b:
            return {"found": False, "reason": "ambiguous target", "candidates": amb_b}
        if a is None or b is None:
            return {"found": False, "reason": "could not resolve one of the endpoints"}
        result = find_path(self.index, a.id, b.id, max_hops=max_hops)
        result["source"] = _brief(a)
        result["target"] = _brief(b)
        result["max_hops"] = max_hops
        result["steps"] = [
            {
                "id": nid,
                "name": self.index.nodes[nid].name,
                "type": self.index.nodes[nid].node_type.value,
                "path": self.index.nodes[nid].source_path,
                "line": self.index.nodes[nid].start_line,
            }
            for nid in result.get("node_ids", [])
        ]
        return result

    def impact_of(self, query: str, depth: int = 3) -> dict:
        """What breaks if `query` (a symbol name or file path) changes?"""
        q = query.strip().replace("\\", "/")
        files: list[str] = []
        node_ids: list[str] = []
        if any(n.source_path == q for n in self.index.nodes.values()):
            files = [q]
        else:
            hit = self.resolve(q)
            if hit:
                node_ids = [hit.id]
            else:
                return {"error": f"no node matches {q!r}", "affected": [], "changed": []}
        report = impact_for_request(self.index, files=files, node_ids=node_ids, depth=depth)
        report["affected"] = report["affected"][:25]
        return report

    def tour(self) -> list[dict]:
        return build_tour(self.index)

    # ----------------------------------------------------------- source

    def read_source_snippet(self, path: str, start: int = 1, end: int | None = None) -> dict:
        safe_path = resolve_source_path(self.root, path, self.allowed_paths)
        if safe_path is None:
            return {"error": "path is not an indexed source file"}
        lines = safe_path.read_text(encoding="utf-8", errors="replace").splitlines()
        end = min(end or start + 40, len(lines), start + 200)
        snippet, _ = sanitize_for_llm("\n".join(lines[start - 1 : end]))
        return {"path": path, "start": start, "end": end, "content": snippet}

    def search_code(self, pattern: str, limit: int = 20) -> list[dict]:
        try:
            proc = subprocess.run(
                ["rg", "--json", "-n", "--fixed-strings", pattern, str(self.root)],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return self._python_search(pattern, limit)
        hits = []
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("type") != "match":
                continue
            data = obj.get("data", {})
            path = data.get("path", {}).get("text", "")
            if not path:
                continue
            rel = Path(path).resolve().relative_to(self.root.resolve()).as_posix()
            if rel not in self.allowed_paths:
                continue
            text, _ = sanitize_for_llm(data.get("lines", {}).get("text", "").strip())
            hits.append({"path": rel, "line": data.get("line_number"), "text": text})
            if len(hits) >= limit:
                break
        return hits

    def _python_search(self, pattern: str, limit: int) -> list[dict]:
        rx = re.compile(re.escape(pattern), re.IGNORECASE)
        hits = []
        for rel in sorted(self.allowed_paths):
            path = self.root / rel
            if not path.is_file():
                continue
            for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
                if rx.search(line):
                    text, _ = sanitize_for_llm(line.strip())
                    hits.append({"path": rel, "line": i, "text": text})
                    if len(hits) >= limit:
                        return hits
        return hits

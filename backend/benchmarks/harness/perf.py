from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ci_core.config import project_dir
from ci_core.db import GraphStore, db_path_for_project
from ci_core.insights import compute_impact, find_path, neighborhood_subgraph
from ci_core.models import EdgeType, NodeType


def _read_meta(project_id: str) -> dict[str, Any]:
    meta_path = project_dir(project_id) / "meta.json"
    if not meta_path.is_file():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _count_ambiguous_http(store: GraphStore) -> int:
    index = store.load_index()
    return sum(
        1
        for e in index.edges
        if e.edge_type == EdgeType.HTTP_CALLS and e.properties.get("match_variant") == "ambiguous"
    )


def collect_perf_metrics(
    project_id: str,
    *,
    index_wall_seconds: float,
    job: Any,
    repeat: int = 3,
) -> dict[str, Any]:
    """Graph/load timings for an already-indexed project (does not re-index)."""
    from ci_core.registry import load_registry

    project = next((p for p in load_registry() if p.id == project_id), None)
    store = GraphStore(project_id)
    meta = _read_meta(project_id)
    stats = dict(meta.get("stats") or {})
    db_mb = round(db_path_for_project(project_id).stat().st_size / 1e6, 3)

    index = store.load_index()
    dep = sum(1 for e in index.edges if e.edge_type != EdgeType.CONTAINS)

    loads = []
    for _ in range(repeat):
        t1 = time.perf_counter()
        store.load_index()
        loads.append((time.perf_counter() - t1) * 1000)

    code_nodes = sorted(
        n.id for n in index.nodes.values() if n.node_type in (NodeType.FUNCTION, NodeType.CLASS, NodeType.MODULE)
    )
    path_ms = None
    nh_ms = None
    impact_ms = None
    if len(code_nodes) >= 2:
        a, b = code_nodes[0], code_nodes[-1]
        t2 = time.perf_counter()
        find_path(index, a, b)
        path_ms = round((time.perf_counter() - t2) * 1000, 2)
        t3 = time.perf_counter()
        neighborhood_subgraph(index, code_nodes[len(code_nodes) // 2], depth=2)
        nh_ms = round((time.perf_counter() - t3) * 1000, 2)
        t4 = time.perf_counter()
        compute_impact(index, [code_nodes[0]], depth=3)
        impact_ms = round((time.perf_counter() - t4) * 1000, 2)

    return {
        "project_id": project_id,
        "commit_sha": project.commit_sha if project else None,
        "index_wall_seconds": index_wall_seconds,
        "job_status": job.status.value,
        "job_error": job.error,
        "files_indexed": meta.get("indexed_files") or stats.get("files"),
        "files_parsed_stats": stats.get("files"),
        "warnings_count": len(meta.get("warnings") or []),
        "warnings_sample": (meta.get("warnings") or [])[:5],
        "nodes": len(index.nodes),
        "edges": len(index.edges),
        "dependency_edges": dep,
        "http_calls": stats.get("http_calls"),
        "http_linked": stats.get("http_linked") or stats.get("linked"),
        "http_unresolved": stats.get("http_unresolved") or stats.get("unresolved"),
        "http_external": stats.get("http_external") or stats.get("external"),
        "http_ambiguous_edges": _count_ambiguous_http(store),
        "sqlite_db_mb": db_mb,
        "load_index_ms_median": round(sorted(loads)[len(loads) // 2], 2) if loads else None,
        "find_path_ms": path_ms,
        "neighborhood_ms": nh_ms,
        "impact_ms": impact_ms,
        "memory_mb_peak": None,
    }


def measure_index_and_graph(
    root: Path,
    *,
    project_id: str | None = None,
    repeat: int = 3,
) -> dict[str, Any]:
    """Index once and return performance metrics (backward-compatible entry point)."""
    if project_id is not None:
        from ci_core.registry import load_registry

        rec = next((p for p in load_registry() if p.id == project_id), None)
        if rec is None:
            raise ValueError(f"unknown project_id {project_id}")
        store = GraphStore(project_id)
        store.load_index()
        job = type("Job", (), {"status": type("S", (), {"value": "completed"})(), "error": None})()
        return collect_perf_metrics(project_id, index_wall_seconds=0.0, job=job, repeat=repeat)
    from harness.run_repo import index_repo_once

    _pid, _tools, perf = index_repo_once(root)
    return perf

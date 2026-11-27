from __future__ import annotations

import time
from pathlib import Path

from ci_ai.tools import GraphTools
from ci_indexer import create_project_from_path, run_index_job
from harness.perf import collect_perf_metrics


def index_repo_once(root: Path) -> tuple[str, GraphTools, dict]:
    """Create project, run one index job, return tools and performance metrics."""
    t0 = time.perf_counter()
    project = create_project_from_path(root)
    job = run_index_job(project.id)
    index_wall_s = round(time.perf_counter() - t0, 3)
    if job.status.value != "completed":
        raise RuntimeError(job.error or f"index failed for {root}")
    perf = collect_perf_metrics(project.id, index_wall_seconds=index_wall_s, job=job)
    return project.id, GraphTools(project.id), perf

from __future__ import annotations

import csv
import json
import random
from pathlib import Path
from typing import Any

from ci_ai.tools import GraphTools
from ci_core.evidence import classify_edge
from ci_core.insights import DEPENDENCY_EDGES

SAMPLE_TYPES = tuple(e.value for e in DEPENDENCY_EDGES)


def sample_edges(
    tools: GraphTools,
    *,
    per_type: int = 15,
    seed: int = 11,
    types: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Export edge rows for manual precision review (unlabeled)."""
    rng = random.Random(seed)
    index = tools.index
    want = set(types or SAMPLE_TYPES)
    rows: list[dict[str, Any]] = []
    for et in want:
        pool = [e for e in index.edges if e.edge_type.value == et]
        rng.shuffle(pool)
        for e in pool[:per_type]:
            src = index.nodes.get(e.source_id)
            tgt = index.nodes.get(e.target_id)
            if not src or not tgt:
                continue
            ev = classify_edge(e)
            rows.append(
                {
                    "edge_id": e.id,
                    "edge_type": e.edge_type.value,
                    "source_id": e.source_id,
                    "source_name": src.name,
                    "source_path": e.source_path or src.source_path,
                    "start_line": e.start_line or src.start_line,
                    "target_id": e.target_id,
                    "target_name": tgt.name,
                    "target_path": tgt.source_path,
                    "confidence": e.confidence,
                    "extractor": e.extractor,
                    "evidence_tier": ev.get("tier"),
                    "evidence_reason_code": ev.get("reason_code"),
                    "evidence_reason": ev.get("reason"),
                    "review_status": "not_reviewed",
                    "reviewer_label": "",
                    "review_notes": "",
                    "match_variant": e.properties.get("match_variant"),
                }
            )
    return rows


def write_samples_jsonl(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, default=str) + "\n")


def write_samples_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def precision_from_labels(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Precision from manually labeled rows only (TP / (TP+FP))."""
    reviewed = [r for r in rows if r.get("reviewer_label") in ("true_positive", "false_positive")]
    tp = sum(1 for r in reviewed if r["reviewer_label"] == "true_positive")
    fp = sum(1 for r in reviewed if r["reviewer_label"] == "false_positive")
    amb = sum(1 for r in rows if r.get("reviewer_label") == "ambiguous")
    pending = sum(1 for r in rows if r.get("review_status") == "not_reviewed" or not r.get("reviewer_label"))
    denom = tp + fp
    return {
        "reviewed_count": len(reviewed),
        "true_positive": tp,
        "false_positive": fp,
        "ambiguous_labeled": amb,
        "not_reviewed": pending,
        "precision": round(tp / denom, 4) if denom else None,
        "note": "Precision uses manually labeled TP/(TP+FP) only; not recall.",
    }

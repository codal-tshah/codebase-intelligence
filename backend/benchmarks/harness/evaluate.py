from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ci_ai.tools import GraphTools
from ci_core.evidence import classify_edge, classify_node
from ci_core.models import EdgeRecord, EdgeType
from harness.resolve_entity import ResolveResult, resolve_endpoint, resolve_entity


@dataclass
class AssertionOutcome:
    id: str
    kind: str
    classification: str
    reviewer_status: str
    status: str  # passed | failed | ambiguous | unsupported | optional_skipped | not_verified
    message: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


def _edge_between(
    index,
    source_id: str,
    target_id: str,
    edge_type: str,
    *,
    direction: str = "out",
) -> EdgeRecord | None:
    et = EdgeType(edge_type)
    if direction == "in":
        for e in index.incoming.get(target_id, []):
            if e.source_id == source_id and e.edge_type == et:
                return e
    else:
        for e in index.outgoing.get(source_id, []):
            if e.target_id == target_id and e.edge_type == et:
                return e
    if direction == "both":
        hit = _edge_between(index, source_id, target_id, edge_type, direction="out")
        return hit or _edge_between(index, source_id, target_id, edge_type, direction="in")
    return None


def _eval_node_exists(tools: GraphTools, spec: dict, assertion: dict) -> AssertionOutcome:
    base = _outcome_base(assertion)
    entity = spec.get("entity") or spec
    if entity.get("type") == "Endpoint" or str(entity.get("name", "")).startswith("/"):
        res = resolve_endpoint(tools, entity)
    else:
        res = resolve_entity(tools, entity)
    if res.status == "ambiguous":
        base.status = "ambiguous"
        base.message = res.message or "ambiguous entity resolution"
        base.detail["candidates"] = res.candidates
        return base
    if res.status != "ok" or res.node is None:
        base.status = "failed"
        base.message = res.message or "entity not found"
        return base
    base.status = "passed"
    base.detail["node_id"] = res.node.id
    return base


def _eval_negative(tools: GraphTools, spec: dict, assertion: dict) -> AssertionOutcome:
    nested = spec.get("assertion")
    if isinstance(nested, dict):
        inner_kind = nested.get("kind") or spec.get("kind")
        inner_body = nested
    else:
        inner_kind = spec.get("kind")
        inner_body = {k: v for k, v in spec.items() if k not in ("kind", "assertion")}
    wrapped = {**assertion, "kind": inner_kind, "spec": inner_body.get("spec") or inner_body}
    inner = evaluate_one(tools, wrapped)
    base = _outcome_base(assertion)
    if inner.status == "failed":
        base.status = "passed"
        base.message = "expected absence confirmed"
        return base
    if inner.status == "passed":
        base.status = "failed"
        base.message = "negative assertion violated: relationship present"
        base.detail = inner.detail
        return base
    base.status = inner.status
    base.message = inner.message
    base.detail = inner.detail
    return base


def _eval_edge_exists(tools: GraphTools, spec: dict, assertion: dict) -> AssertionOutcome:
    base = _outcome_base(assertion)
    src_spec = spec.get("source") or {}
    tgt_spec = spec.get("target") or {}
    edge_type = (spec.get("edge") or {}).get("type") or spec.get("edge_type")
    direction = (spec.get("edge") or {}).get("direction") or spec.get("direction") or "out"
    if not edge_type:
        base.status = "unsupported"
        base.message = "edge type required"
        return base

    src = resolve_entity(tools, src_spec)
    if src.status == "ambiguous":
        base.status = "ambiguous"
        base.detail["source_candidates"] = src.candidates
        return base
    if src.status != "ok" or src.node is None:
        base.status = "failed"
        base.message = f"source not found: {src.message}"
        return base

    target_any = bool(spec.get("target_any") or tgt_spec.get("any"))
    tgt = resolve_endpoint(tools, tgt_spec) if tgt_spec.get("type") == "Endpoint" else resolve_entity(tools, tgt_spec)
    if tgt.status == "ambiguous" and target_any:
        tgt = ResolveResult(status="ok", node=None)
    elif tgt.status == "ambiguous":
        base.status = "ambiguous"
        base.detail["target_candidates"] = tgt.candidates
        return base
    if tgt.status != "ok" and not target_any:
        base.status = "failed"
        base.message = f"target not found: {tgt.message}"
        return base

    if target_any:
        et = EdgeType(edge_type)
        candidates = []
        pool = (
            tools.index.outgoing.get(src.node.id, [])
            if direction != "in"
            else tools.index.incoming.get(src.node.id, [])
        )
        for e in pool:
            if direction == "in":
                if e.target_id != src.node.id:
                    continue
            elif e.source_id != src.node.id:
                continue
            if e.edge_type != et:
                continue
            candidates.append(e)
        edge = None
        evidence_spec = spec.get("evidence")
        for e in candidates:
            if not evidence_spec:
                edge = e
                break
            ev = classify_edge(e)
            tier_ok = not evidence_spec.get("tier") or ev.get("tier") == evidence_spec["tier"]
            code_ok = not evidence_spec.get("reason_code") or ev.get("reason_code") == evidence_spec["reason_code"]
            if tier_ok and code_ok:
                edge = e
                break
        if edge is None:
            base.status = "failed"
            base.message = f"no matching {edge_type} from {src.node.name} with evidence constraints"
            base.detail = {"candidates": len(candidates)}
            return base
        tgt_node = tools.index.nodes.get(edge.target_id if direction != "in" else edge.source_id)
        base.status = "passed"
        base.detail = {
            "edge_id": edge.id,
            "source_id": src.node.id,
            "target_id": tgt_node.id if tgt_node else edge.target_id,
            "confidence": edge.confidence,
            "extractor": edge.extractor,
            "match_variant": edge.properties.get("match_variant"),
            "evidence": classify_edge(edge),
        }
        return base

    if tgt.node is None:
        base.status = "failed"
        base.message = tgt.message or "target not resolved"
        return base

    edge = _edge_between(tools.index, src.node.id, tgt.node.id, edge_type, direction=direction)
    if edge is None:
        base.status = "failed"
        base.message = f"missing {edge_type} {direction} {src.node.name} -> {tgt.node.name}"
        base.detail = {"source_id": src.node.id, "target_id": tgt.node.id}
        return base
    base.status = "passed"
    base.detail = {
        "edge_id": edge.id,
        "source_id": src.node.id,
        "target_id": tgt.node.id,
        "confidence": edge.confidence,
        "extractor": edge.extractor,
        "match_variant": edge.properties.get("match_variant"),
    }
    evidence_spec = spec.get("evidence")
    if evidence_spec:
        ev = classify_edge(edge)
        base.detail["evidence"] = ev
        tier = evidence_spec.get("tier")
        code = evidence_spec.get("reason_code")
        if tier and ev.get("tier") != tier:
            base.status = "failed"
            base.message = f"evidence tier expected {tier}, got {ev.get('tier')}"
        elif code and ev.get("reason_code") != code:
            base.status = "failed"
            base.message = f"evidence reason_code expected {code}, got {ev.get('reason_code')}"
    return base


def _eval_evidence(tools: GraphTools, spec: dict, assertion: dict) -> AssertionOutcome:
    base = _outcome_base(assertion)
    if spec.get("on") == "edge":
        sub = {**assertion, "kind": "edge_exists", **spec.get("edge_assertion", spec)}
        return evaluate_one(tools, sub)
    entity = spec.get("entity") or spec
    res = resolve_entity(tools, entity)
    if res.status != "ok" or res.node is None:
        base.status = "failed" if assertion.get("classification") == "must_find" else "optional_skipped"
        base.message = res.message
        return base
    ev = classify_node(res.node)
    base.detail["evidence"] = ev
    want_tier = spec.get("tier")
    want_code = spec.get("reason_code")
    if want_tier and ev.get("tier") != want_tier:
        base.status = "failed"
        base.message = f"tier expected {want_tier}"
        return base
    if want_code and ev.get("reason_code") != want_code:
        base.status = "failed"
        base.message = f"reason_code expected {want_code}"
        return base
    base.status = "passed"
    return base


def _outcome_base(assertion: dict) -> AssertionOutcome:
    return AssertionOutcome(
        id=str(assertion["id"]),
        kind=str(assertion["kind"]),
        classification=str(assertion.get("classification") or "must_find"),
        reviewer_status=str(assertion.get("reviewer_status") or "not_reviewed"),
        status="not_verified",
    )


def evaluate_one(tools: GraphTools, assertion: dict) -> AssertionOutcome:
    if assertion.get("classification") == "optional":
        pass
    unsupported = assertion.get("unsupported")
    if unsupported:
        out = _outcome_base(assertion)
        out.status = "unsupported"
        out.message = str(unsupported)
        return out
    kind = assertion.get("kind")
    spec = assertion.get("spec") or assertion
    if kind == "node_exists":
        return _eval_node_exists(tools, spec, assertion)
    if kind == "edge_exists":
        return _eval_edge_exists(tools, spec, assertion)
    if kind == "evidence":
        return _eval_evidence(tools, spec, assertion)
    if kind == "negative":
        return _eval_negative(tools, spec, assertion)
    out = _outcome_base(assertion)
    out.status = "unsupported"
    out.message = f"unknown kind {kind!r}"
    return out


def evaluate_assertions(tools: GraphTools, doc: dict) -> list[AssertionOutcome]:
    outcomes: list[AssertionOutcome] = []
    for assertion in doc.get("assertions") or []:
        out = evaluate_one(tools, assertion)
        if out.status == "ambiguous" and assertion.get("classification") in ("must_find", "must_not_find"):
            out.status = "failed"
            out.message = (out.message or "ambiguous resolution") + " (ambiguous)"
        if assertion.get("classification") == "optional" and out.status == "failed":
            out.status = "optional_skipped"
            out.message = (out.message or "") + " (optional)"
        outcomes.append(out)
    return outcomes


def _required_outcomes(outcomes: list[AssertionOutcome]) -> list[AssertionOutcome]:
    return [o for o in outcomes if o.classification in ("must_find", "must_not_find")]


def _count_required_passed(outcomes: list[AssertionOutcome]) -> int:
    return sum(1 for o in outcomes if o.classification in ("must_find", "must_not_find") and o.status == "passed")


def _count_required_failed(outcomes: list[AssertionOutcome]) -> int:
    return sum(1 for o in outcomes if o.classification in ("must_find", "must_not_find") and o.status != "passed")


def calibration_failed(summary: dict[str, Any]) -> bool:
    """True when any required (must_find or must_not_find) assertion did not pass."""
    if "calibration_failed" in summary:
        return bool(summary["calibration_failed"])
    return int(summary.get("required_failed") or 0) > 0


def summarize(outcomes: list[AssertionOutcome]) -> dict[str, Any]:
    must_find = [o for o in outcomes if o.classification == "must_find"]
    must_not = [o for o in outcomes if o.classification == "must_not_find"]
    optional = [o for o in outcomes if o.classification == "optional"]

    must_find_passed = sum(1 for o in must_find if o.status == "passed")
    must_find_failed = sum(1 for o in must_find if o.status != "passed")
    must_not_passed = sum(1 for o in must_not if o.status == "passed")
    must_not_failed = sum(1 for o in must_not if o.status != "passed")
    optional_passed = sum(1 for o in optional if o.status == "passed")
    optional_skipped = sum(1 for o in optional if o.status == "optional_skipped")
    ambiguous = sum(1 for o in outcomes if o.status == "ambiguous")
    unsupported = sum(1 for o in outcomes if o.status == "unsupported")

    required_total = len(must_find) + len(must_not)
    required_passed = must_find_passed + must_not_passed
    required_failed = must_find_failed + must_not_failed

    return {
        "required_total": required_total,
        "required_passed": required_passed,
        "required_failed": required_failed,
        "must_find_total": len(must_find),
        "must_find_passed": must_find_passed,
        "must_find_failed": must_find_failed,
        "must_not_total": len(must_not),
        "must_not_passed": must_not_passed,
        "must_not_failed": must_not_failed,
        "optional_total": len(optional),
        "optional_passed": optional_passed,
        "optional_skipped": optional_skipped,
        "ambiguous": ambiguous,
        "unsupported": unsupported,
        "calibration_failed": required_failed > 0,
        "outcomes": [asdict(o) for o in outcomes],
    }

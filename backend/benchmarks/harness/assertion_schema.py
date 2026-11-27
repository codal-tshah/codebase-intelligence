from __future__ import annotations

from typing import Any

from ci_core.models import EdgeType

SCHEMA_VERSION = 1
ASSERTION_KINDS = frozenset({"node_exists", "edge_exists", "evidence", "negative"})
CLASSIFICATIONS = frozenset({"must_find", "must_not_find", "optional"})
EDGE_TYPES = frozenset(e.value for e in EdgeType)
DIRECTIONS = frozenset({"in", "out", "both"})
EVIDENCE_TIERS = frozenset({"high", "medium", "low"})


def validate_assertions_document(doc: dict[str, Any], *, slug: str | None = None) -> list[str]:
    """Return human-readable validation errors; empty list means OK."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return [f"{slug or 'assertions'}: root must be a mapping"]

    version = doc.get("version")
    if version != SCHEMA_VERSION:
        errors.append(f"version must be {SCHEMA_VERSION}, got {version!r}")

    raw_assertions = doc.get("assertions")
    if raw_assertions is None:
        errors.append("missing assertions key")
        return errors
    if not isinstance(raw_assertions, list):
        errors.append("assertions must be a list")
        return errors

    seen_ids: set[str] = set()
    for i, assertion in enumerate(raw_assertions):
        prefix = f"assertions[{i}]"
        if not isinstance(assertion, dict):
            errors.append(f"{prefix}: must be a mapping")
            continue
        aid = assertion.get("id")
        if not aid or not isinstance(aid, str):
            errors.append(f"{prefix}: missing string id")
            continue
        if aid in seen_ids:
            errors.append(f"{prefix}: duplicate id {aid!r}")
        seen_ids.add(aid)

        kind = assertion.get("kind")
        if kind not in ASSERTION_KINDS:
            if assertion.get("unsupported"):
                continue
            errors.append(f"{prefix} ({aid}): unsupported kind {kind!r}")
            continue

        classification = assertion.get("classification")
        if classification not in CLASSIFICATIONS:
            errors.append(f"{prefix} ({aid}): invalid classification {classification!r}")

        if kind == "negative":
            _validate_negative(prefix, aid, assertion, errors)
        elif kind == "node_exists":
            _validate_node_spec(prefix, aid, assertion.get("spec") or assertion, errors, entity_key="entity")
        elif kind == "edge_exists":
            _validate_edge_spec(prefix, aid, assertion.get("spec") or {}, errors)
        elif kind == "evidence":
            _validate_evidence_spec(prefix, aid, assertion.get("spec") or {}, errors)

    return errors


def _validate_negative(prefix: str, aid: str, assertion: dict, errors: list[str]) -> None:
    spec = assertion.get("spec") or {}
    nested = spec.get("assertion")
    if isinstance(nested, dict):
        inner_kind = nested.get("kind")
        if inner_kind not in ("edge_exists", "node_exists"):
            errors.append(f"{prefix} ({aid}): negative inner kind must be edge_exists or node_exists")
            return
        if inner_kind == "edge_exists":
            _validate_edge_spec(prefix, aid, nested.get("spec") or nested, errors)
        else:
            _validate_node_spec(prefix, aid, nested.get("spec") or nested, errors, entity_key="entity")
    elif spec.get("kind") == "edge_exists":
        _validate_edge_spec(prefix, aid, spec, errors)
    elif spec.get("kind") == "node_exists":
        _validate_node_spec(prefix, aid, spec, errors, entity_key="entity")
    else:
        errors.append(f"{prefix} ({aid}): negative requires edge_exists or node_exists body")


def _entity_has_locator(entity: dict) -> bool:
    return any(entity.get(k) for k in ("id", "qualified_name", "path", "resolve", "name"))


def _validate_node_spec(prefix: str, aid: str, spec: dict, errors: list[str], *, entity_key: str) -> None:
    entity = spec.get(entity_key) if entity_key in spec else spec
    if not isinstance(entity, dict):
        errors.append(f"{prefix} ({aid}): missing entity spec")
        return
    if not _entity_has_locator(entity):
        errors.append(f"{prefix} ({aid}): entity needs id, qualified_name, path, resolve, or name")


def _validate_edge_spec(prefix: str, aid: str, spec: dict, errors: list[str]) -> None:
    edge = spec.get("edge") or {}
    et = edge.get("type") or spec.get("edge_type")
    if not et:
        errors.append(f"{prefix} ({aid}): edge.type required")
    elif et not in EDGE_TYPES:
        errors.append(f"{prefix} ({aid}): unknown edge type {et!r}")
    direction = edge.get("direction") or spec.get("direction") or "out"
    if direction not in DIRECTIONS:
        errors.append(f"{prefix} ({aid}): invalid direction {direction!r}")
    src = spec.get("source")
    tgt = spec.get("target")
    if not isinstance(src, dict) or not _entity_has_locator(src):
        errors.append(f"{prefix} ({aid}): source entity locator required")
    if not spec.get("target_any") and not (isinstance(tgt, dict) and (tgt.get("any") or _entity_has_locator(tgt))):
        errors.append(f"{prefix} ({aid}): target entity locator required (or target_any)")
    ev = spec.get("evidence")
    if isinstance(ev, dict):
        tier = ev.get("tier")
        if tier and tier not in EVIDENCE_TIERS:
            errors.append(f"{prefix} ({aid}): invalid evidence.tier {tier!r}")
        if tier and not ev.get("reason_code"):
            errors.append(f"{prefix} ({aid}): evidence.reason_code recommended when tier is set")


def _validate_evidence_spec(prefix: str, aid: str, spec: dict, errors: list[str]) -> None:
    tier = spec.get("tier")
    if tier and tier not in EVIDENCE_TIERS:
        errors.append(f"{prefix} ({aid}): invalid tier {tier!r}")
    if spec.get("on") == "edge":
        _validate_edge_spec(prefix, aid, spec.get("edge_assertion") or spec, errors)
    elif not _entity_has_locator(spec.get("entity") or spec):
        errors.append(f"{prefix} ({aid}): evidence needs entity or edge_assertion")

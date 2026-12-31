from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml

PolicyMode = Literal["evaluate", "not_run"]

DOC_REVIEW_OK = frozenset({"human_reviewed"})
ASSERTION_REVIEW_OK = frozenset({"human_reviewed", "ported_from_pytest"})


@dataclass(frozen=True)
class AssertionPolicy:
    mode: PolicyMode
    reason: str


def _load_doc(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def assertion_execution_policy(doc: dict[str, Any] | None, *, for_external: bool = True) -> AssertionPolicy:
    """Decide whether benchmark assertions may run (external/smoke only).

    Fixtures are always evaluated via the calibration path; do not use this for fixtures.
    """
    if not for_external:
        return AssertionPolicy(mode="evaluate", reason="fixture calibration path")
    if doc is None or not doc:
        return AssertionPolicy(mode="not_run", reason="assertions document missing or empty")

    doc_status = str(doc.get("reviewer_status") or "").strip()
    doc_reviewer = str(doc.get("reviewer") or "").strip()
    if doc_status not in DOC_REVIEW_OK and doc_reviewer not in DOC_REVIEW_OK:
        hint = doc_status or doc_reviewer or "unset"
        return AssertionPolicy(
            mode="not_run",
            reason=f"document not human_reviewed (reviewer_status={hint!r})",
        )

    assertions = doc.get("assertions")
    if not isinstance(assertions, list) or len(assertions) == 0:
        return AssertionPolicy(mode="not_run", reason="assertions list empty")

    required = [
        a for a in assertions if isinstance(a, dict) and a.get("classification") in ("must_find", "must_not_find")
    ]
    for a in required:
        rs = str(a.get("reviewer_status") or "").strip()
        if rs and rs not in ASSERTION_REVIEW_OK:
            return AssertionPolicy(
                mode="not_run",
                reason=f"required assertion {a.get('id')!r} reviewer_status={rs!r} not approved",
            )
        if not rs:
            return AssertionPolicy(
                mode="not_run",
                reason=f"required assertion {a.get('id')!r} missing reviewer_status",
            )

    return AssertionPolicy(mode="evaluate", reason="human_reviewed assertions")


def assertion_execution_policy_from_path(path: Path, *, for_external: bool = True) -> AssertionPolicy:
    return assertion_execution_policy(_load_doc(path), for_external=for_external)

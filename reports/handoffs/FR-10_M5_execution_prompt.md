# M5 — Complete All Remaining Parser Accuracy, Graph Intelligence & External Validation Work

**How to use this file:** Give Claude (or Cursor Agent) this entire document as a one-shot execution brief.  
**Branch:** `FR-10`  
**Push:** Strictly prohibited.  
**Output artifact (mandatory):** `reports/handoffs/FR-10_M5_completion_handoff.md` — see §14.  
**Commits:** Authorized on `FR-10` after targeted tests pass; no `Co-Authored-By`.

---

## Quick reference (do not skip)

| Item | Value |
|------|--------|
| Primary adapter | `backend/packages/adapters/django/src/ci_adapters_django/adapter.py` (`_kw_str`, `_join_route`, `web_mounts`, `tablenames`, FK ~1640–1684) |
| TS HTTP / generated client | `backend/packages/adapters/typescript/` |
| Harness resolver | `backend/benchmarks/harness/resolve_entity.py` (`resolve_endpoint` ignores `line`) |
| `ADAPTER_VERSION` | Bump in `adapter.py` when graph semantics change (was `"6"` at M4.2.5); forces re-index |
| Canonical benchmark runs (do **not** overwrite) | `2026-11-27T124237Z`, `2026-11-30T-m424-fastapi`, `2026-11-30T-m425-microblog` |
| May already exist locally | `reports/benchmark-runs/2026-12-01T-m51-recalibration/` — verify M5.1 before duplicating work |
| Enabled externals (matrix) | `healthchecks`, `full-stack-fastapi-template`, `microblog` only |
| Doc protocol | [docs/documentation-map.md](../../docs/documentation-map.md) |

**Target reviewed assertion IDs (YAML must not be weakened):**

| ID | Repo | Topic |
|----|------|--------|
| `fsft-endpoint-items-collection-v1` | FastAPI | App-level `include_router` prefix (M5.1) |
| `fsft-fk-item-owner-to-user` | FastAPI | SQLModel `Field(foreign_key=...)` (M5.1) |
| `mb-fk-post-to-user` | Microblog | `ForeignKey(User.id)` (M5.1) |
| `fsft-injects-read-items-to-get-db` | FastAPI | Cross-module `Annotated` DI |
| `fsft-create-item-writes-item-model` | FastAPI | `WRITES_MODEL` |
| `fsft-sdk-read-items-http-call` | FastAPI | hey-api `HTTP_CALLS` |
| `fsft-relationship-user-items` | FastAPI | **optional + unsupported** — new edge type does not auto-pass until human review changes YAML; implement graph semantics + document |

**Explicitly out of M5 scope (document only, do not implement here):**

- M4.3 precision labeling / `edge_samples.jsonl` CI
- Enabling DRF, vercel-commerce, create-t3-turbo, smoke baselines
- Django nested `include()` (healthchecks gap) unless `docs/GAPS.md` explicitly reclassifies as M5-blocking
- New required external assertions without human review
- PVA / Playwright product acceptance (unless frontend contracts change)
- LLM inside deterministic parsers

**Benchmark integrity:** Required negatives must not pass because targets are unresolved; do not weaken `calibration_failed()` or assertion policy.

---

# 1. Mission and completion criteria

M5.1 addresses initial FastAPI router-prefix and foreign-key extraction gaps.

This task must complete the remaining engineering work required to bring the project's current parser capabilities, cross-stack graph intelligence, benchmark harness, and three-repository external validation to a reliable **M5 completion state**.

Do not split the work into separate user-requested milestones or stop after implementing just one parser gap. Work through the complete scope below in a logical sequence, testing and committing completed implementation units as appropriate.

The objective is to finish all **explicitly documented remaining M5 work**, including sub-items discovered during repository inspection.

The authoritative scope is the combination of:

- `docs/GAPS.md`
- `docs/product-improvement-roadmap-2026.md` and capability claims in `docs/architecture.md`
- Committed reports: `reports/benchmark-runs/2026-11-27T124237Z/`, `2026-11-30T-m424-fastapi/`, `2026-11-30T-m425-microblog/`
- `docs/DEVELOPMENT_HANDOFF.md`
- `docs/ai/indexing-pipeline.md`, parser/adapter docs, `docs/ai/testing-and-quality.md` § Benchmarks
- Existing failing or unsupported **human-reviewed** assertions (do not edit YAML to weaken)
- Existing implementation and test coverage

Do not invent unrelated features or silently expand into future roadmap milestones. If the documentation contains work explicitly required for M5 completion beyond the known items below, include it in this execution. Classify unrelated future work separately in the final handoff.

**Do not stop after the initial inventory.** Audit, implement, test, calibrate, document, and commit the remaining in-scope work.

**M5 “complete” means:** Local tests and quality gates pass (network-excluded baseline acceptable with honest reporting); three-pin external recalibration run with new `run_id`; before/after assertion table for target IDs; healthchecks **11/11**; FastAPI/Microblog improved on targeted IDs without assertion YAML weakening; gaps and deferrals documented with evidence.

---

# 2. Initial repository and M5.1 audit

Before modifying anything:

1. Verify the current branch is `FR-10`.
2. Record the current HEAD commit and recent commit history.
3. Check the complete Git working-tree state. **If M5.1 is in progress** (e.g. dirty `adapter.py`, `test_prefix_and_fk.py`, docs), finish or reconcile M5.1 first; do not discard unrelated user changes.
4. Confirm whether M5.1 is complete: commits, tests, `ADAPTER_VERSION` bump, and outcomes for `fsft-endpoint-items-collection-v1`, `fsft-fk-item-owner-to-user`, `mb-fk-post-to-user` in a recalibration run (e.g. `2026-12-01T-m51-recalibration` if present).
5. Read all relevant M5 documentation and external benchmark reports (committed `results.json` for before/after).
6. Inspect `backend/benchmarks/repos/matrix.yaml` and reviewed assertion files.
7. Identify all remaining open M5 gaps in `docs/GAPS.md`, including sub-bullets under FastAPI and Microblog entries.
8. Fix `ci_core/insights.py` mount-prefix wording if graph behavior is fixed but text still claims prefixes are “already applied” (§api-flow tour step).

Expected M5.1 functionality to verify (do not assume):

- FastAPI variable-based `include_router` prefix (`settings.API_V1_STR` / `Name` refs), not only string literals in `_kw_str`.
- Parent/child router prefix composition and route normalization (trailing slash behavior vs assertions).
- SQLAlchemy `ForeignKey(User.id)` → `FK_TO` without explicit `__tablename__`.
- SQLModel `Field(foreign_key="user.id")` → `FK_TO`.

If M5.1 is incomplete, complete it as a prerequisite without rewriting working code.

**Git safety:** If unrelated uncommitted changes are present, do not reset, overwrite, discard, or automatically include them. Identify the changes and isolate this task from them. Never use destructive Git commands to manufacture a clean working tree.

---

# 3. Remaining FastAPI dependency-injection intelligence

## 3.1 Cross-module `Annotated` dependency aliases

Implement the gap for **`fsft-injects-read-items-to-get-db`**.

Known case: `SessionDep = Annotated[Session, Depends(get_db)]` in `deps.py`, imported in `items.py`, used on `read_items`.

Cover where deterministically possible:

- Module-level `Annotated` aliases.
- Cross-module imports of dependency aliases.
- Aliased imports.
- `Depends(function)` and supported equivalents.
- Multiple parameters on one handler.
- Unresolved/ambiguous targets → no fabricated `INJECTS`.

Requirements:

- Resolve through import/declaration chain using existing symbol/import tracking.
- Emit `INJECTS` per current graph conventions with evidence/confidence.
- Do not confuse ordinary `Annotated` with FastAPI `Depends`.

Add adapter tests (local AST/fixtures; no network clone in unit tests).

## 3.2 Verify dependency graph consistency

Where applicable, same relationships via `GraphTools` / CLI explore / API — MCP only if connected; label evidence source honestly.

---

# 4. ORM write-operation intelligence

Implement **`fsft-create-item-writes-item-model`** and similar patterns.

Extend existing SQLAlchemy/SQLModel extraction in `ci_adapters_django/adapter.py` (do not parallel detector).

Cover where supported:

- `session.add`, `add_all`, `merge`, `delete` with resolvable model instances.
- SQLModel session usage in FastAPI template pin pattern.
- Cross-module model classes.
- Do not edge from `commit()` alone without a resolved write site.
- No edges from arbitrary `.add` on non-session objects.

Tests: positive writes, cross-module, false-positive guards.

---

# 5. ORM relationship and navigation intelligence

Reviewed assertion **`fsft-relationship-user-items`** is **optional + unsupported** (not in required denominator). Implementation is for **correct graph semantics**, not to auto-pass certification without human YAML review.

## 5.1 Design before implementation

Inspect `ci_core.models.EdgeType`, adapter model parsing, `FK_TO` semantics, DB schema in `ci_core/db.py`, API/MCP serialization.

Prefer a **dedicated edge type** for ORM navigation if `FK_TO` would misrepresent physical FKs.

If adding `EdgeType`:

- Bump adapter version; update `docs/ai/data-model.md`, `docs/architecture.md`.
- Migration/compatibility tests if index DB schema stores edge enums.
- Do not break existing graphs without version bump.

## 5.2 SQLAlchemy `relationship(...)`

Deterministic string/class/import references, `back_populates`, conservative on secondary tables.

## 5.3 SQLModel `Relationship(...)`

Forward refs, `list["Item"]` forms, cross-module.

## 5.4 Schema and compatibility

Only migrate if required; document in `docs/DECISIONS.md` one line if non-obvious.

---

# 6. TypeScript and generated API client intelligence

Implement **`fsft-sdk-read-items-http-call`** (hey-api `(options?.client ?? client).get<...>({url: ...})` pattern at FastAPI template pin).

Work in **`backend/packages/adapters/typescript/`**.

6.1 Investigate generated `sdk.gen.ts` at pin via local clone or copied fixture pattern.

6.2 Extend HTTP extraction for options-object `url`, method when known, generated wrappers.

6.3 `HTTP_CALLS` to backend endpoints where match conventions allow; preserve unresolved/proxy tier behavior.

6.4 TypeScript adapter tests with fixtures mirroring hey-api structure.

---

# 7. Benchmark harness accuracy and assertion resolution

Fix **`resolve_endpoint`** ignoring `line` when `resolve_entity` honors it (`backend/benchmarks/harness/resolve_entity.py`).

7.1 Line disambiguation for duplicate endpoint names; backward compatible ID resolution.

7.2 Tests: microblog/FastAPI duplicate `/api/tokens`, `/items` patterns.

7.3 Audit evaluator: negatives, unsupported, `calibration_failed`, required denominator — align with healthchecks `hc-check-no-direct-fk-user` limitations; fix only if product decision is to fail ambiguous required negatives.

---

# 8. Complete M5 gap inventory beyond the known examples

After reading `docs/GAPS.md` and handoff:

- List each M5-relevant item with status fixed/partial/open.
- Fix in-scope items: graph relations, cross-module resolution, false positives, docs contradicting code.
- Defer with evidence: Django nested `include()`, Jinja Template nodes, `url_for`, Flask hooks, association `sa.Table` nodes — unless explicitly elevated to M5 in GAPS.

Do not enable new matrix externals.

---

# 9. Fixture, test, and integration coverage

- Prefer `packages/adapters/django/tests/`, `packages/adapters/typescript/tests/`, `packages/core/tests/test_benchmark_harness*.py`.
- `backend/benchmarks/fixtures/`: extend only when aligned with [CONTRIBUTING.md](../../CONTRIBUTING.md) / existing convention.
- Verify evidence tiers, no duplicate edges, deterministic re-index.
- API tests if HTTP shapes change; frontend gates only if `frontend/src` changes.

---

# 10. External repository recalibration

When local tests pass:

Pins from `matrix.yaml` only. Isolated `CI_DATA_DIR`. `uv run python benchmarks/benchmark_run.py --external --clone`.

**New `run_id`** (e.g. `2026-…-m5-completion`); do not overwrite canonical commit folders.

### 10.1 Expected targeted outcomes

**FastAPI:** M5.1 prefix + SQLModel FK; then INJECTS, WRITES_MODEL, HTTP_CALLS; relationship graph (assertion may stay optional unsupported).

**Microblog:** `mb-fk-post-to-user`; preserve 15+ passing assertions.

**Healthchecks:** **11/11** regression guard.

### 10.2 Assertion restrictions

- No weakening/deleting reviewed assertions or pins.
- No new `human_reviewed` externals without user review.
- Proposed-only YAML allowed in handoff, not in scored denominator.

### 10.3 Before/after

Per repo: old run IDs vs new; per assertion ID for targets; index metrics. Optional fourth commit: whitelist new report in `.gitignore` like `49dcf23` / `353508d` / Microblog report commit — only if user wants preserved evidence (note in handoff).

License live tests: report network failure separately.

---

# 11. Documentation completion

Update per documentation map:

- `docs/GAPS.md` — close/narrow M5 items; leave deferred explicit.
- `CHANGELOG.md` — user-visible parser/index changes + `ADAPTER_VERSION`.
- `docs/ai/indexing-pipeline.md`, `docs/architecture.md`, `docs/ai/data-model.md` if edges change.
- `docs/ai/testing-and-quality.md` — recalibration scores/run id.
- `docs/product-improvement-roadmap-2026.md` — M5 status.
- `docs/documentation-map.md` — benchmark row if new canonical run committed.
- `docs/DEVELOPMENT_HANDOFF.md`.

Do not rewrite historical `results.json` in git; add new run for after state.

---

# 12. Commit strategy — local commits authorized

Logical commits on `FR-10` after checks pass. Sequence: implement → test → ruff/mypy → diff review → stage focused files → pre-commit → commit.

Suggested messages (adapt):

```text
feat(adapters): resolve FastAPI prefixes and FK_TO (M5.1)
feat(adapters): cross-module FastAPI Annotated dependencies
feat(adapters): SQLAlchemy WRITES_MODEL extraction
feat(graph): ORM navigation edge type
feat(typescript): hey-api generated HTTP_CALLS
fix(benchmarks): disambiguate endpoints by source line
test(adapters): M5 regression coverage
docs: complete M5 parser validation and recalibration
chore(benchmarks): preserve M5 completion benchmark report
```

**Restrictions:** no push, amend, force-push, `git add -A` without review, no secrets/SQLite clones in commits.

Record hashes in handoff §I.

---

# 13. Full quality gates

From `backend/`:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q -m "not network"
uv run python benchmarks/benchmark_assert.py --all-fixtures --index
uv run python benchmarks/benchmark_assert.py --slug healthchecks --slug full-stack-fastapi-template --slug microblog
```

Root: `python3 scripts/check_ai_docs.py`

Full pytest + network license tests: report honestly.

Frontend: only if TS/UI product code changed.

---

# 14. Final handoff Markdown file — mandatory

Create **`reports/handoffs/FR-10_M5_completion_handoff.md`** with sections **A through M** exactly as specified in the original brief:

- A. Executive summary  
- B. Initial repository state  
- C. Scope inventory (table)  
- D. Root-cause analysis  
- E. Implementation report  
- F. Graph and compatibility changes  
- G. Test report (table)  
- H. External benchmark report (before/after per assertion ID)  
- I. Commit history (table)  
- J. Documentation changes  
- K. Remaining work and risks  
- L. Final repository state  
- M. Recommendation (M5 complete / partial / not complete)

Header line: `GENERATED BY AI — MAKE SURE YOU EDIT & READ`.

This file is the **deliverable for human review** (e.g. ChatGPT). **Do not finish the task without it.**

---

# 15. Final execution rules

- One continuous execution through in-scope M5 work.
- Do not stop after audit-only or first fix.
- Do not ask per subsection approval.
- Do not push.
- Do not fabricate MCP/browser/dashboard results.
- Do not weaken assertions or calibration gates.
- Commits only after relevant tests pass.

When finished, print the handoff path and a short terminal summary (HEAD, test counts, external required totals, commit count).

---

*Prompt file path: `reports/handoffs/FR-10_M5_execution_prompt.md`*

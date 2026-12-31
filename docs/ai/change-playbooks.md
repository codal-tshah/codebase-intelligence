# Change playbooks

*Last verified against code paths cited in each section (2026-11-25).*

Use with the [change-to-doc map](../documentation-map.md#change-to-doc-map-what-to-update-when).

## Add an HTTP endpoint

1. Add handler in `backend/apps/api/src/ci_api/routers/` (correct router file).
2. Reuse `require_project` / `pid` from `deps.py`; return shapes consistent with neighbors.
3. Keep `{"detail", "request_id"}` errors (raise `HTTPException`).
4. Add pytest in `backend/apps/api/tests/`.
5. Update `docs/ai/api-reference.md`; user-visible → `docs/user-guide.md` + `CHANGELOG.md`.

## Add a view module

1. Create `ci_core/views/<name>.py`; call `register_view(ViewModule(...))`.
2. Import module from `ci_core/views/__init__.py` or entry point `codebase_intelligence.views`.
3. Respect `MAX_NODES` (220) patterns in `_common.py`.
4. Add/adjust API tests for `GET .../graph/{view}`.
5. Update `docs/ai/architecture-map.md`, `frontend/src/icons.tsx` if new sidebar entry.

## Add an analyzer / framework rule

1. Package under `backend/packages/adapters/...` or plugin with entry point `codebase_intelligence.analyzers`.
2. Bump adapter `ADAPTER_VERSION` when output semantics change.
3. Add fixture regression under `backend/benchmarks/fixtures/` (human-owned) + pytest.
4. Update `docs/ai/indexing-pipeline.md`, `docs/DECISIONS.md` if new dependency.

## Change DB schema

1. Alter SQLAlchemy models in `ci_core/db.py` + migration strategy (today: `create_all` on index DB — coordinate breaking changes).
2. Bump analyzer version to force `FULL` re-index.
3. Update `docs/ai/data-model.md`, `docs/architecture.md`.

## Add a dependency

1. Add to relevant `pyproject.toml` / `package.json` with uv/npm.
2. One-line justification in `docs/DECISIONS.md`; regenerate `docs/LICENSES.md` per CONTRIBUTING.
3. Update `docs/ai/testing-and-quality.md` if gates change.

## Add an environment variable

1. Read in `ci_core/settings.py`; document in `.env.example`.
2. Update `docs/ai/runbook.md`, `README.md` or `docs/onboarding.md` if user-facing.

## Add a frontend control

1. Implement in `frontend/src/components/` or `App.tsx`; use design tokens.
2. Wire API via `api.ts`; no floating promises.
3. Vitest and/or Playwright if user-visible flow.
4. Update `docs/ai/frontend-guide.md`, `docs/DESIGN.md` if visual rules touched, `CHANGELOG.md`.

## Benchmark harness and external assertions

1. **Fixture calibration:** add or edit `assertions.yaml` under `backend/benchmarks/repos/` (one directory per slug, e.g. `healthchecks/assertions.yaml`; `version: 1`). Validate via `harness/assertion_schema.py`. Run `uv run python benchmarks/benchmark_assert.py --slug synthetic_django --index` from `backend/`.
2. **Matrix entry:** add or update `backend/benchmarks/repos/matrix.yaml` (40-char `commit`, `license`, `enabled`). Keep external repos `enabled: false` until assertions are `human_reviewed`.
3. **External smoke:** implement or extend `harness/checkout.py`, `run_repo.py`, `assertion_policy.py`, `report.py` as needed; wire flags on `benchmark_run.py` (`--external`, `--clone`, `--force`).
4. **Clone (network):** `uv run python benchmarks/benchmark_clone.py --slug healthchecks` writes only under `$CI_DATA_DIR/sources/benchmarks/` (no install/build in the target repo).
5. **Tests:** `packages/core/tests/test_benchmark_harness.py`, `test_harness_m412.py`, `test_harness_m421.py`, `test_license_verify.py` (mock network where possible).
6. **Docs:** [docs/ai/testing-and-quality.md](testing-and-quality.md), [docs/GAPS.md](../GAPS.md), [CHANGELOG.md](../../CHANGELOG.md), [docs/product-improvement-roadmap-2026.md](../product-improvement-roadmap-2026.md), [docs/documentation-map.md](../documentation-map.md).

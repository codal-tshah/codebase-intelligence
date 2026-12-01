# Testing and quality

*Last verified against code: `CONTRIBUTING.md`, `.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `backend/pyproject.toml`, `backend/benchmarks/`, `reports/benchmark-runs/2026-11-27T124237Z/`, `frontend/package.json` (2026-11-27).*

## Local gates (match CONTRIBUTING)

**Backend** (from `backend/`):

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
```

**Frontend** (from `frontend/`):

```bash
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
npm run test:e2e   # optional locally; required in CI job `e2e`
```

## CI (`.github/workflows/ci.yml`)

- **test job:** ruff, format, mypy, pip-audit on exported lockfile, license check, pytest, `ci analyze` synthetic + fullstack, `score_benchmark.py`.
- **frontend job:** lint, format:check, typecheck, vitest, build.
- **e2e job:** `npx playwright test` after backend sync + frontend `npm ci`.

## Pre-commit (`.pre-commit-config.yaml`)

Ruff 0.17.3 on `backend/`, local eslint+prettier on `frontend/`, detect-secrets with `.secrets.baseline`. Excludes `backend/benchmarks/fixtures/`, `docs/ui-review/`.

## Mypy scope

Strict on `packages/core/src/ci_core` and `packages/parsers/src/ci_parsers`; `ci_core/db.py` excluded until SQLAlchemy plugin.

## Fixtures

Under `backend/benchmarks/fixtures/` — do not edit in doc-only tasks. Regression tests reference `synthetic_django`, `fullstack_app`, `layered_fastapi`.

## Benchmarks

- `backend/benchmarks/score_benchmark.py --fixture benchmarks/fixtures/synthetic_django`
- `backend/scripts/benchmark_graph.py` — graph timing on indexed DB (read-only)

**Three harness modes (do not conflate):**

| Mode | What it proves | Typical command |
| --- | --- | --- |
| **Fixture calibration** | In-repo fixtures under `benchmarks/fixtures/` match reviewed YAML at known pins | `benchmark_assert.py --all-fixtures --index`; fixture section of `benchmark_run.py --sample` |
| **External smoke indexing** | Pinned checkout indexes without error; assertions **not** scored when document is not `human_reviewed` | `benchmark_run.py --external` with `overall_status: smoke_only` |
| **Human-reviewed external assertion calibration** | Indexed graph satisfies required assertions for one enabled external repo whose `assertions.yaml` is `human_reviewed` | `benchmark_run.py --external` with assertions **passed** on that repo |

**M4.1 harness (fixtures + matrix):**

- `backend/benchmarks/repos/matrix.yaml` — nine calibration fixtures, smoke baselines, and six external candidates (40-char SHAs). As of M4.2.5, **`healthchecks`, `full-stack-fastapi-template` and `microblog` are the only enabled externals**; the other three externals (vercel-commerce, create-t3-turbo, django-rest-framework) and three smoke baselines remain disabled until their assertions are reviewed and deliberately enabled.
- `backend/benchmarks/repos/*/assertions.yaml` (one file per slug) — ground-truth (`node_exists`, `edge_exists`, `evidence`, `negative`). Document-level `reviewer_status: human_reviewed` is required before assertions run on `--external` (see `harness/assertion_policy.py`). Optional **unsupported** assertions are excluded from the required denominator (`must_find` + `must_not_find` only).
- **First human-reviewed external pass (M4.2.2, documented M4.2.3):** [healthchecks/healthchecks](https://github.com/healthchecks/healthchecks) at pin `c1039ad23395162c5e2f17d324d8ccdaa60a1d14`. Report `reports/benchmark-runs/2026-11-27T124237Z/report.md` (`run_id` `2026-11-27T124237Z`): index **3.492s**, **4192** nodes, **9197** edges; **11/11 required** assertions **passed**, **0** failed; one optional assertion `hc-check-no-direct-fk-user` **unsupported** (not in required set). This is evidence for **one pinned Django repo**, not general Django precision or recall. Known adapter gap: nested Django `include(api_urls)` under `api/v1|v2|v3` (handlers may exist without `ROUTES_TO` in the graph). The negative `hc-ping-route-not-single-handler` is a **narrow regression guard**, not proof of full nested-include routing coverage. Verify source anchors from the pinned checkout, not from memory:
    ```bash
    export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
    export CI_DATA_DIR="${CI_DATA_DIR:-$HOME/.codebase-intelligence}"
    cd backend && uv run python benchmarks/benchmark_clone.py --slug healthchecks
    REPO="$CI_DATA_DIR/sources/benchmarks/healthchecks"
    PIN=c1039ad23395162c5e2f17d324d8ccdaa60a1d14
    git -C "$REPO" rev-parse HEAD
    ```
    Use loop variable `relpath`, not `path`, in zsh (`path` is tied to `PATH`).
- **Second human-reviewed external (M4.2.4, `failed` by design):** [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) at pin `77e550a73bb49dd2967622c5ed11bf7a49603c93` (MIT; master lineage, GitHub compare behind by 2; repo targets Python 3.14 and `deps.py` uses PEP 758 `except A, B:`, recovered by the 3.12 indexer's `parenthesize_bare_except`). Run `2026-11-30T-m424-fastapi`, report `reports/benchmark-runs/2026-11-30T-m424-fastapi/report.md`: index **0.78s**, **151** files, **635** nodes, **1864** edges, DB 4.186 MB. **10/15 required passed, 5 failed**, 1 optional unsupported (excluded from the denominator), 0 ambiguous; overall status `failed`. 16 assertions reviewed by `codal-tshah`; no negatives. The 5 failures are real adapter gaps and were not weakened: mount prefix (`/api/v1/items/` vs `/items`), cross-module `Annotated` `INJECTS`, SQLModel `FK_TO`, `WRITES_MODEL` on `create_item`, hey-api `HTTP_CALLS`. **A failed calibration with an honest exit code 1 is a valid benchmark result**, not a harness defect. Evidence for one template at one commit, not general FastAPI accuracy. In this environment the run needed `--clone` because the isolated `CI_DATA_DIR` had no healthchecks checkout.
- **Third human-reviewed external (M4.2.5, `failed` by design):** [miguelgrinberg/microblog](https://github.com/miguelgrinberg/microblog) at pin `a975ef64864354867c88e0ed3a17ba7d17dca752` (MIT; equals the tip of `main`, GitHub compare `identical`). Run `2026-11-30T-m425-microblog`, report `reports/benchmark-runs/2026-11-30T-m425-microblog/report.md`, three external rows in one run (CLI exit 1 is expected while any row has required failures). `healthchecks` **passed** 11/11 (3.79s, 4192 nodes, 9197 edges); `full-stack-fastapi-template` **failed** 10/15 (0.77s, 635 nodes, 1864 edges); `microblog` **failed 15/16** required (0.25s, 34 files, 228 nodes, 454 edges, 1.057 MB), 2 optional unsupported excluded, 0 ambiguous. 18 assertions reviewed by `codal-tshah`; no negatives. The one failure is `mb-fk-post-to-user`: the graph keeps `foreign_key: 'User.id'` on the Field but emits no `FK_TO` (see [GAPS.md](../GAPS.md)); it was not weakened. Literal blueprint `url_prefix` mounts are applied. Evidence for one Flask app at one commit, not general Flask or SQLAlchemy accuracy.
- **M5.1 recalibration (2026-12-01, adapter v7):** run `2026-12-01T-m51-recalibration` at the same pins with unchanged assertion files. `healthchecks` 11/11 (unchanged); `microblog` **passed** 16/16 (was 15/16, `mb-fk-post-to-user` fixed); `full-stack-fastapi-template` **failed** 9/15 (was 10/15): `fsft-fk-item-owner-to-user` now passes, `fsft-endpoint-items-collection-v1` still fails on the trailing slash, and two route assertions fail on locator drift (they name the endpoint `/items`; the graph now emits `/api/v1/items`). Fixture calibration 9/9. **M5.1b** renamed those two locators to `/api/v1/items` (claims unchanged, approved by codal-tshah); `benchmark_assert --slug full-stack-fastapi-template --index` reports 11/15.
- **M5 completion recalibration (2026-12-01, adapter v8 + TS hey-api):** run `2026-12-01T-m5-recalibration`, report `reports/benchmark-runs/2026-12-01T-m5-recalibration/report.md`. **Final M5 external pass (adapter v9):** run `2026-12-01T-m5-completion`, report `reports/benchmark-runs/2026-12-01T-m5-completion/report.md` — healthchecks **11/11**, microblog **16/16**, FastAPI **15/15**; `benchmark_run.py --external` exit **0**. Same three pins and unchanged assertion YAML. `healthchecks` **11/11**; `microblog` **16/16**; `full-stack-fastapi-template` **14/15** required (1 failed: `fsft-endpoint-items-collection-v1` trailing-slash ground truth; cross-module `INJECTS`, `WRITES_MODEL`, and hey-api `HTTP_CALLS` targets pass). Fixture calibration 9/9. `benchmark_run.py --external` exits **1** while any enabled external has required failures (FastAPI row `failed`).
- `uv run python benchmarks/benchmark_assert.py --all-fixtures --index` — assert graph correctness on in-repo fixtures (`must_find` + `must_not_find`; see `calibration_failed` in `harness/evaluate.py`).
- `uv run python benchmarks/benchmark_run.py --sample` — one `index_repo_once` per fixture; writes `reports/benchmark-runs/<run-id>/` (`results.json`, `report.md`, optional `edge_samples.jsonl`).
- `uv run python benchmarks/benchmark_run.py --external` — after enabling matrix entries: verify or clone pinned checkouts (`harness/checkout.py`), index each enabled external/smoke repo once; assertions run only when the repo `assertions.yaml` is document-level `human_reviewed` (`harness/assertion_policy.py`). Unreviewed repos report `assertions_status: not_run` and `overall_status: smoke_only` (indexing-only; **not** an accuracy pass).
- `uv run python benchmarks/benchmark_run.py --external --clone` — shallow clone missing checkouts to `$CI_DATA_DIR/sources/benchmarks/<slug>` (network; never runs install/build scripts in the repo).
- `uv run python benchmarks/benchmark_run.py --verify-licenses` — opt-in SPDX HTTP check for matrix external/smoke entries (skipped in fixture-only runs).
- `uv run python benchmarks/benchmark_clone.py --slug healthchecks` (or another matrix slug) — shallow clone to `$CI_DATA_DIR/sources/benchmarks/<slug>` (no install scripts).
- `uv run python benchmarks/benchmark_verify_licenses.py` — standalone SPDX check at pinned commit (`LICENSE`, `LICENSE.md`, `license.md`; never `HEAD`).
- Assertion YAML validated by `harness/assertion_schema.py` (`version: 1`; kinds and classifications; optional `unsupported:` for known gaps).
- Calibration gate: `calibration_failed()` in `harness/evaluate.py` (required = `must_find` + `must_not_find`; optional/unsupported/ambiguous semantics unchanged).
- External exit codes (with `--external`): fixture calibration unchanged; non-zero on checkout/index `error` or on reviewed assertion `failed`; `smoke_only` does not count as accuracy pass and does not fail solely for unreviewed assertions.
- Pytest: `test_benchmark_harness.py`, `test_license_verify.py`, `test_harness_m412.py`, `test_harness_m421.py` (checkout/policy/runner mocks). Exception: `test_license_verify.py::test_matrix_external_licenses_verified_live` (6 cases, `@pytest.mark.network`; one per external matrix entry, 6 today) fetches license files from `raw.githubusercontent.com`; run `pytest -m "not network"` when offline.

## Agent doc checker

```bash
python scripts/check_ai_docs.py
```

Also: `python scripts/check_ai_docs.py` at repo root (CI `test` job and pre-commit `check-ai-docs`).

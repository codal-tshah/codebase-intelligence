# Development handoff

*Updated 2026-12-01 for M5.1 (adapter v7: mount prefixes from constants, `FK_TO` for `ForeignKey(Model.id)` and SQLModel; recalibration microblog 16/16, FastAPI 9/15 with two locator-drift failures). Earlier updates: 2026-11-30 M4.2.5 (Microblog, 15/16); 2026-11-30 M4.2.4 (FastAPI, 10/15); 2026-11-27 for M4.2.3 / M4.2.3.1. Earlier draft 2026-11-24; a human must read and edit before relying on it.*

**About this file:** Intentionally added as `docs/DEVELOPMENT_HANDOFF.md` (session continuity). There is no other `*HANDOFF*` path in the repo; it is not a duplicate of `docs/onboarding.md` or `docs/ai/README.md`. Listed in [documentation-map.md](documentation-map.md) under session handoff; remains untracked until an operator chooses to commit it.

Legend: **[Verified]** = checked against the repo or a command run during this handoff. **[Assumed]** = inferred, or taken from earlier conversation or plan text without re-checking.

## 1. Project overview

**Purpose [Verified, CLAUDE.md]:** a local-first indexer. Parsers and adapters build a SQLite knowledge graph per project. A FastAPI server, a Typer CLI (`ci`), an MCP server and a React dashboard read that graph. Optional LiteLLM chat goes through `ci_security` redaction. Indexing never mutates the source repository.

**Stack [Verified]:** Python 3.x with a `uv` workspace (`backend/pyproject.toml`, `backend/uv.lock`), FastAPI, Typer, SQLite, SQLAlchemy, `rustworkx` (graph analytics, optional `networkx` fallback), LiteLLM, `pathspec`. Frontend: Vite, React, React Flow, ELK layout, Vitest, Playwright, ESLint, Prettier.

**Layout [Verified]:**

| Area | Path |
| --- | --- |
| Core graph, views, algorithms | `backend/packages/core/src/ci_core/` (`insights.py`, `graph_algo.py`, `evidence.py`, `views/`, `db.py`) |
| Parsers | `backend/packages/parsers/` |
| Adapters | `backend/packages/adapters/django/` (Python: Django, FastAPI, Flask), `backend/packages/adapters/typescript/` |
| Indexer | `backend/packages/indexer/` |
| AI and security | `backend/packages/ai/`, `backend/packages/security/` |
| API, CLI, MCP | `backend/apps/api/`, `backend/apps/cli/`, `backend/apps/mcp/` |
| UI | `frontend/src/` (Vite dev server `:5173`, `API = "/api"`), `frontend/e2e/` |
| Benchmarks | `backend/benchmarks/` (fixtures, `repos/`, `harness/`) |
| Agent docs | `docs/ai/`, `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/` |

## 2. Current development status

**Branch FR-9 is 27 commits ahead of `main` before this docs commit (28 after) [Verified 2026-11-27].** Recent landed work, newest first [Verified, `git log`]:

- Healthchecks reviewed assertions and matrix enablement (`a043935`); benchmark harness, matrix and fixture assertions (`8b7acdb`).
- CLI and MCP explore acceptance tests (`14efc53`) and graph explore commands and tools (`ea7003c`): `ci node`, `ci explore neighborhood|relations`, `ci path`, `ci refs`, `ci source`; MCP `explore_neighborhood`, `list_relations`.
- Monorepo HTTP linking validation (`1bbde7f`); Next.js and workspace analysis, TypeScript analyzer v3 (`86620f7`).
- Graph evidence and provenance tiers across API and MCP (`af28b55`, `dd5614a`); `build_context` token budget (`c538beb`).
- Root `.gitignore` honoured via `pathspec` (`d71f9bd`).
- Hide tests by default, `ADAPTER_VERSION` bumped to 6 (`be14d89`); Explore hides test-scoped nodes when the Tests toggle is off (`d1ba80a`).
- Earlier: FR-3 enterprise readiness, FR-4 SCC/cycles, tooling gates, agent docs.

**PVA dashboard fix plan (the plan reviewed at the start of this session) is implemented in the committed code [Verified by code inspection, not by a live PVA run]:**

- Wave 1: `include_tests` and `is_test_node` in `ci_core/views/_common.py`, used by architecture, call_graph, integrations, explore; `hidden_tests` in view metadata. Tests: `test_views_tests_filter.py`.
- Wave 2: `ADAPTER_VERSION = "6"` (`adapter.py:49`); namespace package handling (`"namespace": True`, `adapter.py:420,480`); DI alias resolution (`_module_dep_alias_values`, `adapter.py:1509`); ER per-model field cap with `field_count` in the **view** (`views/er.py:56`, `test_er_view_field_cap.py`).
- Wave 3: sub-column layout by `column_rank` in `frontend/src/layout.ts:119`.
- **Not verified:** the acceptance pass on the real `pva-codal-backend` project (re-index, manual check of every section at `:5173`). Treat as outstanding.

**Benchmark harness M4.1 to M4.2.3 [Verified; committed in `8b7acdb` and `a043935`]:**

- Manifest `backend/benchmarks/repos/matrix.yaml`, per-repo `assertions.yaml`, harness package `backend/benchmarks/harness/`, CLIs `benchmark_assert.py`, `benchmark_run.py`, `benchmark_clone.py`, `benchmark_verify_licenses.py`, run output under `reports/benchmark-runs/`.
- **M4.2 milestones:** M4.2.0 readiness audit done; M4.2.1 external execution done; M4.2.2 first **human-reviewed external** calibration on **healthchecks/healthchecks** at pin `c1039ad23395162c5e2f17d324d8ccdaa60a1d14` — run `2026-11-27T124237Z`, report `reports/benchmark-runs/2026-11-27T124237Z/report.md`, **11/11** required assertions passed, index ~3.5s, 4192 nodes, 9197 edges; one optional assertion unsupported (excluded from required set). M4.2.3 documents this pass (docs-only). **M4.2.4 (2026-11-30):** second human-reviewed external, **fastapi/full-stack-fastapi-template** at pin `77e550a73bb49dd2967622c5ed11bf7a49603c93` (master lineage, 2 commits behind tip; repo targets Python 3.14, `deps.py` uses PEP 758 `except A, B:`, recovered by the 3.12 indexer). Run `2026-11-30T-m424-fastapi`, report `reports/benchmark-runs/2026-11-30T-m424-fastapi/report.md` (preserved in `353508d`): status **failed**, **10/15** required passed, 5 failed, 1 optional unsupported; index 0.78s, 151 files, 635 nodes, 1864 edges. Healthchecks in the same run stayed **11/11**; 9/9 fixtures pass. The 5 failures are adapter gaps, not weakened (see `docs/GAPS.md`): mount prefix, cross-module `Annotated` `INJECTS`, SQLModel `FK_TO`, `WRITES_MODEL` on `create_item`, hey-api `HTTP_CALLS`. `ci_core/insights.py` api-flow text claims mount prefixes "are already applied", which is false here; unchanged because M4.2.4 made no code changes. **M4.2.5 (2026-11-30):** third human-reviewed external, **miguelgrinberg/microblog** (Flask) at pin `a975ef64864354867c88e0ed3a17ba7d17dca752` (tip of `main`). Run `2026-11-30T-m425-microblog`, report `reports/benchmark-runs/2026-11-30T-m425-microblog/report.md`, three external rows: healthchecks **passed** 11/11, FastAPI **failed** 10/15 (unchanged), microblog **failed** 15/16 required (1 failed, 2 optional unsupported; 0.25s, 34 files, 228 nodes, 454 edges). The one failure is `FK_TO` for `sa.ForeignKey(User.id)` (Field keeps `foreign_key: 'User.id'`, no edge). Literal blueprint prefixes are applied. CLI exit 1 is expected while any enabled external has required failures.
- **Only `healthchecks`, `full-stack-fastapi-template` and `microblog` are enabled among externals;** the other three external entries (and three smoke baselines) stay disabled. This is not whole-matrix validation; nested Django `include()` and the negative ping-route assertion limits are documented in `docs/ai/testing-and-quality.md` and `repos/healthchecks/assertions.yaml` notes.

## 3. Technical decisions

Full list is in `docs/DECISIONS.md` (read it). Highlights:

- **Local-first, read-only indexing**; concurrent index uses `projects/<id>/index.lock` (never bypass). Per-project settings and saved views live in the data dir, not in the source repo.
- **`rustworkx` for SCC/cycles**, `networkx` optional; igraph and graph-tool excluded (GPL). Legal sign-off still pending per `docs/DECISIONS.md`.
- **SVG export is hand-written**, no `html-to-image`. Server-mode auth is an API-key prompt (`sessionStorage`, `X-API-Key`), SSO left to a reverse proxy.
- **Graph query params are bounded**; `/source` omits `abs_path` in server mode.
- **Test filtering is in the backend views** (shared `include_tests`), so API, MCP and UI agree. [Verified in code. The choice of backend over frontend was my recommendation in this session's plan review.]
- **ER field cap lives in the view, not the adapter**, so full field data stays queryable. [Verified in `er.py`; same recommendation origin.]
- **Evidence tiers** (`ci_core.evidence`) label edges as facts versus guesses; unresolved HTTP calls stay as node metadata, not synthetic edges.
- **Benchmarks:** assertions only count when the document is `human_reviewed`; unreviewed external runs report `smoke_only`, never an accuracy pass. Clones go only under `CI_DATA_DIR/sources/benchmarks/<slug>`, pinned to 40-char SHAs, no install or build scripts run.
- **Assumption [Assumed]:** the `ci serve` instance the user runs locally must not be restarted by an agent (CLAUDE.md pitfall).

## 4. Code changes

**Committed:** see section 2 and `git log main..HEAD`. 327 files changed versus `main` (`git diff --stat main..HEAD`).

**Benchmark work, committed 2026-11-27 [Verified, `git log`]:**

| Commit | Contents |
| --- | --- |
| `8b7acdb` feat(benchmarks): add benchmark harness, matrix and fixture assertions | `backend/pyproject.toml`, 4 `benchmark_*.py` CLIs, 12 `harness/*.py`, `repos/matrix.yaml` (healthchecks `enabled: false`), 17 non-healthchecks `assertions.yaml`, `test_benchmark_harness.py`, `test_harness_m412.py`, `test_license_verify.py` (38 files) |
| `a043935` feat(benchmarks): enable human-reviewed healthchecks external calibration | `repos/healthchecks/assertions.yaml`, `repos/matrix.yaml` (healthchecks `enabled: true`, reviewed notes), `test_harness_m421.py` (3 files) |
| docs commit (contains this file) | 14 docs: `CHANGELOG.md`, `docs/GAPS.md`, `docs/ai/testing-and-quality.md`, `docs/product-improvement-roadmap-2026.md`, `docs/ai/change-playbooks.md`, `docs/ai/README.md`, `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/01-doc-sync.mdc`, `README.md`, `CONTRIBUTING.md`, `docs/onboarding.md`, `docs/documentation-map.md`, this file |

`matrix.yaml` `commit:` lines carry `# pragma: allowlist secret` so the detect-secrets pre-commit hook accepts the pinned SHAs.

**Still uncommitted:** `reports/benchmark-runs/` (5 run folders, 28 files including 18 `edge_samples.jsonl`). Only `reports/benchmark-runs/2026-11-27T124237Z/report.md` and `results.json` are candidates to commit; the other run folders and all `edge_samples.jsonl` are scratch output.

**Known issues and limits:**

- Pytest, without `git` on PATH: 4 failures **reproduced** (`FileNotFoundError: 'git'`): `test_impact_with_git_base`, `test_git_dir_is_detected_for_hooks`, `test_cli_impact_base_ref_diffs_git_history`, `test_mcp_impact_of_working_tree_with_git_base`.
- Pytest, hook tests: 3 `test_cli_hook_*` failures were **observed in a prior restricted run** but **not reproduced** locally. A sandbox blocking writes under `.git/hooks` is a plausible cause; this is **unconfirmed**.
- With `git` on PATH, full backend: **360 passed** (see section 5).
- Not regressions: none of these tests or the code they exercise is in the working-tree diff.
- `docs/GAPS.md` backlog [Verified]: cross-group Explore edges are curves; FK resolution about 91% on the reference repo; Turborepo/Nx task graphs and inline server actions are partial; mypy strict not enabled on adapters, indexer, ai and apps.
- Full PVA acceptance not yet done (see section 2).

## 5. Testing and validation

Backend and docs re-run on 2026-11-27 [Verified]; frontend rows are from 2026-11-24 and were not re-run:

| Check | Result |
| --- | --- |
| `uv run pytest` (full backend, `git` on PATH) | 360 tests, 0 failures, 0 errors, 0 skipped |
| `uv run pytest` (full backend, `git` not on PATH) | 4 failures, all `FileNotFoundError: 'git'` (environment, see section 4) |
| Benchmark harness tests (`test_benchmark_harness.py`, `test_harness_m412.py`, `test_harness_m421.py`, `test_license_verify.py`) | 88 tests: 82 passed; 6 failed, all `test_matrix_external_licenses_verified_live` (`@pytest.mark.network`): `raw.githubusercontent.com` reset the connection from this machine. Earlier the same day all 88 passed. Re-run when the network is stable; offline gate is `-m "not network"` (82). |
| `benchmark_assert.py --all-fixtures --index` | 9 fixtures PASS, 20/20 required |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 130 files already formatted |
| `uv run mypy` | Success, 35 source files |
| `python3 scripts/check_ai_docs.py` | OK |
| `npm run lint` / `typecheck` / `format:check` | passed (2026-11-24) |
| `npm test` (Vitest) | 11 files, 56 tests passed (2026-11-24) |

**Not run:** `npm run build`, Playwright E2E (`frontend/e2e/`), any live-network benchmark (`--clone`, `--verify-licenses`), `benchmark_run.py --sample` against a fresh index, and the PVA manual pass.

**Commands** (shell note: `uv` is in `~/.local/bin` and `npm` under `~/.nvm/versions/node/v22.22.0/bin`; neither was on PATH in the agent shell, so add them):

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
cd frontend && npm run lint && npm run format:check && npm run typecheck && npm test && npm run build
python3 scripts/check_ai_docs.py
cd backend && uv run python benchmarks/benchmark_assert.py --all-fixtures --index
cd backend && uv run python benchmarks/benchmark_run.py --sample
```

**Outstanding coverage:** second external repo (pick after adapter or framework priority; do not auto-enable), precision labels from `edge_samples.jsonl`, E2E for the new `include_tests` toggle (assumed present in `e2e/`, not confirmed).

## 6. Pending tasks

Recommended sequence:

1. Commits 1 to 3 are done (`8b7acdb` harness, `a043935` healthchecks, then the docs commit). Remaining: optional commit 4 with only `reports/benchmark-runs/2026-11-27T124237Z/report.md` and `results.json`, plus an optional `.gitignore` rule for scratch runs; decide whether to delete the other run folders. Re-run the 6 live license tests when the network is stable. Ask the user before each `git commit`.
2. Run `npm run build` and Playwright E2E.
3. **M5.1** is done in the working tree (see `CHANGELOG.md`); pending: user re-review of the two FastAPI route locators (`/items` to `/api/v1/items`). **M4.2+:** healthchecks first external calibration is done (section 2); M4.2.3 and M4.2.3.1 documentation are done. The second and third externals (FastAPI M4.2.4, Microblog M4.2.5) are done. Next: M5 parser work for the FastAPI and Flask/SQLAlchemy gaps (see `docs/GAPS.md`), then re-run `--external` on the same pins; choose a **fourth** external only after deciding which gap to validate, review assertions, then enable **that single** entry (do not batch-enable the three remaining externals).
4. PVA acceptance: restart `ci serve` (ask the user first), full re-index of the PVA project, check every sidebar view at `http://localhost:5173/#/p=<project-id>&v=<view>` against the acceptance list in the plan (no test modules in Integrations by default, ETL/scripts/ots as packages, ER types without trailing `]`, `/v1/comps` guard column non-empty).
5. Backlog from `docs/GAPS.md` and `docs/product-improvement-roadmap-2026.md`.

**Blockers:** further external accuracy claims need per-repo human review (five externals not yet enabled); `rustworkx` legal sign-off pending; PVA verification needs the user's local project and running server.

## 7. Development instructions

- **Docs are part of the change.** Follow [docs/documentation-map.md](documentation-map.md) (canonical); summary also in `CLAUDE.md` / `AGENTS.md`. Add `CHANGELOG.md` lines for user-visible changes and `docs/DECISIONS.md` lines for dependencies or architecture. If code and docs disagree, the code wins.
- Never document from memory; copy names, paths and commands from code.
- Changing `NodeType`/`EdgeType`, node or edge properties, DB tables or ids: update `docs/ai/data-model.md` and `docs/architecture.md`, and bump the analyzer or adapter version.
- Do not restart a user's running `ci serve`. Do not bypass `index.lock`. `TYPE_CHECKING` and lazy imports affect cycle suggestions after re-index (Django `ADAPTER_VERSION`).
- Do not edit `backend/benchmarks/fixtures/` in doc-only tasks. Do not modify the PVA source repo; fixes belong here.
- Quality gates are in section 5. Backend line length is owned by the ruff formatter.
- Setup: `cd backend && uv sync --all-packages --group dev && cd ../frontend && npm ci`; run `uv run ci serve [--ui ../frontend/dist]` (`:8000`) and `npm run dev` (`:5173`).
- Data dir: `CI_DATA_DIR` (default `~/.codebase-intelligence`). Private GitHub needs `CI_GITHUB_TOKEN`; never write tokens into files or logs.
- Org doc style: DM Sans and DM Mono, light and dark palette tokens, avoid em dashes in generated documents.

## 8. Git status (refresh before trusting)

Run `git status --short` and `git log --oneline -5` locally; trust their output over this section.

- Branch `FR-10` (M4.2.5 commits `a2d2baf`, `3ca6ced`, `f0c81cf`; M5.1 adapter and docs changes are working-tree until the user approves commits). Earlier on `FR-9`: benchmark commits `8b7acdb` and `a043935`, followed by the docs commit, `49dcf23` (preserved healthchecks report), and the M4.2.4 commits `dd75c2c` (FastAPI assertions + matrix), `8c8ea9e` (docs) and `353508d` (preserved FastAPI report). Refresh with `git status` and `git log`.
- Expected after the docs commit: no tracked modifications; only `reports/benchmark-runs/` untracked (see section 4).
- **Important:** confirm with the user before deleting any run folder under `reports/benchmark-runs/`.

## 9. Next session instructions

Start here:

1. Read `CLAUDE.md`, `AGENTS.md`, [documentation-map.md](documentation-map.md), then this file. Skim `docs/ai/README.md` and `docs/DECISIONS.md`.
2. Run `git status` and `git log --oneline -5`. Confirm you are on `FR-9` and that the working tree still matches section 8.
3. Inspect, in order: `backend/benchmarks/repos/matrix.yaml`, `backend/benchmarks/harness/` (`evaluate.py`, `assertion_policy.py`, `run_repo.py`, `checkout.py`), `backend/benchmarks/benchmark_run.py`, then `backend/packages/core/tests/test_harness_m421.py`.

**Current state:** M4.2.2 first external assertion calibration passed on healthchecks (`2026-11-27T124237Z`, 11/11 required). M4.2.4 added FastAPI full-stack (`2026-11-30T-m424-fastapi`, 10/15 required, status `failed` by design). M4.2.3 and M4.2.3.1 document that pass across `CHANGELOG.md`, `docs/GAPS.md`, `docs/ai/testing-and-quality.md`, `docs/product-improvement-roadmap-2026.md`, `docs/documentation-map.md`, and this handoff. Harness commit and gate status may still lag (see section 4 to 5).

**Continue with:** execute the section 6 step 1 commit plan if the harness is still uncommitted (M4.2.3 docs are already done); then section 6 step 2 (frontend build and E2E); then M5 FastAPI and Flask parser work (section 6 step 3). Ask the user before committing, before restarting `ci serve`, and before enabling another matrix external.

**Verify before changing anything:** rerun the section 5 commands with `git` on PATH and confirm the same results (360 tests, 0 failures; formatter clean). Check that `ADAPTER_VERSION` is still `"6"`. Confirm whether the PVA acceptance pass was done by the user in the meantime.

**Limits of this handoff:** the conversation history available here covered only the plan review and an MCP cleanup request. I did not scan older transcripts, so decisions made in earlier sessions that are not in `docs/DECISIONS.md` or `CHANGELOG.md` may be missing. The MCP servers `Sanity` and `MCP_DOCKER` were reported unused; no settings were changed.

# Documentation map

*Last verified against repo layout: 2026-11-27. Maintainers and agents: start here before closing any behaviour-changing task.*

## Protocol (every change)

1. **Same diff as code** — update every doc whose statements your change falsifies.
2. **Source of truth is the repo** — copy paths, command names, flags, and signatures from the code you changed; never from memory.
3. **Changelog and decisions** — user-visible behaviour → [CHANGELOG.md](../CHANGELOG.md); new dependencies or architectural choices → [docs/DECISIONS.md](DECISIONS.md) (one line of justification).
4. **Conflicts** — if a doc disagrees with code, fix the doc and note it in the PR or agent summary.
5. **No duplicate top-level guides** — add depth to the file that already owns the topic (table below); do not invent parallel READMEs.
6. **Done message** — if nothing needed updating, say explicitly: `docs checked: <files>, no change needed`.
7. **Agent docs** — after edits under `docs/ai/`, `AGENTS.md`, `CLAUDE.md`, or `.cursor/rules/`, run `python scripts/check_ai_docs.py` from the repo root.

## Change-to-doc map (what to update when)

| If you change… | Update these files |
| --- | --- |
| HTTP routes, request/response shapes, error format (`detail`, `request_id`), auth | [docs/ai/api-reference.md](ai/api-reference.md), [.cursor/rules/11-api-routes.mdc](../.cursor/rules/11-api-routes.mdc) if conventions change, [docs/user-guide.md](user-guide.md) if user-visible |
| CLI commands or flags, MCP tools | [docs/ai/api-reference.md](ai/api-reference.md), [README.md](../README.md) quickstart, [integrations/README.md](../integrations/README.md) only if it lists the command |
| `NodeType` / `EdgeType`, node or edge `properties`, SQLite tables/columns, stable ids | [docs/ai/data-model.md](ai/data-model.md), [docs/architecture.md](architecture.md); bump analyzer/adapter version to force re-index |
| Analyzers, parsers, framework detection, roles/layers | [docs/ai/indexing-pipeline.md](ai/indexing-pipeline.md), [docs/architecture.md](architecture.md), regression fixture under `backend/benchmarks/fixtures/`, [docs/GAPS.md](GAPS.md) if a limit remains |
| Views, Explore levels, graph algorithms, suggestions | [docs/ai/architecture-map.md](ai/architecture-map.md), [docs/ai/frontend-guide.md](ai/frontend-guide.md) if UI changes, [docs/graph-architecture-research.md](graph-architecture-research.md) status |
| Frontend components, hash params, shortcuts, UX | [docs/ai/frontend-guide.md](ai/frontend-guide.md), [docs/user-guide.md](user-guide.md), [docs/DESIGN.md](DESIGN.md) for visual rules |
| Env vars, `ci_core/settings.py`, data dir layout (`CI_DATA_DIR`, clones) | [.env.example](../.env.example), [docs/onboarding.md](onboarding.md) env table, [docs/ai/runbook.md](ai/runbook.md), [README.md](../README.md) if quickstart |
| Dependencies, lint/type/test/CI, pre-commit | [CONTRIBUTING.md](../CONTRIBUTING.md), [docs/ai/testing-and-quality.md](ai/testing-and-quality.md), [docs/DECISIONS.md](DECISIONS.md) |
| **Benchmark harness** (`backend/benchmarks/harness/`, `benchmark_*.py`, `repos/matrix.yaml`, `repos/<slug>/assertions.yaml`, report output) | [docs/ai/testing-and-quality.md](ai/testing-and-quality.md), [docs/GAPS.md](GAPS.md) (partial/done), [CHANGELOG.md](../CHANGELOG.md) if operator-visible, [docs/product-improvement-roadmap-2026.md](product-improvement-roadmap-2026.md) milestone row, [docs/DEVELOPMENT_HANDOFF.md](DEVELOPMENT_HANDOFF.md) if active handoff session, [docs/ai/change-playbooks.md](ai/change-playbooks.md) benchmark playbook |
| Security, redaction, tokens, private clone | [docs/SECURITY.md](SECURITY.md), [docs/private-repos.md](private-repos.md), [.cursor/rules/40-security-privacy.mdc](../.cursor/rules/40-security-privacy.mdc) |
| Bug with non-obvious cause | [CHANGELOG.md](../CHANGELOG.md); [AGENTS.md](../AGENTS.md) / [CLAUDE.md](../CLAUDE.md) pitfall only if agents could repeat it |
| New user-visible product feature | [CHANGELOG.md](../CHANGELOG.md), [docs/user-guide.md](user-guide.md), [docs/GAPS.md](GAPS.md) (close gap when fixed) |
| Product strategy / phased delivery | [docs/product-improvement-roadmap-2026.md](product-improvement-roadmap-2026.md), [docs/GAPS.md](GAPS.md) |
| Session continuity for implementers | [docs/DEVELOPMENT_HANDOFF.md](DEVELOPMENT_HANDOFF.md) (regenerate or edit when major uncommitted work shifts) |

## File catalog (purpose and primary audience)

### Entry points

| Path | Purpose |
| --- | --- |
| [README.md](../README.md) | Product overview, quickstart, doc index for humans |
| [AGENTS.md](../AGENTS.md) | Tool-neutral agent boundaries, gates, doc protocol summary |
| [CLAUDE.md](../CLAUDE.md) | Claude Code entry: commands, pitfalls, doc protocol |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | PR quality gates, style, where to extend |
| **docs/documentation-map.md** (this file) | **Canonical change-to-doc map and doc catalog** |

### Humans — product and operations

| Path | Purpose |
| --- | --- |
| [docs/onboarding.md](onboarding.md) | Stack, data flow, run locally, view catalog |
| [docs/user-guide.md](user-guide.md) | Dashboard and CLI usage (screenshots) |
| [docs/architecture.md](architecture.md) | Pipeline, graph model, extension points |
| [docs/DESIGN.md](DESIGN.md) | UI tokens, contrast, layout rules |
| [docs/SECURITY.md](SECURITY.md) | Threat model, server mode, LLM redaction |
| [docs/private-repos.md](private-repos.md) | `CI_GITHUB_TOKEN`, clone behaviour |
| [docs/GAPS.md](GAPS.md) | Known limits and backlog (P0/P1/P2) |
| [docs/product-improvement-roadmap-2026.md](product-improvement-roadmap-2026.md) | 2026 improvement phases and status |
| [docs/DECISIONS.md](DECISIONS.md) | Architectural and dependency decisions |
| [docs/DEVELOPMENT_HANDOFF.md](DEVELOPMENT_HANDOFF.md) | Branch status, uncommitted work, next steps for a new session |
| [CHANGELOG.md](../CHANGELOG.md) | User-visible and notable engineering changes |

### Agents — deep modules (`docs/ai/`)

| Path | Purpose |
| --- | --- |
| [docs/ai/README.md](ai/README.md) | Index to module docs; links to this map |
| [docs/ai/api-reference.md](ai/api-reference.md) | HTTP, CLI, MCP contracts |
| [docs/ai/data-model.md](ai/data-model.md) | Nodes, edges, SQLite, `GraphIndex` |
| [docs/ai/indexing-pipeline.md](ai/indexing-pipeline.md) | Analyze, incremental, jobs |
| [docs/ai/architecture-map.md](ai/architecture-map.md) | Packages and request lifecycle |
| [docs/ai/frontend-guide.md](ai/frontend-guide.md) | React app state, views, tests |
| [docs/ai/testing-and-quality.md](ai/testing-and-quality.md) | Gates, CI, **benchmark harness commands** |
| [docs/ai/runbook.md](ai/runbook.md) | Data dir, env, common failures |
| [docs/ai/change-playbooks.md](ai/change-playbooks.md) | Step checklists (HTTP, views, benchmarks, …) |

### Research and market (reference, not runbooks)

| Path | Purpose |
| --- | --- |
| [docs/graph-architecture-research.md](graph-architecture-research.md) | Graph library and algorithm research |
| [docs/competitive-notes.md](competitive-notes.md) | Competitor comparison |
| [docs/RESEARCH.md](RESEARCH.md) | Research index |
| [research_notes/](research_notes/) | Working notes (not gate docs) |
| [reports/](reports/) | Generated or authored reports (e.g. benchmark runs under `reports/benchmark-runs/`) |

### Cursor rules

| Path | Purpose |
| --- | --- |
| [.cursor/rules/01-doc-sync.mdc](../.cursor/rules/01-doc-sync.mdc) | Always-on doc protocol pointer |
| [.cursor/rules/00-project-overview.mdc](../.cursor/rules/00-project-overview.mdc) | Layout and hard rules |
| [.cursor/rules/40-security-privacy.mdc](../.cursor/rules/40-security-privacy.mdc) | Local-first and tokens |

## Benchmark harness (where it is documented)

| Topic | Code / data | Documented in |
| --- | --- | --- |
| Matrix of fixtures and external repos | `backend/benchmarks/repos/matrix.yaml` | [testing-and-quality.md § Benchmarks](ai/testing-and-quality.md#benchmarks) |
| Ground-truth YAML per repo | `backend/benchmarks/repos/<slug>/assertions.yaml` | Same; policy: document `reviewer_status: human_reviewed` before accuracy claims |
| Harness implementation | `backend/benchmarks/harness/` | [change-playbooks.md § Benchmark](ai/change-playbooks.md#benchmark-harness-and-external-assertions) |
| CLIs | `benchmark_assert.py`, `benchmark_run.py`, `benchmark_clone.py`, `benchmark_verify_licenses.py` | [testing-and-quality.md](ai/testing-and-quality.md) |
| Pinned clones | `$CI_DATA_DIR/sources/benchmarks/<slug>` | [runbook.md](ai/runbook.md), [private-repos.md](private-repos.md) |
| Run output | `reports/benchmark-runs/<run-id>/` | Committed sample optional; usually gitignored |
| First human-reviewed external (**healthchecks**, M4.2.2–M4.2.3) | [healthchecks/healthchecks](https://github.com/healthchecks/healthchecks); pin `c1039ad23395162c5e2f17d324d8ccdaa60a1d14`; enabled external in matrix (with FastAPI and Microblog below); run `2026-11-27T124237Z` → `reports/benchmark-runs/2026-11-27T124237Z/report.md`; **11/11** required passed; optional `hc-check-no-direct-fk-user` **unsupported** (excluded from denominator). Not whole-matrix validation; three other externals and three smoke baselines stay disabled | [CHANGELOG.md](../CHANGELOG.md), [testing-and-quality.md § Benchmarks](ai/testing-and-quality.md#benchmarks), `backend/benchmarks/repos/healthchecks/assertions.yaml` |
| Second human-reviewed external (**full-stack-fastapi-template**, M4.2.4) | [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template); pin `77e550a73bb49dd2967622c5ed11bf7a49603c93`; run `2026-11-30T-m424-fastapi` → `reports/benchmark-runs/2026-11-30T-m424-fastapi/report.md` (preserved in `353508d` via the `.gitignore` whitelist); **10/15** required passed, **5 failed**, 1 optional unsupported; overall `failed`. **A failed calibration is a valid result**: required failures are adapter-gap evidence and must not be weakened or removed. Not general FastAPI accuracy | [CHANGELOG.md](../CHANGELOG.md), [GAPS.md](GAPS.md), [testing-and-quality.md § Benchmarks](ai/testing-and-quality.md#benchmarks), `backend/benchmarks/repos/full-stack-fastapi-template/assertions.yaml` |
| Third human-reviewed external (**microblog**, Flask, M4.2.5) | [miguelgrinberg/microblog](https://github.com/miguelgrinberg/microblog); pin `a975ef64864354867c88e0ed3a17ba7d17dca752` (tip of `main`); run `2026-11-30T-m425-microblog` → `reports/benchmark-runs/2026-11-30T-m425-microblog/report.md` (preserved via the `.gitignore` whitelist, same pattern as `49dcf23` and `353508d`); **15/16** required passed, **1 failed** (`FK_TO` for `ForeignKey(User.id)`), 2 optional unsupported; overall `failed`. **A failed calibration is a valid result** and must not be weakened or removed. Not general Flask or SQLAlchemy accuracy | [CHANGELOG.md](../CHANGELOG.md), [GAPS.md](GAPS.md), [testing-and-quality.md § Benchmarks](ai/testing-and-quality.md#benchmarks), `backend/benchmarks/repos/microblog/assertions.yaml` |

## Cross-links

- Shorter duplicate map: [docs/ai/README.md#change-to-doc-map](ai/README.md#change-to-doc-map)
- Cursor always-on rule: [.cursor/rules/01-doc-sync.mdc](../.cursor/rules/01-doc-sync.mdc)

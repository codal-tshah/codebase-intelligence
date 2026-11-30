# Gap analysis

Inputs:
- the audit in [audit-report.md](audit-report.md) §0, with screenshots in `docs/ui-review/before/`
- [RESEARCH.md](RESEARCH.md)
- [competitive-notes.md](competitive-notes.md)

Effort: S < ½ day, M ≈ 1–2 days, L > 2 days. Status reflects this pass; how each item was verified is in [REPORT.md](REPORT.md).

**Architecture:** none of these gaps needs an architecture change. Server-side identity (SSO, RBAC) is the closest. It is planned as a reverse-proxy integration on top of the existing API-key middleware, so the stack stays as is.

## P0: blocks enterprise use or misleads users

| # | Gap | Why it matters | Source | Effort | Status |
|---|---|---|---|---|---|
| 1 | Explore group title hidden under its children: the header is ~70px but 40px was reserved | A group's name is unreadable once expanded (`before/large-explore-expanded.png`) | Audit | S | Done |
| 2 | Fonts loaded from Google Fonts CDN | Breaks offline and air-gapped use; sends viewer IPs to a third party | Audit, constraint | S | Done (vendored `@fontsource`) |
| 3 | Dashboard can't authenticate in server mode | The shared server is unusable from the UI | Audit | M | Done (key prompt on 401, `X-API-Key` header) |
| 4 | Unbounded graph query params (`expanded`, ids, `path`) | Cheap DoS and log flooding | Security review | S | Done |
| 5 | Selection dims too much on large Explore graphs; dimming can't be turned off | Users lose context; looks broken | Audit (known issue) | S | Done (softer dim plus a "Dim unrelated" toggle) |
| 6 | Toolbar wraps to two rows (breadcrumbs, or width ≤1280) | Eats canvas height on laptops | Audit (known issue) | S | Done (single row; breadcrumbs move onto the canvas) |
| 7 | No ESLint, E2E or a11y check in CI | Regressions in the 1.6k-line UI go unnoticed | Audit | M | Done (ESLint, Playwright E2E, axe) |
| 8 | `/source` returns `abs_path` in server mode | Leaks the server filesystem layout to API clients | Security review | S | Done (omitted in server mode) |

## P1: expected by enterprise users

| # | Gap | Why it matters | Source | Effort | Status |
|---|---|---|---|---|---|
| 9 | Text unreadable at fit zoom on dense views | Layers on NetBox (220 nodes) is a grey blur | Audit; yFiles LOD guidance | S | Done (semantic zoom: 3 levels) |
| 10 | No per-view export (SVG, PNG, Mermaid, Markdown) | Sharing diagrams in PRs, docs and client decks | Research §2 | M | Done (client-side, no dependency) |
| 11 | Node type is shown by a 3px tick only; no soft tints | Weak scanning; colour-only signal | Prompt, Primer | S | Done (tints plus icon plus label; contrast table) |
| 12 | Selection is colour-only (1px border plus glow) | WCAG non-text contrast; not obvious | Primer, WCAG 1.4.11 | S | Done (accent-soft fill, 2px border, accent bar) |
| 13 | Package Inspector shows "No source" or an empty `__init__` | Dead end for the most common Explore click | Audit (known issue) | S | Done (lists children) |
| 14 | Overview card takes ~110px in Explore | Less canvas on the view that needs it most | Audit | S | Done (auto-compact in Explore) |
| 15 | Keyboard: focused graph node can't be opened with Enter | Keyboard users can't reach the Inspector | WCAG 2.1.1 | S | Done |
| 16 | Explore and Jobs share the fallback globe icon | Ambiguous navigation | Audit | S | Done |
| 17 | Edge legend missing (solid vs dashed, inferred) | Users don't know dashed means inferred or low confidence | Prompt | S | Done |
| 18 | Editing the URL hash in an open tab does nothing | Shared links pasted into an open tab don't navigate | Audit | S | Done (`hashchange` listener) |
| 19 | `App.tsx` ≈1,630 lines with Explore layout and camera inline | Risky to change | Audit | M | Done (Explore layout and camera moved to `explore/useExploreLayout.ts`) |
| 20 | Dependency audit not run | Supply-chain hygiene | Prompt | S | Done (see SECURITY.md) |
| 21 | Docker image never built | Deployment story unproven | Audit | S | Done: built and run; pinned `uv`, non-root, healthcheck, cached deps layer; E2E passes against the container |
| 21a | Server-mode `HEALTHCHECK` got 401 (`/api/health` not exempt under the `/api` mount) | Every server-mode container would report unhealthy | Found while verifying Docker | S | Done (+ test) |
| 21b | Suggestions panel missing in the dashboard; the list was 100% hotspots on large repos | Reviewers never saw the leads; other kinds crowded out | competitive-notes, review | S | Done (*Improve* tab, per-kind balancing) |
| 21c | `/summary` recomputed on every load (~0.8–1s on 18k nodes) | Slowest request on dashboard load | Perf | S | Done (cached until the index changes) |
| 21d | MCP `index_project` accepted paths only | Agents couldn't ingest a GitHub URL | review-2026-11 | S | Done (local mode) |
| 22 | No user guide, contributing guide or changelog | Onboarding friction | Prompt | S | Done |
| 23 | No dependency licence inventory | Enterprise legal review | Prompt | S | Done (`docs/LICENSES.md`) |

## P2: roadmap

| # | Gap | Why it matters | Source | Effort |
|---|---|---|---|---|
| 24 | Dark theme | Preference; long sessions | Prompt | M (graph colours are TS constants, not CSS tokens yet) |
| 25 | SSO (OIDC/SAML), RBAC, audit log | Enterprise identity | Swimm, Sourcegraph | L (recommended: oauth2-proxy in front plus the `X-Forwarded-User` audit log) |
| 26 | Saved, named views | Teams revisit the same slices | Research §2 | M |
| 27 | Commit-to-commit visual diff | PR review | Greptile, Swimm | L |
| 28 | Packaged GitHub Action (`ci impact --fail-on`, `ci docs`) | CI adoption | CodeBoarding, Swimm | S |
| 29 | Shared graph cache across workers (graph cache is per process) | Horizontal scale | Audit | M |
| 30 | Sequence diagrams for a traced endpoint | Code Wiki parity | Research | M |
| 31 | Prettier enforced across the frontend | Formatting consistency | Prompt | S | Done (2026-11-19) |
| 32 | Virtualised Inspector lists for 1k+ children | Very large packages | Perf | S |
| 33 | Real-LLM agent smoke test | Only the fake LiteLLM is tested | Audit | S (needs a provider key) |

## Code quality ratchet (2026-11-19)

| Area | Status |
|---|---|
| Mypy `strict` on `ci_adapters_django`, `ci_adapters_typescript`, `ci_indexer`, `ci_ai`, apps | Not started (~300+ errors if tests included; adapters/adapters ~80 src files) |
| Mypy on `ci_core.db` (SQLAlchemy row mapping) | Deferred; excluded pending sqlalchemy mypy plugin sign-off |
| `eslint-plugin-react` flat config on ESLint 10 | Blocked on plugin release; hooks + jsx-a11y in use |
| TS `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride` | Not enabled (est. 50+ fixes; enable in a dedicated pass) |
| Stylelint on `src/styles.css` | Skipped (token file; low signal for churn) |
| `react-hooks/exhaustive-deps` as error | Still `warn`; 0 warnings today — flip when a stray effect appears |

## FR-3 status (2026-11-16)

Done in FR-3: selection trace (direction, multi-hop), shared popover, depth levels 1…N/All, API flow pipeline, project remove/rename/settings/saved views, audit log, status page, git-pull refresh (hooks plus auto-refresh), gzip, router split, analyzer fixes from real-repo validation (see CHANGELOG).

Remaining backlog:
- **P0:** none known.
- **P1:**
  - ~~Next.js / monorepo fixture coverage~~ **Done** (2026-11-24): workspace manifest parsing + App/Pages Next extraction with benchmarks; Turborepo/Nx task graphs and inline server actions remain partial.
  - ~~Reproducible OSS benchmark harness~~ **Partial** (2026-11-27): M4.1 fixture calibration; M4.2.1 external execution; **first human-reviewed external calibration** on **healthchecks** at pin `c1039ad23395162c5e2f17d324d8ccdaa60a1d14` — **11/11** required assertions passed (`reports/benchmark-runs/2026-11-27T124237Z/report.md`); optional `hc-check-no-direct-fk-user` unsupported. **Not** a whole-matrix or general Django accuracy claim: one repo only; three other externals (and three smoke baselines) stay disabled; FastAPI full-stack (M4.2.4) and Flask Microblog (M4.2.5) were added as reviewed externals (see next items); nested Django `include()` routing remains an adapter gap; negative ping-route assertion is a narrow regression guard only. Next external repo: enable only after choosing which framework or adapter gap to validate next. Doc index: [documentation-map.md](documentation-map.md).
  - **FastAPI full-stack adapter gaps (M4.2.4, 2026-11-30)**, found by the second human-reviewed external, `full-stack-fastapi-template` at pin `77e550a73bb49dd2967622c5ed11bf7a49603c93` (10/15 required passed, 5 failed; report `reports/benchmark-runs/2026-11-30T-m424-fastapi/report.md`): (1) **FastAPI mount prefix:** `include_router(..., prefix=settings.API_V1_STR)` is not applied; the graph names the endpoint `/items` and drops the trailing slash while the source mounts `/api/v1/items/`. Code read, not yet tested by a change: `_kw_str` in `ci_adapters_django/adapter.py` accepts only string literals and `_join_route` strips slashes. `insights.py` still states mount prefixes "are already applied", which is false for this case. (2) **Cross-module `Annotated` DI:** `SessionDep = Annotated[Session, Depends(get_db)]` works inside `deps.py` (2 `INJECTS` edges) but `read_items` in another module gets no `INJECTS` to `get_db`. (3) **SQLModel `Field(foreign_key="user.id")`:** `FK_TO` count is 0 graph-wide. (4) **ORM writes:** `create_item` (`session.add` / `commit`) has no `WRITES_MODEL`; `update_item` and `delete_item` likewise have only `READS_MODEL`. (5) **Generated hey-api client:** `HTTP_CALLS` count is 0; only 2 http calls detected, both unresolved in `frontend/tests/utils/mailpit.ts`; fixing the prefix alone would not close the end-to-end link. Unsupported by model: SQLModel `Relationship()` has no edge type (not `FK_TO`). Harness note: `resolve_endpoint` ignores `line`, so duplicate endpoint names are only safe as `edge_exists` sources via `resolve_entity`. One template at one commit; not a general FastAPI claim. **M5.1 (2026-12-01):** gaps (1) and (3) narrowed. Prefixes from traceable constants now apply (graph names the endpoint `/api/v1/items`); the trailing slash is still stripped by the `_join_route` convention, so `fsft-endpoint-items-collection-v1` still fails. SQLModel `Field(foreign_key=...)` now emits `FK_TO` (`fsft-fk-item-owner-to-user` passes). Gaps (2), (4) and (5) remain. Two route assertions (`fsft-route-get-items-to-read-items`, `fsft-route-post-items-to-create-item`) locate the endpoint by the old name `/items` and failed on locator drift; M5.1b renamed those two locators to `/api/v1/items` (approved by codal-tshah), and FastAPI now scores 11/15.
  - **Flask / SQLAlchemy `FK_TO` gap (M4.2.5, 2026-11-30)**, found by the third human-reviewed external, `microblog` at pin `a975ef64864354867c88e0ed3a17ba7d17dca752` (15/16 required passed, 1 failed; report `reports/benchmark-runs/2026-11-30T-m425-microblog/report.md`): `sa.ForeignKey(User.id)` (class-attribute form, `app/models.py:293`, also 305, 307, 327, 342) is stored as `foreign_key: 'User.id'` on the Field node but no `FK_TO` edge exists (0 graph-wide). Code read, not tested by a change: `ci_adapters_django/adapter.py` looks the target up in `tablenames`, populated only from an explicit string `__tablename__` or SQLModel `table=True`, so Flask-SQLAlchemy implicit table names and the class-name key `User` miss. Not extracted either: `sa.Table(...)` association tables such as `followers` (no Table node), `url_for('bp.endpoint')` references, and Flask hooks (`before_app_request`, `app_errorhandler`; `MIDDLEWARE` has 0 edges). Unsupported by model: `relationship()` (no edge type) and Jinja `render_template` (no Template node type). Working: literal `url_prefix` blueprint mounts (`/auth`, `/api`), stacked route decorators, same-path/different-method endpoints, `READS_MODEL` / `WRITES_MODEL`, function-scope lazy imports. One app at one commit; not a general Flask claim. **M5.1 (2026-12-01):** `FK_TO` gap closed. `ForeignKey(User.id)` resolves through symbols, and implicit Flask-SQLAlchemy table names resolve string refs (`mb-fk-post-to-user` passes; 16/16). The other listed items remain.
  - ~~Honour `.gitignore` during discovery~~ **Done** (2026-11-23): root `.gitignore` via `pathspec`; `.ciignore` and project patterns unchanged).
  - Cross-group edges in Explore are curves; only sibling edges get ELK orthogonal routes.
  - FK resolution is about 91% on the reference repo. `ForeignKey(Model.id)` and Flask-SQLAlchemy implicit table names are handled since M5.1; computed or otherwise non-literal targets are still missed.
  - External services are linked at module level (import), not per function.
  - Per-user roles (admin vs read-only) in server mode.
  - Audit log rotation.
- **P2:**
  - Watch mode without git (file-system events).
  - Saved views are per instance, not per user.
  - SSO/OIDC in front of server mode.
  - Signed exports.

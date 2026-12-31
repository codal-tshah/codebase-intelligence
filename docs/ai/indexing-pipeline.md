# Indexing pipeline

*Last verified against code: `backend/packages/indexer/src/ci_indexer/pipeline.py`, `backend/packages/indexer/src/ci_indexer/changes.py`, `backend/packages/indexer/src/ci_indexer/analyzers.py`, `backend/packages/core/src/ci_core/analysis.py`, `backend/packages/adapters/django/src/ci_adapters_django/adapter.py`, `backend/apps/api/src/ci_api/autorefresh.py`.*

## Stages

1. **Discover files** — `ci_parsers.files.list_*` with built-in skip dirs, repository **root** `.gitignore` (via `pathspec`; negation supported), optional `.ciignore`, and size caps. Nested `.gitignore` files in subdirectories are **not** applied (only the repo root file).
2. **Analyze** — `ci_indexer.analyzers.analyze_project` runs registered analyzers (entry points `codebase_intelligence.analyzers`). TypeScript analysis discovers **npm/pnpm workspace** package roots from root `package.json` `workspaces` and `pnpm-workspace.yaml`, then merges those `package.json` files with per-file parent walking. Next.js detection requires identifiable `app/` or `pages/` structure (or extracted Next routes/middleware); a `next` dependency alone does not tag the project.
3. **Merge** — `ci_core.analysis.merge_results`, `link_http_calls` (cross-stack HTTP edges). For each static client call, `match_endpoint` records `literal`, `proxy_prefix`, or `ambiguous` matches on `HTTP_CALLS` edges and matching `http_calls[]` rows (`ambiguous` when multiple endpoints tie — confidence capped at 0.68, evidence **medium**). External hosts become `DEPENDS_ON` with `match_variant: external`; unmatched locals get `match_variant: unresolved` on the call record only (no fake edge). Pages Router API handlers emit `methods: ["ANY"]`; the linker accepts any HTTP verb against `ANY` but prefers a verb-specific route when both match the path.
4. **Persist** — `IndexPipeline` rewrites SQLite; updates fingerprints; optional chunk embeddings.
5. **Serve** — `GraphStore.load_index()` invalidates cache on DB change.

## Incremental classification (`changes.py`)

| Level | When |
| --- | --- |
| `SKIP` | No file changes |
| `PARTIAL` | Few cosmetic edits |
| `ARCHITECTURE` | Added/removed files or structural roles (settings, urls, models, …) |
| `FULL` | No baseline, `force`, adapter **version** change, or >50% files touched |

Combined analyzer version string bumps → `FULL` rebuild.

## Adapter versioning

Django: `ADAPTER_VERSION = "9"` in `adapter.py` (v7: mount prefixes; v8: cross-module `INJECTS`, `WRITES_MODEL`; v9: FastAPI `@router.get("/")` collection routes set `qualified_name` with trailing slash while `name` stays normalised; SQLAlchemy/SQLModel `relationship()`/`Relationship()` emit `RELATES_TO`, not `FK_TO`). TypeScript: `ANALYZER_VERSION = "3"` in `ci_adapters_typescript/analyzer.py` (workspace manifest discovery, Next.js App/Pages routes, layout links, middleware matchers, client/server directives, package `exports` resolution; options-object HTTP clients including hey-api `(options?.client ?? client).get({ url })`). Bump when edge semantics change so existing projects re-index.

Python mount prefixes and foreign keys (adapter v7):

- `include_router(prefix=...)`, `register_blueprint(url_prefix=...)` and `APIRouter(prefix=...)` accept a string literal, a module-level `NAME = "lit"` (local or imported), `Class.ATTR`, or `instance.ATTR` where `instance = Class()` is a module-level assignment and `ATTR` is a string class default (pydantic `Settings` pattern). Anything else (calls, f-strings, `os.environ`) is treated as no prefix, as before. `_join_route` still strips trailing slashes, so `@router.get("/")` under `/api/v1` + `/items` is named `/api/v1/items`, not `/api/v1/items/`.
- `FK_TO` targets: `ForeignKey("table.col")` via explicit `__tablename__`, SQLModel `table=True`, or the Flask-SQLAlchemy implicit name (snake_case class name, only for `db.Model` subclasses without `__tablename__`); `ForeignKey(Model.col)` via symbol resolution; SQLModel `Field(foreign_key="table.col")` on the Django-style field path. A table name claimed by two models, or an unresolvable reference, emits no edge.

## Concurrency

`index.lock` (fcntl) + per-process `threading.Lock`; `index_in_progress()` blocks project delete. API startup marks orphan `running` jobs failed.

## Git hooks (`ci hook install`)

Hooks: `post-commit`, `post-merge`, `post-checkout`, `post-rewrite` — background incremental re-index of repo at hook path.

## Auto-refresh

Env `CI_AUTO_REFRESH_SECONDS` (default `60`, `0` off). API loop (`autorefresh.py`) incremental-indexes projects with `settings.auto_refresh` when `git HEAD` differs from indexed `commit_sha`.

## Jobs

`IndexJobRecord` statuses: `pending`, `running`, `completed`, `failed`. Poll `GET .../jobs/{id}` or CLI JSON.

## Failure behaviour

Failed job stores `error` on job row; graph from last successful index remains until a successful rewrite.

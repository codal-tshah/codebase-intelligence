# Benchmark run

Generated: 2026-11-30T20:02:57.826375+00:00

## Summary

- **run_id**: `2026-12-01T-m51-recalibration`
- **manifest_version**: `1`
- **fixture_calibration**: 9/9 passed, 0 failed
- **external_smoke**: ran=True
  - selected=3; passed=2 failed=1 smoke_only=0 error=0
  - External smoke indexing executed for enabled matrix entries.
  - Exit: Non-zero exit when fixture calibration fails, or any external index/checkout error, or reviewed assertion failures. smoke_only is indexing-only success (not an accuracy pass).
- **license_verification**: not run (opt-in with `--verify-licenses`)
- **manual_precision**: not reviewed (no labeled edge samples in this run)
- **workflow_verification** (CLI/MCP/dashboard): not_run

Fixture calibration uses one index pass per repository (`index_repo_once`).
External smoke indexing never runs package installs or repository build scripts.


## Fixture calibration

### fullstack_app
- Calibration status: **pass**
- Required: 5/5 (must_find 5/5, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `fs-endpoint-list-items` (must_find, node_exists): **passed**
- `fs-http-list-items` (must_find, edge_exists): **passed; evidence tier=high reason=http_literal_route_match**
- `fs-http-get-item` (must_find, edge_exists): **passed; evidence tier=high reason=http_literal_route_match**
- `fs-reads-model-list-items` (must_find, edge_exists): **passed**
- `fs-fk-order-item` (must_find, edge_exists): **passed**

- Performance: index 0.092s, nodes 88, edges 158, db 0.369 MB

### synthetic_django
- Calibration status: **pass**
- Required: 2/2 (must_find 2/2, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `dj-urlconf-items` (must_find, node_exists): **passed**
- `dj-reads-item-model` (must_find, edge_exists): **passed**

- Performance: index 0.044s, nodes 52, edges 87, db 0.242 MB

### layered_fastapi
- Calibration status: **pass**
- Required: 1/1 (must_find 1/1, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 1

Per-assertion outcomes:

- `lf-list-widgets-endpoint` (must_find, node_exists): **passed**
- `lf-route-to-service` (optional, edge_exists): **ambiguous**

- Performance: index 0.059s, nodes 77, edges 119, db 0.311 MB

### mixed_monorepo
- Calibration status: **pass**
- Required: 3/3 (must_find 3/3, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `mixed-http-load-items` (must_find, edge_exists): **passed; evidence tier=high reason=http_literal_route_match**
- `mixed-cross-package-import` (must_find, edge_exists): **passed**
- `mixed-package-ui-shared` (must_find, node_exists): **passed**

- Performance: index 0.03s, nodes 19, edges 26, db 0.135 MB

### duplicate_routes_monorepo
- Calibration status: **pass**
- Required: 3/3 (must_find 2/2, must_not_find 1/1)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `dup-shop-local-match` (must_find, edge_exists): **passed; evidence tier=high reason=http_literal_route_match**
- `dup-gateway-ambiguous` (must_find, edge_exists): **passed; evidence tier=medium reason=http_ambiguous_route_match**
- `dup-shop-not-billing-route` (must_not_find, negative): **passed** — expected absence confirmed

- Performance: index 0.027s, nodes 20, edges 25, db 0.131 MB

### next_app_router_min
- Calibration status: **pass**
- Required: 2/2 (must_find 2/2, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `next-app-page` (must_find, node_exists): **passed**
- `next-api-items-route` (must_find, node_exists): **passed**

- Performance: index 0.027s, nodes 21, edges 27, db 0.143 MB

### next_pages_router
- Calibration status: **pass**
- Required: 1/1 (must_find 1/1, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `npr-pages-index` (must_find, node_exists): **passed**

- Performance: index 0.021s, nodes 10, edges 11, db 0.111 MB

### workspace_npm
- Calibration status: **pass**
- Required: 2/2 (must_find 2/2, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `wsnpm-cross-package-import` (must_find, edge_exists): **passed**
- `wsnpm-package-shared` (must_find, node_exists): **passed**

- Performance: index 0.023s, nodes 9, edges 10, db 0.106 MB

### workspace_pnpm
- Calibration status: **pass**
- Required: 1/1 (must_find 1/1, must_not_find 0/0)
- Optional skipped: 0; unsupported: 0; ambiguous: 0

Per-assertion outcomes:

- `wspnpm-package-core` (must_find, node_exists): **passed**

- Performance: index 0.021s, nodes 6, edges 6, db 0.106 MB


## External repositories

### healthchecks
- URL: `https://github.com/healthchecks/healthchecks`
- Matrix pin: `c1039ad23395`
- Checked out: `c1039ad23395`
- Index: **passed**
- Assertions: **passed**
- Overall: **passed**
- Required: 11/11

Per-assertion outcomes:

- `hc-endpoint-ping-uuid` (must_find, node_exists): **passed**
- `hc-route-ping-to-handler` (must_find, edge_exists): **passed**
- `hc-endpoint-ping-slug` (must_find, node_exists): **passed**
- `hc-route-ping-slug-to-handler` (must_find, edge_exists): **passed**
- `hc-handler-ping-qualified` (must_find, node_exists): **passed**
- `hc-ping-reads-check-model` (must_find, edge_exists): **passed**
- `hc-ping-by-slug-reads-check` (must_find, edge_exists): **passed**
- `hc-model-check` (must_find, node_exists): **passed**
- `hc-fk-ping-to-check` (must_find, edge_exists): **passed**
- `hc-fk-check-to-project` (must_find, edge_exists): **passed**
- `hc-ping-route-not-single-handler` (must_not_find, negative): **passed** — expected absence confirmed
- `hc-check-no-direct-fk-user` (optional, negative): **unsupported** — Not graph-testable with current index and evaluator: inner edge_exists fails when User
target cannot be resolved (or mismatches UserAnnotations), and _eval_negative maps any
inner failure to pass — indistinguishable from true FK absence. Source-level absence
documented in document notes (Check fields 193-223; only project FK at 198).

- Performance: index 3.665s, nodes 4192, edges 9197, db 24.756 MB

### full-stack-fastapi-template
- URL: `https://github.com/fastapi/full-stack-fastapi-template`
- Matrix pin: `77e550a73bb4`
- Checked out: `77e550a73bb4`
- Index: **passed**
- Assertions: **failed**
- Overall: **failed**
- Required: 9/15

Per-assertion outcomes:

- `fsft-endpoint-items-collection-v1` (must_find, node_exists): **failed** — no qualified_name 'app.api.routes.items:GET /api/v1/items/'
- `fsft-route-get-items-to-read-items` (must_find, edge_exists): **failed** — ambiguous resolution (ambiguous)
- `fsft-route-post-items-to-create-item` (must_find, edge_exists): **failed** — ambiguous resolution (ambiguous)
- `fsft-injects-current-user-to-get-db` (must_find, edge_exists): **passed**
- `fsft-injects-superuser-to-current-user` (must_find, edge_exists): **passed**
- `fsft-injects-read-items-to-get-db` (must_find, edge_exists): **failed** — missing INJECTS out read_items -> get_db
- `fsft-model-user-detected` (must_find, node_exists): **passed**
- `fsft-model-item-detected` (must_find, node_exists): **passed**
- `fsft-fk-item-owner-to-user` (must_find, edge_exists): **passed**
- `fsft-relationship-user-items` (optional, edge_exists): **unsupported** — Not representable in the current graph model. ci_core.models.EdgeType has no association/relationship member (CONTAINS, IMPORTS, CALLS, ROUTES_TO, HANDLES, READS_MODEL, WRITES_MODEL, FK_TO, QUERIES, DEPENDS_ON, SUBSCRIBES, MIDDLEWARE, RENDERS, HTTP_CALLS, INJECTS). Asserting FK_TO would be a different and incorrect claim, because Relationship(back_populates=...) is an ORM navigation property rather than a database foreign key. Recorded as a source observation only; excluded from the required denominator.
- `fsft-read-items-reads-item-model` (must_find, edge_exists): **passed**
- `fsft-create-item-writes-item-model` (must_find, edge_exists): **failed** — missing WRITES_MODEL out create_item -> Item
- `fsft-additem-calls-create-item-sdk` (must_find, edge_exists): **passed**
- `fsft-sdk-read-items-http-call` (must_find, edge_exists): **failed** — no matching HTTP_CALLS from ItemsService.readItems with evidence constraints
- `fsft-import-items-module-to-deps` (must_find, edge_exists): **passed**
- `fsft-import-frontend-items-to-client` (must_find, edge_exists): **passed**
- Performance: index 0.679s, nodes 635, edges 1865, db 4.186 MB

### microblog
- URL: `https://github.com/miguelgrinberg/microblog`
- Matrix pin: `a975ef648643`
- Checked out: `a975ef648643`
- Index: **passed**
- Assertions: **passed**
- Overall: **passed**
- Required: 16/16

Per-assertion outcomes:

- `mb-endpoint-auth-login` (must_find, node_exists): **passed**
- `mb-route-auth-login-to-handler` (must_find, edge_exists): **passed**
- `mb-route-root-to-index` (must_find, edge_exists): **passed**
- `mb-route-index-alias-to-index` (must_find, edge_exists): **passed**
- `mb-route-api-tokens-post-to-get-token` (must_find, edge_exists): **passed**
- `mb-route-api-tokens-delete-to-revoke-token` (must_find, edge_exists): **passed**
- `mb-route-api-users-list-to-get-users` (must_find, edge_exists): **passed**
- `mb-route-api-users-create-to-create-user` (must_find, edge_exists): **passed**
- `mb-model-user-detected` (must_find, node_exists): **passed**
- `mb-fk-post-to-user` (must_find, edge_exists): **passed**
- `mb-relationship-user-posts` (optional, edge_exists): **unsupported** — Not representable in the current graph model. ci_core.models.EdgeType has no association or relationship member, and FK_TO would be a different and incorrect claim because so.relationship(back_populates=...) is an ORM navigation property, not a database foreign key. Recorded as a source observation only; excluded from the required denominator.
- `mb-register-writes-user` (must_find, edge_exists): **passed**
- `mb-index-writes-post` (must_find, edge_exists): **passed**
- `mb-send-message-writes-message` (must_find, edge_exists): **passed**
- `mb-user-view-reads-user` (must_find, edge_exists): **passed**
- `mb-index-renders-template` (optional, edge_exists): **unsupported** — Not representable in the current graph. Jinja templates are not indexed and ci_core.models.NodeType has no Template member (RENDERS links components), so there is no target entity to locate for render_template('index.html'). Recorded as a source observation only; excluded from the required denominator.
- `mb-import-main-routes-to-models` (must_find, edge_exists): **passed**
- `mb-import-app-factory-to-auth-blueprint` (must_find, edge_exists): **passed**
- Performance: index 0.214s, nodes 228, edges 458, db 1.061 MB

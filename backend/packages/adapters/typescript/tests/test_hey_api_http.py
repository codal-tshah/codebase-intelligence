"""Regression: hey-api / openapi-ts client call shape ``(options?.client ?? client).get({ url })``."""

from __future__ import annotations

import textwrap
from pathlib import Path

from ci_adapters_typescript import ANALYZER
from ci_parsers import list_source_files


def test_hey_api_options_client_fallback_get_url(tmp_path: Path) -> None:
    rel = "sdk.gen.ts"
    body = textwrap.dedent(
        """
        const client = {
          get: <T>(_opts: { url: string }) => Promise.resolve({} as T),
        };

        export class ItemsService {
          public static readItems(): Promise<unknown> {
            return (options?.client ?? client).get<unknown>({
              url: "/api/v1/items/",
              responseType: "json",
            });
          }
        }

        declare const options: { client?: typeof client } | undefined;
        """
    )
    p = tmp_path / rel
    p.write_text(body, encoding="utf-8")
    files = list_source_files(tmp_path, ANALYZER.extensions)
    result = ANALYZER.analyze("hey-api", tmp_path, files)
    calls = {(c.method, c.url, c.source_path) for c in result.http_calls}
    assert ("GET", "/api/v1/items/", rel) in calls

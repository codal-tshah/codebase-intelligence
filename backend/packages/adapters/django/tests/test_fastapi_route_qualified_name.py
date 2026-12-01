"""FastAPI route qualified_name vs normalised ``name`` (trailing slash on collection routes)."""

from __future__ import annotations

import textwrap
from pathlib import Path

from ci_adapters_django import analyze_django_project
from ci_core.models import NodeType


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(body))
    return root


def test_fastapi_get_slash_qualified_name_has_trailing_slash(tmp_path: Path) -> None:
    root = _write(
        tmp_path,
        {
            "app/__init__.py": "",
            "app/main.py": """
                from fastapi import FastAPI
                from app.routes import items
                API_V1 = "/api/v1"
                app = FastAPI()
                app.include_router(items.router, prefix=API_V1)
            """,
            "app/routes/__init__.py": "",
            "app/routes/items.py": """
                from fastapi import APIRouter
                router = APIRouter(prefix="/items", tags=["items"])

                @router.get("/")
                def read_items():
                    return []
            """,
        },
    )
    result = analyze_django_project("t", root)
    eps = [
        n
        for n in result.nodes
        if n.node_type == NodeType.ENDPOINT and "read_items" in (n.properties.get("handler") or "")
    ]
    assert len(eps) == 1
    ep = eps[0]
    assert ep.name == "/api/v1/items"
    assert ep.qualified_name == "app.routes.items:GET /api/v1/items/"

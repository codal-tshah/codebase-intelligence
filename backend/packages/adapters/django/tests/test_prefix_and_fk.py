"""M5.1 regressions from external validation: non-literal mount prefixes and SQLAlchemy/SQLModel FK_TO.

Small inline projects mirror the shapes seen in full-stack-fastapi-template and Flask Microblog.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

from ci_adapters_django import analyze_django_project
from ci_core.models import EdgeType, NodeType


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(body))
    return root


def _routes(result) -> set[str]:
    return {n.name for n in result.nodes if n.node_type == NodeType.ENDPOINT}


def _fks(result) -> set[tuple[str, str]]:
    names = {n.id: n.name for n in result.nodes}
    return {(names[e.source_id], names[e.target_id]) for e in result.edges if e.edge_type == EdgeType.FK_TO}


# ------------------------------------------------------------------ mount prefixes

FASTAPI_APP = {
    "app/__init__.py": "",
    "app/core/__init__.py": "",
    "app/core/config.py": """
        from pydantic_settings import BaseSettings

        class Settings(BaseSettings):
            API_V1_STR: str = "/api/v1"

        settings = Settings()
    """,
    "app/api/__init__.py": "",
    "app/api/routes/__init__.py": "",
    "app/api/routes/items.py": """
        from fastapi import APIRouter

        router = APIRouter(prefix="/items", tags=["items"])

        @router.get("/")
        def read_items():
            return []
    """,
    "app/api/main.py": """
        from fastapi import APIRouter
        from app.api.routes import items

        api_router = APIRouter()
        api_router.include_router(items.router)
    """,
}


def test_settings_instance_prefix_is_applied_across_modules(tmp_path):
    files = dict(FASTAPI_APP)
    files["app/main.py"] = """
        from fastapi import FastAPI
        from app.api.main import api_router
        from app.core.config import settings

        app = FastAPI()
        app.include_router(api_router, prefix=settings.API_V1_STR)
    """
    result = analyze_django_project("p", _write(tmp_path, files))
    # Trailing slash follows the existing `_join_route` convention (stripped).
    assert "/api/v1/items" in _routes(result)
    assert "/items" not in _routes(result)


def test_module_constant_and_class_attribute_prefixes(tmp_path):
    files = dict(FASTAPI_APP)
    files["app/consts.py"] = 'API_PREFIX = "/api/v2"\n'
    files["app/main.py"] = """
        from fastapi import FastAPI
        from app.api.main import api_router
        from app.core.config import Settings
        from app import consts

        V3 = "/v3"
        app = FastAPI()
        app.include_router(api_router, prefix=consts.API_PREFIX)
        app.include_router(api_router, prefix=Settings.API_V1_STR)
        app.include_router(api_router, prefix=V3)
    """
    routes = _routes(analyze_django_project("p", _write(tmp_path, files)))
    assert {"/api/v2/items", "/api/v1/items", "/v3/items"} <= routes


def test_unresolvable_prefix_keeps_previous_behaviour(tmp_path):
    files = dict(FASTAPI_APP)
    files["app/main.py"] = """
        import os
        from fastapi import FastAPI
        from app.api.main import api_router

        app = FastAPI()
        app.include_router(api_router, prefix=os.environ["PREFIX"])
        app.include_router(api_router, prefix=get_prefix())
    """
    routes = _routes(analyze_django_project("p", _write(tmp_path, files)))
    assert "/items" in routes
    assert not any(r.startswith("/api") for r in routes)


# ------------------------------------------------------------------ foreign keys


def test_flask_sqlalchemy_class_attribute_foreign_key(tmp_path):
    files = {
        "app/__init__.py": "from flask_sqlalchemy import SQLAlchemy\ndb = SQLAlchemy()\n",
        "app/models.py": """
            import sqlalchemy as sa
            import sqlalchemy.orm as so
            from app import db

            class User(db.Model):
                id: so.Mapped[int] = so.mapped_column(primary_key=True)

            class Post(db.Model):
                id: so.Mapped[int] = so.mapped_column(primary_key=True)
                user_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey(User.id), index=True)

            class PostComment(db.Model):
                id: so.Mapped[int] = so.mapped_column(primary_key=True)
                post_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey("post.id"))
                author_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey("user.id"))

            class Reply(db.Model):
                id: so.Mapped[int] = so.mapped_column(primary_key=True)
                comment_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey("post_comment.id"))
        """,
    }
    fks = _fks(analyze_django_project("p", _write(tmp_path, files)))
    # class attribute (User.id) and implicit snake_case table names ("post", "user", "post_comment")
    assert {("Post", "User"), ("PostComment", "Post"), ("PostComment", "User"), ("Reply", "PostComment")} <= fks


def test_sqlmodel_field_foreign_key(tmp_path):
    files = {
        "app/__init__.py": "",
        "app/models.py": """
            import uuid
            from sqlmodel import Field, SQLModel

            class User(SQLModel, table=True):
                id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

            class Item(SQLModel, table=True):
                id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
                owner_id: uuid.UUID = Field(foreign_key="user.id", nullable=False, ondelete="CASCADE")
        """,
    }
    result = analyze_django_project("p", _write(tmp_path, files))
    assert ("Item", "User") in _fks(result)
    field = next(
        n for n in result.nodes if n.node_type == NodeType.FIELD and n.qualified_name.endswith("Item.owner_id")
    )
    assert field.properties["relation_to"] == "User"
    assert field.properties["foreign_key"] == "user.id"


def test_ambiguous_or_unknown_fk_targets_emit_no_edge(tmp_path):
    files = {
        "app/__init__.py": "from flask_sqlalchemy import SQLAlchemy\ndb = SQLAlchemy()\n",
        "app/a.py": """
            from app import db

            class Account(db.Model):
                __tablename__ = "account"
        """,
        "app/b.py": """
            from app import db

            class LegacyAccount(db.Model):
                __tablename__ = "account"
        """,
        "app/models.py": """
            import sqlalchemy as sa
            from app import db

            class Invoice(db.Model):
                account_id = sa.Column(sa.ForeignKey("account.id"))
                missing_id = sa.Column(sa.ForeignKey("nowhere.id"))
                dynamic_id = sa.Column(sa.ForeignKey(get_table() + ".id"))
        """,
    }
    fks = _fks(analyze_django_project("p", _write(tmp_path, files)))
    assert not any(src == "Invoice" for src, _ in fks)


def test_django_models_do_not_get_implicit_flask_table_names(tmp_path):
    files = {
        "shop/__init__.py": "",
        "shop/models.py": """
            import sqlalchemy as sa
            from django.db import models

            class Order(models.Model):
                pass

            class Base:
                pass

            class Line(Base):
                __tablename__ = "line"
                order_id = sa.Column(sa.ForeignKey("order.id"))
        """,
    }
    fks = _fks(analyze_django_project("p", _write(tmp_path, files)))
    assert ("Line", "Order") not in fks

"""M5 regressions: cross-module FastAPI ``Annotated`` dependency aliases and session writes.

Inline projects mirror full-stack-fastapi-template (``api/deps.py`` aliases used in ``api/routes``).
"""

from __future__ import annotations

import textwrap
from pathlib import Path

from ci_adapters_django import analyze_django_project
from ci_core.models import EdgeType


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(body))
    return root


def _edges(result, edge_type) -> set[tuple[str, str]]:
    names = {n.id: n.name for n in result.nodes}
    return {(names[e.source_id], names[e.target_id]) for e in result.edges if e.edge_type == edge_type}


BASE = {
    "app/__init__.py": "",
    "app/core/__init__.py": "",
    "app/core/db.py": """
        def get_db():
            yield None

        def get_token():
            return ""
    """,
    "app/api/__init__.py": "",
    "app/api/deps.py": """
        from typing import Annotated
        from fastapi import Depends
        from sqlmodel import Session
        from app.core.db import get_db, get_token

        SessionDep = Annotated[Session, Depends(get_db)]
        TokenDep = Annotated[str, Depends(get_token)]
        PlainAlias = Annotated[str, "metadata only"]

        def get_current_user(session: SessionDep, token: TokenDep):
            return None

        CurrentUser = Annotated[object, Depends(get_current_user)]
    """,
    "app/api/routes/__init__.py": "",
}


def test_imported_annotated_aliases_inject_across_modules(tmp_path):
    files = dict(BASE)
    files["app/api/routes/items.py"] = """
        from fastapi import APIRouter
        from app.api.deps import CurrentUser, SessionDep
        from app.api import deps
        from app.api.deps import TokenDep as Tok

        router = APIRouter(prefix="/items")

        @router.get("/")
        def read_items(session: SessionDep, current_user: CurrentUser):
            return []

        @router.get("/token")
        def read_token(token: Tok, other: deps.SessionDep):
            return []
    """
    inj = _edges(analyze_django_project("p", _write(tmp_path, files)), EdgeType.INJECTS)
    assert {
        ("read_items", "get_db"),
        ("read_items", "get_current_user"),
        ("read_token", "get_token"),
        ("read_token", "get_db"),
        ("get_current_user", "get_db"),  # same-module alias still works
    } <= inj


def test_alias_reexported_through_package_init(tmp_path):
    files = dict(BASE)
    files["app/api/__init__.py"] = "from app.api.deps import SessionDep\n"
    files["app/api/routes/users.py"] = """
        from app.api import SessionDep

        def list_users(session: SessionDep):
            return []
    """
    inj = _edges(analyze_django_project("p", _write(tmp_path, files)), EdgeType.INJECTS)
    assert ("list_users", "get_db") in inj


def test_plain_annotated_and_unknown_aliases_do_not_inject(tmp_path):
    files = dict(BASE)
    files["app/api/routes/misc.py"] = """
        from app.api.deps import PlainAlias
        from somewhere_external import ExternalDep

        def handler(a: PlainAlias, b: ExternalDep):
            return []
    """
    inj = _edges(analyze_django_project("p", _write(tmp_path, files)), EdgeType.INJECTS)
    assert not any(src == "handler" for src, _ in inj)


MODELS = {
    "app/models.py": """
        import uuid
        from sqlmodel import Field, SQLModel

        class User(SQLModel, table=True):
            id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

        class Item(SQLModel, table=True):
            id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    """,
}


def test_session_add_and_delete_of_local_model_instances(tmp_path):
    files = {**BASE, **MODELS}
    files["app/api/routes/items.py"] = """
        from app.api.deps import SessionDep
        from app.models import Item, User

        def create_item(session: SessionDep, item_in):
            item = Item.model_validate(item_in)
            session.add(item)
            session.commit()
            return item

        def delete_item(session: SessionDep, id):
            item = session.get(Item, id)
            session.delete(item)
            session.commit()

        def register(db, form):
            user = User(name=form)
            db.session.add(user)

        def annotated(session: SessionDep, user: User):
            session.merge(user)
    """
    writes = _edges(analyze_django_project("p", _write(tmp_path, files)), EdgeType.WRITES_MODEL)
    assert {("create_item", "Item"), ("delete_item", "Item"), ("register", "User"), ("annotated", "User")} <= writes


def test_non_session_add_and_commit_alone_do_not_write(tmp_path):
    files = {**BASE, **MODELS}
    files["app/api/routes/items.py"] = """
        from app.models import Item

        def collect(session, ids):
            seen = set()
            item = Item.model_validate({})
            seen.add(item)
            session.commit()

        def unknown(session, payload):
            thing = build(payload)
            session.add(thing)

        def ambiguous(session, flag):
            obj = Item.model_validate({})
            if flag:
                from app.models import User
                obj = User.model_validate({})
            session.add(obj)
    """
    writes = _edges(analyze_django_project("p", _write(tmp_path, files)), EdgeType.WRITES_MODEL)
    assert not any(src in ("collect", "unknown", "ambiguous") for src, _ in writes)

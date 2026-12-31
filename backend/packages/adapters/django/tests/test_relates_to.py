"""ORM navigation edges: SQLAlchemy ``relationship`` / SQLModel ``Relationship`` → ``RELATES_TO`` (not ``FK_TO``)."""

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


def test_sqlalchemy_relationship_emits_relates_to_not_fk(tmp_path: Path) -> None:
    root = _write(
        tmp_path,
        {
            "app/__init__.py": "",
            "app/models.py": """
                from sqlalchemy.orm import DeclarativeBase, relationship, Mapped, mapped_column
                class Base(DeclarativeBase):
                    pass
                class User(Base):
                    __tablename__ = "user"
                    id: Mapped[int] = mapped_column(primary_key=True)
                    items: Mapped[list["Item"]] = relationship("Item", back_populates="owner")
                class Item(Base):
                    __tablename__ = "item"
                    id: Mapped[int] = mapped_column(primary_key=True)
                    owner = relationship("User", back_populates="items")
            """,
        },
    )
    result = analyze_django_project("t", root)
    models = {n.name: n.id for n in result.nodes if n.node_type == NodeType.MODEL}
    relates = [
        e
        for e in result.edges
        if e.edge_type == EdgeType.RELATES_TO and e.source_id == models["User"] and e.target_id == models["Item"]
    ]
    fk_user_item = [
        e
        for e in result.edges
        if e.edge_type == EdgeType.FK_TO and e.source_id == models["User"] and e.target_id == models["Item"]
    ]
    assert len(relates) == 1
    assert not fk_user_item

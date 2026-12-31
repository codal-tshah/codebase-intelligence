from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SHA_RE = re.compile(r"^[0-9a-f]{40}$")


@dataclass
class RepoEntry:
    slug: str
    kind: str  # fixture | external | smoke_baseline
    enabled: bool
    tier: str
    assertions: str
    path: str | None = None
    url: str | None = None
    commit: str | None = None
    license: str | None = None
    size_class: str | None = None
    frameworks: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    notes: str | None = None


def _bench_root() -> Path:
    return Path(__file__).resolve().parent.parent


def load_manifest(path: Path | None = None) -> tuple[int, list[RepoEntry], list[str]]:
    """Load matrix.yaml. Returns (version, repos, validation_errors)."""
    path = path or (_bench_root() / "repos" / "matrix.yaml")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    errors: list[str] = []
    version = int(raw.get("version", 0))
    repos: list[RepoEntry] = []
    for item in raw.get("repos") or []:
        slug = str(item.get("slug") or "").strip()
        if not slug:
            errors.append("repo missing slug")
            continue
        kind = str(item.get("kind") or "external")
        commit = item.get("commit")
        if commit is not None:
            commit = str(commit).strip()
        if kind != "fixture" and item.get("enabled") and commit and not SHA_RE.match(commit):
            errors.append(f"{slug}: commit must be 40-char hex when enabled external")
        if kind == "fixture":
            if not item.get("path"):
                errors.append(f"{slug}: fixture requires path")
        elif not item.get("url"):
            errors.append(f"{slug}: external requires url")
        repos.append(
            RepoEntry(
                slug=slug,
                kind=kind,
                enabled=bool(item.get("enabled")),
                tier=str(item.get("tier") or "deferred"),
                assertions=str(item.get("assertions") or f"repos/{slug}/assertions.yaml"),
                path=item.get("path"),
                url=item.get("url"),
                commit=commit,
                license=item.get("license"),
                size_class=item.get("size_class"),
                frameworks=list(item.get("frameworks") or []),
                languages=list(item.get("languages") or []),
                categories=list(item.get("categories") or []),
                notes=item.get("notes"),
            )
        )
    return version, repos, errors


def load_assertions(slug: str, path: Path | None = None, *, validate: bool = True) -> dict[str, Any]:
    path = path or (_bench_root() / "repos" / slug / "assertions.yaml")
    if not path.is_file():
        raise FileNotFoundError(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"assertions file must be a mapping: {path}")
    if validate:
        from harness.assertion_schema import validate_assertions_document

        errs = validate_assertions_document(data, slug=slug)
        if errs:
            raise ValueError(f"assertions schema: {path}: " + "; ".join(errs))
    return data


def resolve_repo_root(entry: RepoEntry) -> Path:
    root = _bench_root()
    if entry.kind == "fixture":
        rel = entry.path or f"fixtures/{entry.slug}"
        return (root / rel).resolve()
    from ci_core.config import get_data_dir

    cloned = (get_data_dir() / "sources" / "benchmarks" / entry.slug).resolve()
    if cloned.is_dir():
        return cloned
    if entry.path:
        return Path(entry.path).expanduser().resolve()
    raise ValueError(f"{entry.slug}: external repo path not set; clone before running")

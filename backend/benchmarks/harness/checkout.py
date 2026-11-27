from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from ci_core.config import get_data_dir
from harness.manifest import RepoEntry

_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")

GitRunner = Callable[[list[str], Path | None], str]


class CheckoutError(RuntimeError):
    def __init__(self, message: str, *, stage: str = "checkout") -> None:
        super().__init__(message)
        self.stage = stage


def validate_slug(slug: str) -> None:
    if not slug or not _SLUG_RE.fullmatch(slug):
        raise CheckoutError(f"unsafe repository slug {slug!r}", stage="slug")
    if ".." in slug or "/" in slug or "\\" in slug:
        raise CheckoutError(f"unsafe repository slug {slug!r}", stage="slug")


def benchmarks_sources_root() -> Path:
    return (get_data_dir() / "sources" / "benchmarks").resolve()


def clone_dest(slug: str) -> Path:
    validate_slug(slug)
    root = benchmarks_sources_root()
    dest = (root / slug).resolve()
    if not str(dest).startswith(str(root) + "/") and dest != root:
        raise CheckoutError(f"clone path escapes benchmarks root: {dest}", stage="slug")
    return dest


def _default_git_run(args: list[str], cwd: Path | None) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise CheckoutError(
            proc.stderr.strip() or proc.stdout.strip() or f"git failed: {args}",
            stage="git",
        )
    return (proc.stdout or "").strip()


def git_head(path: Path, *, git: GitRunner | None = None) -> str:
    runner = git or _default_git_run
    return runner(["rev-parse", "HEAD"], path)


def git_dirty(path: Path, *, git: GitRunner | None = None) -> bool:
    runner = git or _default_git_run
    out = runner(["status", "--porcelain"], path)
    return bool(out.strip())


def verify_checkout(
    path: Path,
    expected_sha: str,
    *,
    reject_dirty: bool = True,
    git: GitRunner | None = None,
) -> str:
    """Return actual HEAD SHA or raise CheckoutError."""
    if not expected_sha or not _SHA_RE.match(expected_sha):
        raise CheckoutError(f"expected 40-char commit SHA, got {expected_sha!r}", stage="verify")
    if not path.is_dir():
        raise CheckoutError(f"checkout path missing: {path}", stage="verify")
    if reject_dirty and git_dirty(path, git=git):
        raise CheckoutError("working tree has uncommitted changes", stage="dirty")
    head = git_head(path, git=git)
    if head != expected_sha:
        raise CheckoutError(f"HEAD {head} != expected {expected_sha}", stage="verify")
    return head


def _fresh_clone_at_pin(
    entry: RepoEntry,
    dest: Path,
    *,
    git: GitRunner | None = None,
) -> str:
    if not entry.url or not entry.commit:
        raise CheckoutError(f"{entry.slug}: url and commit required", stage="clone")
    runner = git or _default_git_run
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    runner(["clone", "--depth", "1", entry.url, str(dest)], None)
    runner(["fetch", "origin", entry.commit, "--depth", "1"], dest)
    runner(["checkout", "FETCH_HEAD"], dest)
    head = git_head(dest, git=git)
    if head != entry.commit:
        runner(["fetch", "origin", entry.commit], dest)
        runner(["checkout", entry.commit], dest)
        head = git_head(dest, git=git)
    if head != entry.commit:
        raise CheckoutError(f"HEAD {head} != matrix commit {entry.commit}", stage="clone")
    return head


def ensure_pinned_checkout(
    entry: RepoEntry,
    *,
    force: bool = False,
    clone_if_missing: bool = False,
    reject_dirty: bool = True,
    git: GitRunner | None = None,
) -> tuple[Path, str]:
    """Verify or create a pinned checkout. Returns (path, actual_head_sha)."""
    validate_slug(entry.slug)
    if not entry.commit:
        raise CheckoutError(f"{entry.slug}: missing commit pin", stage="manifest")
    dest = clone_dest(entry.slug)
    if force or (not dest.is_dir()):
        if not clone_if_missing and not force and not dest.is_dir():
            raise CheckoutError(f"clone missing at {dest}; pass --clone or run benchmark_clone", stage="clone")
        if clone_if_missing or force or not dest.is_dir():
            head = _fresh_clone_at_pin(entry, dest, git=git)
            return dest, head
    head = verify_checkout(dest, entry.commit, reject_dirty=reject_dirty, git=git)
    return dest, head

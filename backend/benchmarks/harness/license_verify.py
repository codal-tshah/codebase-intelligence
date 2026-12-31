from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from harness.manifest import SHA_RE, RepoEntry

LicenseStatus = Literal["VERIFIED", "MISMATCH", "MISSING", "UNKNOWN"]

LICENSE_FILENAMES: tuple[str, ...] = ("LICENSE", "LICENSE.md", "license.md")

_GITHUB_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)

FetchFn = Callable[[str], tuple[int, bytes]]


@dataclass(frozen=True)
class LicenseVerifyResult:
    slug: str
    status: LicenseStatus
    declared_spdx: str | None
    inferred_spdx: str | None
    commit: str | None
    license_file: str | None
    detail: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def github_owner_repo(url: str | None) -> tuple[str, str] | None:
    if not url:
        return None
    m = _GITHUB_RE.match(url.strip())
    if not m:
        return None
    return m.group("owner"), m.group("repo")


def raw_license_url(owner: str, repo: str, commit: str, filename: str) -> str:
    return f"https://raw.githubusercontent.com/{owner}/{repo}/{commit}/{filename}"


def _default_fetch(url: str) -> tuple[int, bytes]:
    req = Request(url, headers={"User-Agent": "codebase-intelligence-benchmark/1.0"})
    try:
        with urlopen(req, timeout=30) as resp:
            return int(resp.status), resp.read()
    except HTTPError as exc:
        return int(exc.code), exc.read() if exc.fp else b""
    except URLError as exc:
        raise RuntimeError(str(exc.reason)) from exc


def infer_spdx_from_license_text(text: str) -> str | None:
    """Best-effort SPDX id from license file body (not legal advice)."""
    if not text or not text.strip():
        return None
    lower = text.lower()
    if "mit license" in lower or (
        "permission is hereby granted" in lower and "without warranty" in lower and "mit" in lower
    ):
        return "MIT"
    if "apache license" in lower and "version 2.0" in lower:
        return "Apache-2.0"
    if "bsd 3-clause" in lower or "bsd-3-clause" in lower:
        return "BSD-3-Clause"
    if "redistribution and use" in lower and "endorse" in lower:
        return "BSD-3-Clause"
    if "redistribution and use" in lower and "binary form" in lower and "disclaimer" in lower:
        if "neither the name" in lower or "endorse" in lower:
            return "BSD-3-Clause"
        return "BSD-2-Clause"
    return None


def verify_entry_license(
    entry: RepoEntry,
    *,
    fetch: FetchFn | None = None,
) -> LicenseVerifyResult:
    """Verify declared SPDX against license text at the matrix-pinned commit."""
    declared = entry.license
    commit = entry.commit

    def result(
        status: LicenseStatus,
        *,
        license_file: str | None = None,
        inferred: str | None = None,
        detail: str | None = None,
    ) -> LicenseVerifyResult:
        return LicenseVerifyResult(
            slug=entry.slug,
            status=status,
            declared_spdx=declared,
            inferred_spdx=inferred,
            commit=commit,
            license_file=license_file,
            detail=detail,
        )

    if declared in (None, "", "N/A"):
        return result("UNKNOWN", detail="no declared license (fixture or skipped)")

    if not commit or not SHA_RE.match(commit):
        return result("UNKNOWN", detail="missing or invalid 40-char commit pin")

    pair = github_owner_repo(entry.url)
    if not pair:
        return result("UNKNOWN", detail="url is not a github.com repository")
    owner, repo = pair

    getter = fetch or _default_fetch
    found_file: str | None = None
    found_body: bytes | None = None
    saw_any_404 = False

    for filename in LICENSE_FILENAMES:
        url = raw_license_url(owner, repo, commit, filename)
        try:
            status, body = getter(url)
        except RuntimeError as exc:
            return result("UNKNOWN", detail=str(exc))

        if status == 404:
            saw_any_404 = True
            continue
        if status == 200 and body:
            found_file, found_body = filename, body
            break
        if status == 200 and not body:
            return result("UNKNOWN", detail=f"empty response for {filename}")
        return result("UNKNOWN", detail=f"unexpected HTTP {status} for {filename}")

    if found_file is None or found_body is None:
        return result(
            "MISSING",
            detail=("none of LICENSE, LICENSE.md, license.md at pin" if saw_any_404 else "license files not retrieved"),
        )

    try:
        text = found_body.decode("utf-8")
    except UnicodeDecodeError:
        text = found_body.decode("utf-8", errors="replace")

    inferred = infer_spdx_from_license_text(text)
    if inferred is None:
        return result("UNKNOWN", license_file=found_file, detail="license text could not be mapped to SPDX")

    if inferred != declared:
        return result(
            "MISMATCH",
            license_file=found_file,
            inferred=inferred,
            detail=f"declared {declared}, file suggests {inferred}",
        )

    return result("VERIFIED", license_file=found_file, inferred=inferred)


def verify_manifest_licenses(
    entries: list[RepoEntry],
    *,
    fetch: FetchFn | None = None,
    include_fixtures: bool = False,
) -> list[LicenseVerifyResult]:
    results: list[LicenseVerifyResult] = []
    for entry in entries:
        if entry.kind == "fixture" and not include_fixtures:
            continue
        if not entry.url or not entry.commit:
            continue
        results.append(verify_entry_license(entry, fetch=fetch))
    return results

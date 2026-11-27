from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[3] / "benchmarks"
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness.license_verify import (
    LICENSE_FILENAMES,
    infer_spdx_from_license_text,
    raw_license_url,
    verify_entry_license,
)
from harness.manifest import RepoEntry


def _entry(**overrides) -> RepoEntry:
    base = dict(
        slug="example",
        kind="external",
        enabled=False,
        tier="initial",
        assertions="repos/example/assertions.yaml",
        url="https://github.com/org/example",
        commit="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        license="MIT",
    )
    base.update(overrides)
    return RepoEntry(**base)


MIT_BODY = b"""MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
"""

BSD3_BODY = b"""Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice.
* Redistributions in binary form must reproduce the above copyright notice.
* Neither the name of the copyright holder nor the names of its
  contributors may be used to endorse or promote products derived from
  this software without specific prior written permission.
"""


def test_raw_url_uses_pin_not_head():
    url = raw_license_url("vercel", "commerce", "f" * 40, "license.md")
    assert "HEAD" not in url
    assert url.endswith("/" + "f" * 40 + "/license.md")


@pytest.mark.parametrize(
    "filename, body",
    [
        ("LICENSE", MIT_BODY),
        ("LICENSE.md", MIT_BODY),
        ("license.md", MIT_BODY),
    ],
)
def test_verified_for_each_license_filename(filename, body):
    entry = _entry()

    def fetch(url: str) -> tuple[int, bytes]:
        assert entry.commit in url
        for name in LICENSE_FILENAMES:
            if url.endswith(f"/{name}"):
                if name == filename:
                    return 200, body
                return 404, b""
        raise AssertionError(url)

    result = verify_entry_license(entry, fetch=fetch)
    assert result.status == "VERIFIED"
    assert result.license_file == filename
    assert result.inferred_spdx == "MIT"
    assert result.commit == entry.commit


def test_empty_response_is_unknown_not_verified():
    entry = _entry()

    def fetch(url: str) -> tuple[int, bytes]:
        return 200, b""

    result = verify_entry_license(entry, fetch=fetch)
    assert result.status == "UNKNOWN"
    assert result.license_file is None
    assert result.inferred_spdx is None


def test_missing_files_at_pin():
    entry = _entry()

    def fetch(url: str) -> tuple[int, bytes]:
        return 404, b"Not Found"

    result = verify_entry_license(entry, fetch=fetch)
    assert result.status == "MISSING"
    assert result.license_file is None


def test_incorrect_sha_all_not_found():
    entry = _entry(commit="0000000000000000000000000000000000000000")

    def fetch(url: str) -> tuple[int, bytes]:
        assert "0000000000000000000000000000000000000000" in url
        return 404, b""

    result = verify_entry_license(entry, fetch=fetch)
    assert result.status == "MISSING"
    assert result.status != "VERIFIED"


def test_license_mismatch():
    entry = _entry(license="BSD-3-Clause")

    def fetch(url: str) -> tuple[int, bytes]:
        if url.endswith("/LICENSE"):
            return 200, MIT_BODY
        return 404, b""

    result = verify_entry_license(entry, fetch=fetch)
    assert result.status == "MISMATCH"
    assert result.inferred_spdx == "MIT"
    assert result.declared_spdx == "BSD-3-Clause"
    assert result.license_file == "LICENSE"


def test_transport_failure_unknown():
    entry = _entry()

    def fetch(url: str) -> tuple[int, bytes]:
        raise RuntimeError("network down")

    result = verify_entry_license(entry, fetch=fetch)
    assert result.status == "UNKNOWN"
    assert result.license_file is None


def test_infer_spdx_mit_and_bsd3():
    assert infer_spdx_from_license_text(MIT_BODY.decode()) == "MIT"
    assert infer_spdx_from_license_text(BSD3_BODY.decode()) == "BSD-3-Clause"
    assert infer_spdx_from_license_text("") is None
    assert infer_spdx_from_license_text("Copyright only") is None


def test_invalid_commit_pin_unknown():
    entry = _entry(commit="deadbeef")
    result = verify_entry_license(entry, fetch=lambda u: (404, b""))
    assert result.status == "UNKNOWN"
    assert "invalid" in (result.detail or "").lower()


EXTERNAL_SLUGS = (
    "healthchecks",
    "full-stack-fastapi-template",
    "microblog",
    "vercel-commerce",
    "create-t3-turbo",
    "django-rest-framework",
)


@pytest.mark.network
@pytest.mark.parametrize("slug", EXTERNAL_SLUGS)
def test_matrix_external_licenses_verified_live(slug):
    from harness.manifest import load_manifest

    _version, repos, errors = load_manifest(BENCH / "repos" / "matrix.yaml")
    assert not errors
    entry = next(r for r in repos if r.slug == slug)
    result = verify_entry_license(entry)
    assert result.status == "VERIFIED", result
    assert result.license_file in LICENSE_FILENAMES
    assert len(result.commit or "") == 40

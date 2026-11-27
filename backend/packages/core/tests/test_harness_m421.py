from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BENCH = Path(__file__).resolve().parents[3] / "benchmarks"
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

import benchmark_run
from harness.assertion_policy import assertion_execution_policy
from harness.checkout import (
    CheckoutError,
    clone_dest,
    ensure_pinned_checkout,
    validate_slug,
    verify_checkout,
)
from harness.manifest import RepoEntry

PIN = "a" * 40
PIN2 = "b" * 40


def _repo(slug: str = "ext_test", *, enabled: bool = True, commit: str = PIN) -> RepoEntry:
    return RepoEntry(
        slug=slug,
        kind="external",
        enabled=enabled,
        tier="deferred",
        assertions="repos/ext_test/assertions.yaml",
        url="https://example.com/r.git",
        commit=commit,
    )


def _git_mock(heads: dict[str, str], dirty_paths: set[str] | None = None):
    dirty_paths = dirty_paths or set()

    def runner(args: list[str], cwd: Path | None) -> str:
        key = str(cwd)
        if args[:2] == ["rev-parse", "HEAD"]:
            if key not in heads:
                raise CheckoutError("no head", stage="git")
            return heads[key]
        if args[:2] == ["status", "--porcelain"]:
            return " M file\n" if key in dirty_paths else ""
        if args[0] == "clone":
            dest = Path(args[-1])
            dest.mkdir(parents=True)
            heads[str(dest)] = PIN
            return ""
        if args[:3] == ["fetch", "origin", PIN]:
            return ""
        if args[:2] == ["checkout", "FETCH_HEAD"] or args[:2] == ["checkout", PIN]:
            return ""
        return ""

    return runner


class TestCheckoutSlugSafety:
    def test_unsafe_slug_rejected(self):
        with pytest.raises(CheckoutError):
            validate_slug("../evil")
        with pytest.raises(CheckoutError):
            validate_slug("a/b")

    def test_dest_under_data_dir(self, data_dir, monkeypatch):
        import ci_core.config

        monkeypatch.setattr(ci_core.config, "get_data_dir", lambda: data_dir)
        dest = clone_dest("safe_slug")
        root = (data_dir / "sources" / "benchmarks").resolve()
        assert str(dest).startswith(str(root))


class TestVerifyCheckout:
    def test_correct_sha_on_reuse(self, tmp_path):
        git = _git_mock({str(tmp_path): PIN})
        assert verify_checkout(tmp_path, PIN, git=git) == PIN

    def test_wrong_sha_raises(self, tmp_path):
        git = _git_mock({str(tmp_path): PIN2})
        with pytest.raises(CheckoutError, match="HEAD"):
            verify_checkout(tmp_path, PIN, git=git)

    def test_dirty_rejected(self, tmp_path):
        git = _git_mock({str(tmp_path): PIN}, dirty_paths={str(tmp_path)})
        with pytest.raises(CheckoutError, match="uncommitted"):
            verify_checkout(tmp_path, PIN, git=git)


class TestEnsurePinnedCheckout:
    def test_fresh_clone_at_pin(self, data_dir, monkeypatch, tmp_path):
        import ci_core.config

        monkeypatch.setattr(ci_core.config, "get_data_dir", lambda: data_dir)
        entry = _repo()
        git = _git_mock({})
        path, head = ensure_pinned_checkout(entry, clone_if_missing=True, git=git)
        assert head == PIN
        assert path.parent == (data_dir / "sources" / "benchmarks").resolve()

    def test_missing_without_clone_raises(self, data_dir, monkeypatch):
        import ci_core.config

        monkeypatch.setattr(ci_core.config, "get_data_dir", lambda: data_dir)
        entry = _repo()
        with pytest.raises(CheckoutError, match="clone missing"):
            ensure_pinned_checkout(entry, clone_if_missing=False)

    def test_reuse_verifies_sha(self, data_dir, monkeypatch):
        import ci_core.config

        monkeypatch.setattr(ci_core.config, "get_data_dir", lambda: data_dir)
        entry = _repo()
        dest = clone_dest(entry.slug)
        dest.mkdir(parents=True)
        git = _git_mock({str(dest): PIN})
        path, head = ensure_pinned_checkout(entry, clone_if_missing=False, git=git)
        assert path == dest
        assert head == PIN

    def test_force_refresh(self, data_dir, monkeypatch):
        import ci_core.config

        monkeypatch.setattr(ci_core.config, "get_data_dir", lambda: data_dir)
        entry = _repo()
        dest = clone_dest(entry.slug)
        dest.mkdir(parents=True)
        (dest / "old").write_text("x")
        git = _git_mock({})
        path, head = ensure_pinned_checkout(entry, force=True, clone_if_missing=True, git=git)
        assert head == PIN
        assert not (path / "old").exists()


class TestAssertionPolicy:
    def test_missing_document(self):
        p = assertion_execution_policy(None)
        assert p.mode == "not_run"

    def test_empty_assertions(self):
        p = assertion_execution_policy({"reviewer_status": "human_reviewed", "assertions": []})
        assert p.mode == "not_run"

    def test_not_reviewed_document(self):
        p = assertion_execution_policy(
            {
                "reviewer_status": "not_reviewed",
                "assertions": [{"id": "x", "classification": "must_find"}],
            }
        )
        assert p.mode == "not_run"

    def test_proposed_reviewer(self):
        p = assertion_execution_policy(
            {"reviewer": "proposed", "assertions": [{"id": "a", "classification": "must_find"}]}
        )
        assert p.mode == "not_run"

    def test_human_reviewed_with_required(self):
        doc = {
            "reviewer_status": "human_reviewed",
            "assertions": [
                {"id": "a", "classification": "must_find", "reviewer_status": "human_reviewed"},
            ],
        }
        p = assertion_execution_policy(doc)
        assert p.mode == "evaluate"

    def test_inconsistent_assertion_review(self):
        doc = {
            "reviewer_status": "human_reviewed",
            "assertions": [
                {"id": "a", "classification": "must_find", "reviewer_status": "proposed"},
            ],
        }
        p = assertion_execution_policy(doc)
        assert p.mode == "not_run"
        assert "proposed" in p.reason

    def test_required_missing_reviewer_status(self):
        doc = {
            "reviewer_status": "human_reviewed",
            "assertions": [{"id": "a", "classification": "must_not_find"}],
        }
        p = assertion_execution_policy(doc)
        assert p.mode == "not_run"


class TestExternalRunner:
    def test_external_targets_only_enabled(self):
        repos = [
            _repo("on", enabled=True),
            _repo("off", enabled=False),
            RepoEntry("fx", "fixture", True, "calibration", "repos/x/assertions.yaml", path="fixtures/x"),
        ]
        targets = benchmark_run._external_targets(repos)
        assert [t.slug for t in targets] == ["on"]

    def test_overall_status_table(self):
        assert benchmark_run._overall_status(index_status="passed", assertions_status="not_run") == "smoke_only"
        assert benchmark_run._overall_status(index_status="error", assertions_status="not_run") == "error"
        assert benchmark_run._overall_status(index_status="passed", assertions_status="failed") == "failed"

    def test_run_external_smoke_only(self, tmp_path):
        entry = _repo()
        with (
            patch("benchmark_run.ensure_pinned_checkout", return_value=(tmp_path, PIN)),
            patch(
                "benchmark_run.index_repo_once",
                return_value=(
                    "pid",
                    MagicMock(),
                    {"index_wall_seconds": 1.0, "nodes": 1, "edges": 0, "sqlite_db_mb": 0.1},
                ),
            ),
            patch(
                "benchmark_run.load_assertions",
                return_value={"reviewer_status": "not_reviewed", "assertions": []},
            ),
        ):
            r = benchmark_run._run_external(entry, clone=False, force=False, license_by_slug=None)
        assert r["index_status"] == "passed"
        assert r["assertions_status"] == "not_run"
        assert r["overall_status"] == "smoke_only"

    def test_run_external_evaluates_reviewed(self, tmp_path):
        entry = _repo()
        doc = {
            "reviewer_status": "human_reviewed",
            "assertions": [{"id": "a", "classification": "must_find", "reviewer_status": "human_reviewed"}],
        }
        with (
            patch("benchmark_run.ensure_pinned_checkout", return_value=(tmp_path, PIN)),
            patch(
                "benchmark_run.index_repo_once",
                return_value=(
                    "pid",
                    MagicMock(),
                    {"index_wall_seconds": 1.0, "nodes": 1, "edges": 0, "sqlite_db_mb": 0.1},
                ),
            ),
            patch("benchmark_run.load_assertions", return_value=doc),
            patch("benchmark_run.evaluate_assertions", return_value=[]),
            patch("benchmark_run.summarize", return_value={"required_total": 1, "required_passed": 1}),
            patch("benchmark_run.calibration_failed", return_value=False),
        ):
            r = benchmark_run._run_external(entry, clone=False, force=False, license_by_slug=None)
        assert r["assertions_status"] == "passed"
        assert r["overall_status"] == "passed"

    def test_clone_failure_isolated(self):
        entry = _repo()
        with patch(
            "benchmark_run.ensure_pinned_checkout",
            side_effect=CheckoutError("bad", stage="verify"),
        ):
            r = benchmark_run._run_external(entry, clone=False, force=False, license_by_slug=None)
        assert r["overall_status"] == "error"
        assert r["error_stage"] == "verify"

    def test_index_failure_isolated(self, tmp_path):
        entry = _repo()
        with (
            patch("benchmark_run.ensure_pinned_checkout", return_value=(tmp_path, PIN)),
            patch("benchmark_run.index_repo_once", side_effect=RuntimeError("index boom")),
        ):
            r = benchmark_run._run_external(entry, clone=False, force=False, license_by_slug=None)
        assert r["index_status"] == "error"
        assert r["error_stage"] == "index"

    def test_exit_mixed_batch(self):
        batch = [
            {"overall_status": "smoke_only"},
            {"overall_status": "error"},
        ]
        assert benchmark_run._compute_exit(fixture_failures=0, external_results=batch) == 1

    def test_zero_external_honest_summary(self):
        s = benchmark_run._external_smoke_summary([], [])
        assert s["selected"] == 0
        assert "Zero enabled" in s["note"]

    def test_fixture_only_no_checkout(self, data_dir):
        calls: list[str] = []

        def boom(*_a, **_k):
            calls.append("checkout")
            raise AssertionError("git should not run")

        with (
            patch.object(sys, "argv", ["benchmark_run.py"]),
            patch("benchmark_run.ensure_pinned_checkout", side_effect=boom),
            patch.object(
                benchmark_run,
                "_run_fixture",
                return_value={"assertions": {"required_total": 0}, "status": "pass"},
            ),
            patch("benchmark_run.calibration_failed", return_value=False),
            patch("benchmark_run.write_run_reports", return_value=(Path("a"), Path("b"))),
        ):
            rc = benchmark_run.main()
        assert not calls
        assert rc == 0


def test_healthchecks_reviewed_yaml_evaluates():
    from harness.assertion_policy import assertion_execution_policy_from_path
    from harness.assertion_schema import validate_assertions_document
    from harness.manifest import load_assertions

    path = BENCH / "repos" / "healthchecks" / "assertions.yaml"
    doc = load_assertions("healthchecks", path, validate=True)
    assert not validate_assertions_document(doc, slug="healthchecks")
    policy = assertion_execution_policy_from_path(path)
    assert policy.mode == "evaluate"
    assert doc.get("reviewer_status") == "human_reviewed"
    assert doc.get("reviewer") == "codal-tshah"
    required = [a for a in doc["assertions"] if a["classification"] in ("must_find", "must_not_find")]
    assert len(required) == 11
    assert all(a["reviewer_status"] == "human_reviewed" for a in required)
    user_fk = next(a for a in doc["assertions"] if a["id"] == "hc-check-no-direct-fk-user")
    assert user_fk.get("unsupported")
    assert user_fk["classification"] == "optional"
    assert user_fk["reviewer_status"] == "proposed"
    caveat = next(a for a in doc["assertions"] if a["id"] == "hc-ping-route-not-single-handler")
    assert "not evidence of complete nested-include" in " ".join(caveat["review_caveat"].split())


def test_negative_edge_passes_when_target_unresolved(data_dir):
    """Document harness semantics: inner edge_exists failure => negative pass (not true absence)."""
    from harness.evaluate import evaluate_one
    from harness.run_repo import index_repo_once

    root = (BENCH / "fixtures" / "synthetic_django").resolve()
    _pid, tools, _perf = index_repo_once(root)
    inner = {
        "id": "probe",
        "kind": "edge_exists",
        "classification": "must_find",
        "spec": {
            "source": {"type": "Model", "name": "Order"},
            "target": {"type": "Model", "name": "NonexistentModelZZZ"},
            "edge": {"type": "FK_TO", "direction": "out"},
        },
    }
    assert evaluate_one(tools, inner).status == "failed"
    neg = {
        "id": "neg-probe",
        "kind": "negative",
        "classification": "must_not_find",
        "spec": {"assertion": inner},
    }
    out = evaluate_one(tools, neg)
    assert out.status == "passed"
    assert "absence" in (out.message or "")


def test_one_index_per_external(tmp_path):
    entry = _repo()
    index_calls = 0

    def index_once(root):
        nonlocal index_calls
        index_calls += 1
        return ("p", MagicMock(), {})

    with (
        patch("benchmark_run.ensure_pinned_checkout", return_value=(tmp_path, PIN)),
        patch("benchmark_run.index_repo_once", side_effect=index_once),
        patch(
            "benchmark_run.load_assertions",
            return_value={"reviewer_status": "not_reviewed", "assertions": []},
        ),
    ):
        benchmark_run._run_external(entry, clone=False, force=False, license_by_slug=None)
    assert index_calls == 1

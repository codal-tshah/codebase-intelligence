from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def assertion_outcome_lines(assertions: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for o in assertions.get("outcomes") or []:
        cid = o.get("classification", "")
        stat = o.get("status", "")
        msg = o.get("message") or ""
        detail = o.get("detail") or {}
        expect = o.get("kind", "")
        display = stat
        if detail.get("evidence"):
            ev = detail["evidence"]
            display = f"{stat}; evidence tier={ev.get('tier')} reason={ev.get('reason_code')}"
        line = f"- `{o.get('id')}` ({cid}, {expect}): **{display}**"
        if msg:
            line += f" — {msg}"
        lines.append(line)
    return lines


def write_run_reports(
    run_dir: Path,
    *,
    summary: dict[str, Any],
    markdown_sections: list[str] | None = None,
) -> tuple[Path, Path]:
    run_dir.mkdir(parents=True, exist_ok=True)
    json_path = run_dir / "results.json"
    md_path = run_dir / "report.md"
    payload = {**summary, "generated_at": datetime.now(UTC).isoformat()}
    json_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    lines = [
        "# Benchmark run",
        "",
        f"Generated: {payload['generated_at']}",
        "",
        "## Summary",
        "",
        f"- **run_id**: `{summary.get('run_id')}`",
        f"- **manifest_version**: `{summary.get('manifest_version')}`",
    ]

    fa = summary.get("fixture_assertions") or {}
    if fa:
        lines.append(
            f"- **fixture_calibration**: {fa.get('passed', 0)}/{fa.get('repos', 0)} passed, "
            f"{fa.get('failed', 0)} failed"
        )

    ext = summary.get("external_smoke") or {}
    lines.append(f"- **external_smoke**: ran={ext.get('ran')}")
    if ext.get("ran"):
        lines.append(
            f"  - selected={ext.get('selected', 0)}; "
            f"passed={ext.get('passed', 0)} failed={ext.get('failed', 0)} "
            f"smoke_only={ext.get('smoke_only', 0)} error={ext.get('error', 0)}"
        )
    if ext.get("note"):
        lines.append(f"  - {ext['note']}")
    if ext.get("exit_policy"):
        lines.append(f"  - Exit: {ext['exit_policy']}")

    lv = summary.get("license_verification") or {}
    if lv.get("ran"):
        lines.append(f"- **license_verification**: ran={lv.get('ran')} ({lv.get('summary', '')})")
    else:
        lines.append("- **license_verification**: not run (opt-in with `--verify-licenses`)")

    prec = summary.get("precision_review") or {}
    if prec.get("ran"):
        lines.append(f"- **manual_precision**: {prec.get('note', '')}")
    else:
        lines.append("- **manual_precision**: not reviewed (no labeled edge samples in this run)")

    workflows = summary.get("workflow_verification") or {}
    lines.append(f"- **workflow_verification** (CLI/MCP/dashboard): {workflows.get('status', 'not_run')}")

    lines.append("")
    if markdown_sections:
        lines.extend(markdown_sections)

    lv_results = lv.get("results") or []
    if lv_results:
        lines.extend(["", "## License verification", ""])
        for row in lv_results:
            lines.append(
                f"- **{row.get('slug')}**: {row.get('status')} | declared={row.get('declared_spdx')} | "
                f"file={row.get('license_file') or '-'} | inferred={row.get('inferred_spdx') or '-'} | "
                f"sha={(row.get('commit') or '')[:12]}"
            )
        lines.append("")

    lines.extend(["", "## Fixture calibration", ""])
    for repo in summary.get("repos") or []:
        if repo.get("tier") != "calibration" and repo.get("kind") != "fixture":
            continue
        slug = repo.get("slug")
        lines.append(f"### {slug}")
        lines.append(f"- Calibration status: **{repo.get('status')}**")
        a = repo.get("assertions") or {}
        lines.append(
            f"- Required: {a.get('required_passed')}/{a.get('required_total')} "
            f"(must_find {a.get('must_find_passed')}/{a.get('must_find_total')}, "
            f"must_not_find {a.get('must_not_passed')}/{a.get('must_not_total')})"
        )
        lines.append(
            f"- Optional skipped: {a.get('optional_skipped', 0)}; "
            f"unsupported: {a.get('unsupported', 0)}; ambiguous: {a.get('ambiguous', 0)}"
        )
        if a:
            lines.extend(["", "Per-assertion outcomes:", ""])
            lines.extend(assertion_outcome_lines(a))
        p = repo.get("performance")
        if p:
            lines.append("")
            lines.append(
                f"- Performance: index {p.get('index_wall_seconds')}s, "
                f"nodes {p.get('nodes')}, edges {p.get('edges')}, db {p.get('sqlite_db_mb')} MB"
            )
        pr = repo.get("precision")
        if pr and pr.get("reviewed_count"):
            lines.append(f"- Sampled precision (labeled only): {pr.get('precision')}")
        lines.append("")

    ext_results = summary.get("external_results") or []
    if ext_results or (ext.get("ran") and ext.get("selected") == 0):
        lines.extend(["", "## External repositories", ""])
        if not ext_results:
            lines.append("No enabled external/smoke repositories were selected for this run.")
            lines.append("")
        for repo in ext_results:
            slug = repo.get("slug")
            lines.append(f"### {slug}")
            lines.append(f"- URL: `{repo.get('url') or '-'}`")
            lines.append(f"- Matrix pin: `{(repo.get('matrix_commit') or '')[:12]}`")
            checked = repo.get("checked_out_sha")
            lines.append(f"- Checked out: `{(checked or '-')[:12] if checked else '-'}`")
            lic = repo.get("license")
            if lic:
                lines.append(f"- License: {lic.get('status')} (declared={lic.get('declared_spdx')})")
            lines.append(f"- Index: **{repo.get('index_status')}**")
            ast = repo.get("assertions_status")
            lines.append(f"- Assertions: **{ast}**")
            if repo.get("assertions_skip_reason"):
                lines.append(f"  - skip: {repo['assertions_skip_reason']}")
            lines.append(f"- Overall: **{repo.get('overall_status')}**")
            if repo.get("error_stage"):
                lines.append(f"- Error ({repo['error_stage']}): {repo.get('error_message')}")
            a = repo.get("assertions") or {}
            if a and ast in ("passed", "failed"):
                lines.append(f"- Required: {a.get('required_passed')}/{a.get('required_total')}")
                lines.extend(["", "Per-assertion outcomes:", ""])
                lines.extend(assertion_outcome_lines(a))
            p = repo.get("performance")
            if p:
                lines.append(
                    f"- Performance: index {p.get('index_wall_seconds')}s, "
                    f"nodes {p.get('nodes')}, edges {p.get('edges')}, db {p.get('sqlite_db_mb')} MB"
                )
            lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path, json_path

"""Regression tests for scripts/perf/audit-skill-contributions.py.

Guards the module-level HARD_EXCLUDE set and end-to-end cold-plugin
classification after consolidating `interdev` into `interplug` and protecting
skill-only authoring toolkits (`interplug`, `interskill`) from being flagged as
cold by MCP-only usage signals.
"""

import importlib.util
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "perf" / "audit-skill-contributions.py"

_SPEC = importlib.util.spec_from_file_location("audit_skill_contributions", SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
audit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(audit)

LONG_DESC = "A" * 600
SHORT_DESC = "B" * 120


def _write_cached_skill(
    plugins_root: Path,
    plugin: str,
    skill: str,
    description: str,
    *,
    marketplace: str = "interagency-marketplace",
    version: str = "1.0.0",
) -> Path:
    skill_dir = plugins_root / "cache" / marketplace / plugin / version / "skills" / skill
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(
        f"---\nname: {skill}\ndescription: {description}\n---\n\n# {skill}\n",
        encoding="utf-8",
    )
    return skill_md


def _build_fixture_cache(tmp_path: Path) -> Path:
    plugins_root = tmp_path / "plugins"
    _write_cached_skill(plugins_root, "interplug", "author-plugin", LONG_DESC)
    _write_cached_skill(plugins_root, "interskill", "author-skill", LONG_DESC)
    _write_cached_skill(plugins_root, "interdev", "legacy-dev", LONG_DESC)
    _write_cached_skill(plugins_root, "unexcluded-cold", "cold-skill", LONG_DESC)
    _write_cached_skill(plugins_root, "small-unexcluded", "tiny-skill", SHORT_DESC)
    return plugins_root


def _create_usage_db(db_path: Path, events: list[tuple[str, str]]) -> Path:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE tool_selection_events (tool_name TEXT, timestamp TEXT)"
        )
        conn.executemany(
            "INSERT INTO tool_selection_events (tool_name, timestamp) VALUES (?, ?)",
            events,
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


def _run_in_memory(plugins_root: Path, db_path: Path, out_path: Path) -> dict[str, dict]:
    audit.main(
        [
            "--plugins-root",
            str(plugins_root),
            "--db",
            str(db_path),
            "--out",
            str(out_path),
        ]
    )
    rows = json.loads(out_path.read_text(encoding="utf-8"))
    return {row["plugin"]: row for row in rows}


def _assert_hard_exclude_membership(hard_exclude: frozenset[str]) -> None:
    assert "interplug" in hard_exclude, "interplug must be hard-excluded"
    assert "interskill" in hard_exclude, "interskill must be hard-excluded"
    assert "interdev" not in hard_exclude, "retired interdev must not remain hard-excluded"


def _assert_cold_classification(by_plugin: dict[str, dict]) -> None:
    for excluded in ("interplug", "interskill"):
        row = by_plugin[excluded]
        assert row["mcp_calls_30d"] == 0
        assert row["desc_bytes"] > 500
        assert row["hard_excluded"] is True, f"{excluded} must be hard_excluded=True"
        assert row["cold"] is False, f"{excluded} must be cold=False"

    for cold_candidate in ("interdev", "unexcluded-cold"):
        row = by_plugin[cold_candidate]
        assert row["mcp_calls_30d"] == 0
        assert row["desc_bytes"] > 500
        assert row["hard_excluded"] is False, f"{cold_candidate} must be hard_excluded=False"
        assert row["cold"] is True, f"{cold_candidate} must be cold=True"


def test_hard_exclude_is_module_level_frozenset_with_expected_members() -> None:
    assert isinstance(audit.HARD_EXCLUDE, frozenset)
    assert all(name == name.lower() for name in audit.HARD_EXCLUDE)
    _assert_hard_exclude_membership(audit.HARD_EXCLUDE)

    # Preserve existing workflow-critical entries alongside the consolidation update.
    expected_retained = {
        "clavain",
        "interflux",
        "interspect",
        "intersearch",
        "interstat",
        "beads",
        "bd",
        "intermem",
        "interpath",
        "interwatch",
    }
    assert expected_retained.issubset(audit.HARD_EXCLUDE)


def test_end_to_end_cli_zero_mcp_usage_classification(tmp_path: Path) -> None:
    plugins_root = _build_fixture_cache(tmp_path)
    _write_cached_skill(plugins_root, "warm-mcp", "warm-skill", LONG_DESC)

    # SQLite DB with Skill invocations and warm MCP activity, but zero MCP calls
    # for interplug, interskill, interdev, unexcluded-cold, and small-unexcluded.
    now_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db_path = _create_usage_db(
        tmp_path / "metrics.db",
        [
            ("Skill", now_ts),
            ("mcp__plugin_warm-mcp_server__query", now_ts),
            ("mcp__plugin_warm-mcp_server__query", now_ts),
            ("mcp__plugin_warm-mcp_server__query", now_ts),
            ("mcp__plugin_warm-mcp_server__query", now_ts),
            ("mcp__plugin_warm-mcp_server__query", now_ts),
        ],
    )
    out_json = tmp_path / "audit.json"

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--plugins-root",
            str(plugins_root),
            "--db",
            str(db_path),
            "--out",
            str(out_json),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    rows = json.loads(out_json.read_text(encoding="utf-8"))
    by_plugin = {row["plugin"]: row for row in rows}
    _assert_cold_classification(by_plugin)

    # Small descriptions (<= 500 bytes) and warm MCP plugins (>= 5 calls) stay non-cold.
    assert by_plugin["small-unexcluded"]["hard_excluded"] is False
    assert by_plugin["small-unexcluded"]["cold"] is False
    assert by_plugin["warm-mcp"]["mcp_calls_30d"] == 5
    assert by_plugin["warm-mcp"]["hard_excluded"] is False
    assert by_plugin["warm-mcp"]["cold"] is False


def test_end_to_end_cli_stdout_without_metrics_db_and_case_insensitive(
    tmp_path: Path,
) -> None:
    plugins_root = _build_fixture_cache(tmp_path)
    _write_cached_skill(plugins_root, "InterPlug", "mixed-case", LONG_DESC)

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--plugins-root",
            str(plugins_root),
            "--db",
            str(tmp_path / "missing-metrics.db"),
            "--out",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    by_plugin = {row["plugin"]: row for row in json.loads(proc.stdout)}
    _assert_cold_classification(by_plugin)
    assert by_plugin["InterPlug"]["hard_excluded"] is True
    assert by_plugin["InterPlug"]["cold"] is False


def test_planted_inversion_removing_interplug_fails_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_root = _build_fixture_cache(tmp_path)
    missing_db = tmp_path / "missing.db"
    out_json = tmp_path / "audit-inverted-interplug.json"

    monkeypatch.setattr(audit, "HARD_EXCLUDE", audit.HARD_EXCLUDE - {"interplug"})

    with pytest.raises(AssertionError, match="interplug"):
        _assert_hard_exclude_membership(audit.HARD_EXCLUDE)

    by_plugin = _run_in_memory(plugins_root, missing_db, out_json)
    assert by_plugin["interplug"]["hard_excluded"] is False
    assert by_plugin["interplug"]["cold"] is True

    with pytest.raises(AssertionError, match="interplug"):
        _assert_cold_classification(by_plugin)


def test_planted_inversion_removing_interskill_fails_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_root = _build_fixture_cache(tmp_path)
    missing_db = tmp_path / "missing.db"
    out_json = tmp_path / "audit-inverted-interskill.json"

    monkeypatch.setattr(audit, "HARD_EXCLUDE", audit.HARD_EXCLUDE - {"interskill"})

    with pytest.raises(AssertionError, match="interskill"):
        _assert_hard_exclude_membership(audit.HARD_EXCLUDE)

    by_plugin = _run_in_memory(plugins_root, missing_db, out_json)
    assert by_plugin["interskill"]["hard_excluded"] is False
    assert by_plugin["interskill"]["cold"] is True

    with pytest.raises(AssertionError, match="interskill"):
        _assert_cold_classification(by_plugin)


def test_planted_inversion_readding_interdev_fails_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_root = _build_fixture_cache(tmp_path)
    missing_db = tmp_path / "missing.db"
    out_json = tmp_path / "audit-inverted-interdev.json"

    monkeypatch.setattr(audit, "HARD_EXCLUDE", audit.HARD_EXCLUDE | {"interdev"})

    with pytest.raises(AssertionError, match="interdev"):
        _assert_hard_exclude_membership(audit.HARD_EXCLUDE)

    by_plugin = _run_in_memory(plugins_root, missing_db, out_json)
    assert by_plugin["interdev"]["hard_excluded"] is True
    assert by_plugin["interdev"]["cold"] is False

    with pytest.raises(AssertionError, match="interdev"):
        _assert_cold_classification(by_plugin)

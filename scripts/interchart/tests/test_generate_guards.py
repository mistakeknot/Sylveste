"""Regression coverage for scripts/interchart/generate.sh refuse-to-write guards.

Relocated from mistakeknot/interchart under mk-f313.19 / mk-f313.18.

This generator has written a collapsed 6-node artefact over a good 244-node one
three times: fixed at the artefact level in d9e56df (2026-07-23), recurred in
bb3725e (2026-07-24), and again on 2026-07-27. Each fix repaired the file and
left the cause in place, so it came back.

These tests cover the cause instead of the artefact. They must keep failing
loudly if any guard is removed or weakened.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

MONOREPO_MARKERS = ("interverse", "os")


@pytest.fixture
def interchart_dir():
    """Directory holding the relocated interchart script bundle."""
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def repo_root():
    """Sylveste monorepo root."""
    return Path(__file__).resolve().parents[3]


def _run(script, *args, env=None):
    return subprocess.run(
        ["bash", str(script), *[str(a) for a in args]],
        capture_output=True,
        text=True,
        env=env,
    )


def _make_sparse_root(tmp_path):
    """A root that passes the marker check but has an almost empty estate.

    This is the git-worktree shape: interverse/ and os/ exist, but nearly none
    of the nested repos are materialised.
    """
    root = tmp_path / "sparse"
    plugin = root / "interverse" / "sample-plugin" / ".claude-plugin"
    plugin.mkdir(parents=True)
    (plugin / "plugin.json").write_text(
        json.dumps({"name": "sample-plugin", "version": "0.1.0", "description": "Sample plugin"}),
        encoding="utf-8",
    )
    (root / "os").mkdir(parents=True)
    return root


def _make_populated_root(tmp_path, plugin_count=16):
    """A synthetic monorepo root with os/Clavain and enough plugins to clear Guard 0-2."""
    root = tmp_path / "populated"
    clavain = root / "os" / "Clavain"
    (clavain / ".claude-plugin").mkdir(parents=True)
    (clavain / "skills" / "route").mkdir(parents=True)
    (clavain / "skills" / "route" / "SKILL.md").write_text(
        "---\nname: route\ndescription: Route tasks cleanly\n---\n",
        encoding="utf-8",
    )
    (clavain / ".claude-plugin" / "plugin.json").write_text(
        json.dumps(
            {
                "name": "clavain",
                "version": "1.0.0",
                "description": "Autonomous software agency hub",
                "skills": ["../skills/route"],
            }
        ),
        encoding="utf-8",
    )
    for idx in range(plugin_count):
        name = f"interdemo{idx}"
        pdir = root / "interverse" / name
        (pdir / ".claude-plugin").mkdir(parents=True)
        (pdir / "skills" / "core").mkdir(parents=True)
        (pdir / "skills" / "core" / "SKILL.md").write_text(
            f"---\nname: core\ndescription: Synthetic skill for {name}\n---\n",
            encoding="utf-8",
        )
        (pdir / ".claude-plugin" / "plugin.json").write_text(
            json.dumps(
                {
                    "name": name,
                    "version": "0.1.0",
                    "description": f"Companion plugin for Clavain ({name})",
                    "skills": ["../skills/core"],
                }
            ),
            encoding="utf-8",
        )
    return root


def test_refuses_a_root_that_is_not_the_monorepo(interchart_dir, tmp_path):
    """Passing a subdirectory as the root must fail, not silently rescope.

    The historical failure: one wrong argument narrowed the scan to a single
    subtree *and* redirected the output into that subtree's own docs/, because
    the output path is derived from the root.
    """
    out = tmp_path / "should-not-exist.html"
    result = _run(interchart_dir / "generate.sh", interchart_dir, out)

    assert result.returncode == 2, result.stderr
    assert "not the Sylveste monorepo root" in result.stderr
    assert not out.exists(), "refused run must not create the output"


def test_refuses_a_collapsed_scan_below_the_absolute_floor(interchart_dir, tmp_path):
    """A sparse root passes the marker check; the node floor must catch it.

    The floor exists because a ratio check alone is not enough: it needs a
    trustworthy baseline, and data/scan.json was once poisoned to 6 nodes in
    HEAD, so a cache-relative comparison would have compared 6 to 6 and passed.
    """
    root = _make_sparse_root(tmp_path)
    out = tmp_path / "floor.html"
    env = {
        **os.environ,
        "INTERCHART_ALLOW_MISSING": "1",
        "INTERCHART_SCAN_CACHE": str(tmp_path / "scan.json"),
    }

    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 3, result.stderr
    assert "below the absolute floor" in result.stderr
    assert not out.exists(), "refused run must not create the output"


def test_refuses_a_collapse_against_an_existing_artefact(interchart_dir, repo_root, tmp_path):
    """With the floor disabled, the ratio guard must still refuse and preserve.

    The prior artefact has to survive byte-for-byte — the whole point is that a
    failed run cannot destroy a good diagram.
    """
    root = _make_sparse_root(tmp_path)
    good = repo_root / "docs" / "diagrams" / "ecosystem.html"
    out = tmp_path / "existing.html"
    out.write_bytes(good.read_bytes())
    before = out.read_bytes()

    env = {
        **os.environ,
        "INTERCHART_MIN_NODES": "1",
        "INTERCHART_ALLOW_MISSING": "1",
        "INTERCHART_SCAN_CACHE": str(tmp_path / "scan.json"),
    }
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 3, result.stderr
    assert "scan collapsed" in result.stderr
    assert out.read_bytes() == before, "the existing artefact must be untouched"


def test_threshold_derivation_is_recorded_next_to_the_threshold(interchart_dir):
    """The ratio must ship with its derivation, not a bare number.

    0.5 was chosen because the largest legitimate decrease in this artefact's
    12-commit history is -22.9% (188 -> 145, 2026-04-05) while the failure mode
    is -97.6% (249 -> 6). Anyone retuning it needs those numbers in front of
    them, so they live in the script.
    """
    script = (interchart_dir / "generate.sh").read_text(encoding="utf-8")

    assert "THRESHOLD DERIVATION" in script
    assert "188 -> 145" in script
    assert "COLLAPSE_RATIO" in script


def test_repeat_runs_do_not_rewrite_an_unchanged_artefact(interchart_dir):
    """A correct run must be idempotent.

    Previously the HTML was written unconditionally with a fresh timestamp, so
    every run dirtied the repo even when nothing changed. The scan cache was
    already guarded against exactly this; the artefact anyone actually looks at
    was not.
    """
    script = (interchart_dir / "generate.sh").read_text(encoding="utf-8")

    assert "canonical_hash" in script
    assert "Unchanged:" in script


def test_generated_artifact_is_a_full_estate_scan(interchart_dir, repo_root):
    """The checked-in artefact and scan cache must both reflect the whole estate.

    data/scan.json once sat at 6 nodes in HEAD while ecosystem.html sat at 244 —
    the two halves of one artefact disagreeing by 40x, with nothing reporting it.
    """
    scan = json.loads((interchart_dir / "data" / "scan.json").read_text(encoding="utf-8"))
    html = (repo_root / "docs" / "diagrams" / "ecosystem.html").read_text(
        encoding="utf-8"
    )

    assert scan["stats"]["nodes"] >= 100, (
        f"scan cache has only {scan['stats']['nodes']} nodes — it was generated "
        "against a subtree, not the monorepo"
    )
    assert f'"nodes": {scan["stats"]["nodes"]}' in html, (
        "ecosystem.html and scripts/interchart/data/scan.json disagree on node "
        "count; they must match the same full-estate scan"
    )


def test_refuses_when_an_input_directory_is_missing(tmp_path, interchart_dir):
    """Guard 0: a missing input is fatal, because no count threshold can see it.

    This is the 219-vs-244 case. scan.js looked for os/clavain, Linux did not
    resolve the case, the hub vanished, and the artefact was 10% smaller — well
    inside every ratio guard. The only reliable signal was that an input the
    scanner asked for was not there.
    """
    root = tmp_path / "root"
    (root / "interverse").mkdir(parents=True)
    (root / "os").mkdir()  # exists, so guard 1 passes; Clavain absent inside it
    out = tmp_path / "out.html"
    env_base = {**os.environ, "INTERCHART_SCAN_CACHE": str(tmp_path / "scan.json")}

    result = _run(interchart_dir / "generate.sh", root, out, env=env_base)

    assert result.returncode == 4, result.stderr
    assert "could not see all its inputs" in result.stderr
    assert "os/Clavain not found" in result.stderr
    assert not out.exists(), "nothing may be written when an input is missing"

    # The escape hatch lets a legitimately partial checkout through, and the
    # remaining guards still apply to it.
    allowed = _run(
        interchart_dir / "generate.sh",
        root,
        out,
        env={**env_base, "INTERCHART_ALLOW_MISSING": "1"},
    )
    assert allowed.returncode == 3, allowed.stderr
    assert "below the absolute floor" in allowed.stderr
    assert not out.exists()


def test_dry_run_generates_valid_html_and_is_idempotent(interchart_dir, tmp_path):
    """Populated synthetic monorepo passes Guards 0, 1, 2 and stays idempotent."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    out = tmp_path / "ecosystem.html"
    scan_cache = tmp_path / "scan.json"
    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}

    first = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert first.returncode == 0, first.stderr
    assert "Generated:" in first.stdout
    assert out.exists()
    assert scan_cache.exists()

    html = out.read_text(encoding="utf-8")
    assert "/*DATA_PLACEHOLDER*/" not in html
    assert '"clavain"' in html
    assert '"interdemo0"' in html

    cached = json.loads(scan_cache.read_text(encoding="utf-8"))
    assert cached["stats"]["nodes"] >= 20
    assert cached["stats"]["byType"]["hub"] == 1
    assert cached["stats"]["byType"]["plugin"] == 16

    before_bytes = out.read_bytes()
    second = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert second.returncode == 0, second.stderr
    assert "Unchanged:" in second.stdout
    assert out.read_bytes() == before_bytes


def test_relocated_scripts_resolve_repo_root_without_plugin_dir_assumption(interchart_dir):
    """Relocated scripts must resolve Sylveste root from scripts/interchart/."""
    scan_src = (interchart_dir / "scan.js").read_text(encoding="utf-8")
    gen_src = (interchart_dir / "generate.sh").read_text(encoding="utf-8")
    deploy_src = (interchart_dir / "regenerate-and-deploy.sh").read_text(encoding="utf-8")

    assert "path.resolve(__dirname, '../..')" in scan_src
    assert "rev-parse --show-toplevel" in gen_src
    assert "rev-parse --show-toplevel" in deploy_src
    assert "PLUGIN_DIR" not in gen_src
    assert "interverse/interchart" not in gen_src
    assert "interverse/interchart" not in deploy_src


def test_regenerate_and_deploy_refuses_non_monorepo_root(interchart_dir, tmp_path):
    """Deploy wrapper fails fast before touching gsvdotcom when root lacks markers."""
    fake_gsv = tmp_path / "nonexistent-gsvdotcom"
    result = _run(interchart_dir / "regenerate-and-deploy.sh", interchart_dir, fake_gsv)

    assert result.returncode == 1, result.stderr
    assert "Sylveste root not found" in result.stderr
    assert not fake_gsv.exists()

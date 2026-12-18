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
import shlex
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

MONOREPO_MARKERS = ("interverse", "os")
WAVE1_RETIRED_PLUGINS = frozenset(
    {
        "interboxd",
        "intercache",
        "interchart",
        "interdeploy",
        "interfer",
        "interfluence",
        "interform",
        "interkasten",
        "intername",
        "interop",
        "interscout",
        "interseed",
        "intersense",
        "intership",
        "interslack",
        "intertrack",
        "intertree",
    }
)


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

    The prior artefact AND scan cache have to survive byte-for-byte — the whole
    point is that a failed run cannot destroy a good diagram or corrupt scan.json.
    """
    root = _make_sparse_root(tmp_path)
    good = repo_root / "docs" / "diagrams" / "ecosystem.html"
    out = tmp_path / "existing.html"
    out.write_bytes(good.read_bytes())
    before_html = out.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {
        **os.environ,
        "INTERCHART_MIN_NODES": "1",
        "INTERCHART_ALLOW_MISSING": "1",
        "INTERCHART_SCAN_CACHE": str(scan_cache),
    }
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 3, result.stderr
    assert "scan collapsed" in result.stderr
    assert out.read_bytes() == before_html, "the existing artefact must be untouched"
    assert scan_cache.read_bytes() == before_cache, "the scan cache must be untouched on Guard 2 refusal"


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
    before_cache_bytes = scan_cache.read_bytes()
    second = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert second.returncode == 0, second.stderr
    assert "Unchanged:" in second.stdout
    assert out.read_bytes() == before_bytes
    assert scan_cache.read_bytes() == before_cache_bytes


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


def _clean_git_env(base_env=None, *, extra_path=None):
    env = dict(os.environ if base_env is None else base_env)
    env.update(
        {
            "GIT_AUTHOR_NAME": "Interchart Test",
            "GIT_AUTHOR_EMAIL": "interchart-test@example.invalid",
            "GIT_COMMITTER_NAME": "Interchart Test",
            "GIT_COMMITTER_EMAIL": "interchart-test@example.invalid",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null",
        }
    )
    if extra_path is not None:
        env["PATH"] = f"{extra_path}{os.pathsep}{env.get('PATH', '')}"
    return env


def _git(repo, *args, env=None):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=_clean_git_env(env),
    )


def _init_gsvdotcom_fixture(tmp_path, published_html_bytes, origin_url):
    """Create an isolated bare upstream + local checkout with optional published embed HTML."""
    bare = tmp_path / "gsvdotcom-upstream.git"
    subprocess.run(
        ["git", "init", "--bare", "--quiet", "--initial-branch=main", str(bare)],
        check=True,
        capture_output=True,
        env=_clean_git_env(),
    )

    seed = tmp_path / "gsvdotcom-seed"
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=main", str(seed)],
        check=True,
        capture_output=True,
        env=_clean_git_env(),
    )
    if published_html_bytes is not None:
        target = seed / "public" / "interchart" / "embed" / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(published_html_bytes)
        _git(seed, "add", "public/interchart/embed/index.html")
    else:
        (seed / "README.md").write_text("seed repo without published interchart\n", encoding="utf-8")
        _git(seed, "add", "README.md")
    _git(seed, "commit", "-qm", "seed published interchart")
    _git(seed, "remote", "add", "origin", str(bare))
    _git(seed, "push", "--quiet", "origin", "HEAD:refs/heads/main")

    checkout = tmp_path / "gsvdotcom-checkout"
    subprocess.run(
        ["git", "clone", "--quiet", str(bare), str(checkout)],
        check=True,
        capture_output=True,
        env=_clean_git_env(),
    )
    _git(checkout, "remote", "set-url", "origin", origin_url)
    return bare, checkout


def _make_git_fetch_push_harness(tmp_path, canonical_url, bare_repo):
    """Test-only PATH git wrapper routing ONLY fetch/push for canonical_url to bare_repo.

    `remote get-url` is untouched, so regenerate-and-deploy.sh executes its real
    strict destination validation without any production bypass.
    """
    real_git = shutil.which("git")
    assert real_git, "git binary must be available on PATH"
    bin_dir = tmp_path / "git-harness-bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    shim = bin_dir / "git"
    shim.write_text(
        f"""#!/usr/bin/env bash
set -euo pipefail
subcmd=""
args=("$@")
i=0
while [ "$i" -lt "${{#args[@]}}" ]; do
  a="${{args[$i]}}"
  case "$a" in
    -C|-c|--git-dir|--work-tree)
      i=$((i + 2))
      continue
      ;;
    -*)
      i=$((i + 1))
      continue
      ;;
    *)
      subcmd="$a"
      break
      ;;
  esac
done
if [ "$subcmd" = "fetch" ] || [ "$subcmd" = "push" ]; then
  exec {shlex.quote(real_git)} -c {shlex.quote(f"url.{bare_repo}.insteadOf={canonical_url}")} "$@"
fi
exec {shlex.quote(real_git)} "$@"
""",
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return bin_dir


def test_guard0_refuses_existing_empty_clavain_dir_and_preserves_artifacts(interchart_dir, repo_root, tmp_path):
    """Finding #2a: existing but empty os/Clavain/ must fail closed (exit 4)."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    shutil.rmtree(root / "os" / "Clavain")
    (root / "os" / "Clavain").mkdir(parents=True)

    out = tmp_path / "existing.html"
    out.write_bytes((repo_root / "docs" / "diagrams" / "ecosystem.html").read_bytes())
    before_html = out.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 4, result.stderr
    assert "could not see all its inputs" in result.stderr
    assert "hub manifest" in result.stderr
    assert out.read_bytes() == before_html
    assert scan_cache.read_bytes() == before_cache


@pytest.mark.parametrize(
    "bad_manifest,expected_msg",
    [
        ("{not valid json", "malformed JSON"),
        ("{}", "missing required metadata"),
        ('{"name": "clavain"}', "missing required metadata"),
        ('{"version": "1.0.0"}', "missing required metadata"),
        ('{"name": "not-clavain", "version": "1.0.0"}', "missing required metadata"),
        ('{"name": "Clavain", "version": "1.0.0"}', "missing required metadata"),
        ('{"name": " clavain ", "version": "1.0.0"}', "missing required metadata"),
        ('{"name": "CLAVAIN", "version": "1.0.0"}', "missing required metadata"),
        ('{"name": 123, "version": "1.0.0"}', "missing required metadata"),
        ("[]", "missing required metadata"),
    ],
)
def test_guard0_refuses_malformed_clavain_manifest_and_preserves_artifacts(
    interchart_dir, repo_root, tmp_path, bad_manifest, expected_msg
):
    """Finding #2b: malformed or incomplete os/Clavain plugin.json must fail closed (exit 4)."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    manifest_path = root / "os" / "Clavain" / ".claude-plugin" / "plugin.json"
    manifest_path.write_text(bad_manifest, encoding="utf-8")

    out = tmp_path / "existing.html"
    out.write_bytes((repo_root / "docs" / "diagrams" / "ecosystem.html").read_bytes())
    before_html = out.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 4, result.stderr
    assert "could not see all its inputs" in result.stderr
    assert expected_msg in result.stderr
    assert out.read_bytes() == before_html
    assert scan_cache.read_bytes() == before_cache


def test_optional_non_hub_dir_without_manifest_warns_without_tripping_guard0(interchart_dir, tmp_path):
    """Legitimate non-plugin dirs under interverse/ stay warnings, not Guard 0 failures."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    (root / "interverse" / "_scratch").mkdir(parents=True)

    out = tmp_path / "ecosystem.html"
    scan_cache = tmp_path / "scan.json"
    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 0, result.stderr
    assert "warn: no manifest" in result.stderr
    assert out.exists()


def test_scan_and_generate_exclude_all_wave1_retired_plugins_and_keep_interject(interchart_dir, tmp_path):
    """Finding #3: all 17 Wave 1 retired plugin dirs are excluded; interject stays active."""
    root = _make_populated_root(tmp_path, plugin_count=16)

    # Populate interject (held active under mk-f313.20).
    ij = root / "interverse" / "interject"
    (ij / ".claude-plugin").mkdir(parents=True)
    (ij / "skills" / "discover").mkdir(parents=True)
    (ij / "skills" / "discover" / "SKILL.md").write_text(
        "---\nname: discover\ndescription: Ambient discovery feed\n---\n",
        encoding="utf-8",
    )
    (ij / ".claude-plugin" / "plugin.json").write_text(
        json.dumps(
            {
                "name": "interject",
                "version": "0.1.15",
                "description": "Ambient discovery and research engine",
                "skills": ["../skills/discover"],
                "mcpServers": {"interject": {"type": "stdio", "command": "interject-mcp"}},
            }
        ),
        encoding="utf-8",
    )

    # Populate ALL 17 Wave 1 retired plugins on disk (including interchart & interslack).
    for retired in sorted(WAVE1_RETIRED_PLUGINS):
        rdir = root / "interverse" / retired
        (rdir / ".claude-plugin").mkdir(parents=True)
        (rdir / "skills" / "legacy").mkdir(parents=True)
        (rdir / "skills" / "legacy" / "SKILL.md").write_text(
            f"---\nname: legacy\ndescription: Retired skill for {retired}\n---\n",
            encoding="utf-8",
        )
        (rdir / ".claude-plugin" / "plugin.json").write_text(
            json.dumps(
                {
                    "name": retired,
                    "version": "0.1.0",
                    "description": f"Companion plugin for Clavain ({retired})",
                    "skills": ["../skills/legacy"],
                }
            ),
            encoding="utf-8",
        )

    # Also test a retired plugin in a non-matching directory name.
    aliased = root / "interverse" / "legacy-slack-alias"
    (aliased / ".claude-plugin").mkdir(parents=True)
    (aliased / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "interslack", "version": "0.1.2", "description": "Slack ops plugin"}),
        encoding="utf-8",
    )

    scan_proc = subprocess.run(
        ["node", str(interchart_dir / "scan.js"), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert scan_proc.returncode == 0, scan_proc.stderr
    scanned = json.loads(scan_proc.stdout)
    node_ids = {node["id"] for node in scanned["nodes"]}

    for retired in sorted(WAVE1_RETIRED_PLUGINS):
        assert retired not in node_ids, f"retired plugin {retired} leaked into scan.js nodes"
        assert not any(nid.startswith(f"{retired}:") or f":{retired}:" in nid for nid in node_ids)
        assert not any(
            edge["source"] == retired or edge["target"] == retired for edge in scanned["edges"]
        )
        assert not any(
            ov["source"] == retired or ov["target"] == retired for ov in scanned["overlaps"]
        )

    assert "interject" in node_ids
    assert "interject:discover" in node_ids
    assert "mcp:interject:interject" in node_ids

    out = tmp_path / "ecosystem.html"
    scan_cache = tmp_path / "scan.json"
    gen = _run(
        interchart_dir / "generate.sh",
        root,
        out,
        env={**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)},
    )
    assert gen.returncode == 0, gen.stderr
    html = out.read_text(encoding="utf-8")
    assert '"interject"' in html
    assert '"interslack"' not in html
    assert '"interchart"' not in html


def test_regenerate_and_deploy_enforces_guard2_against_published_baseline(interchart_dir, repo_root, tmp_path):
    """Finding #1: deploy wrapper materializes gsvdotcom baseline BEFORE generate.sh.

    Reproduces Codex's 244 -> 40 (-83.6%) collapse scenario: wrapper must exit 3,
    leave both the published diagram and data/scan.json byte-identical, make zero
    commits/pushes, and cleanly tear down the detached worktree.
    """
    canonical_url = "https://github.com/gensysven/gsvdotcom.git"
    root = _make_populated_root(tmp_path, plugin_count=16)
    published_bytes = (repo_root / "docs" / "diagrams" / "ecosystem.html").read_bytes()
    bare, checkout = _init_gsvdotcom_fixture(tmp_path, published_bytes, canonical_url)
    before_bare_sha = _git(bare, "rev-parse", "refs/heads/main").stdout.strip()
    before_published = _git(bare, "show", "refs/heads/main:public/interchart/embed/index.html").stdout.encode("utf-8")

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    harness_bin = _make_git_fetch_push_harness(tmp_path, canonical_url, bare)
    env = _clean_git_env(extra_path=harness_bin)
    env["INTERCHART_SCAN_CACHE"] = str(scan_cache)
    env["TMPDIR"] = str(tmp_path)

    result = _run(interchart_dir / "regenerate-and-deploy.sh", root, checkout, env=env)

    assert result.returncode == 3, result.stderr
    assert "scan collapsed" in result.stderr
    assert _git(bare, "rev-parse", "refs/heads/main").stdout.strip() == before_bare_sha
    assert (
        _git(bare, "show", "refs/heads/main:public/interchart/embed/index.html").stdout.encode("utf-8")
        == before_published
    )
    assert (checkout / "public" / "interchart" / "embed" / "index.html").read_bytes() == published_bytes
    assert scan_cache.read_bytes() == before_cache

    worktrees = [
        line for line in _git(checkout, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ")
    ]
    assert len(worktrees) == 1, f"detached worktree leaked after Guard 2 refusal: {worktrees}"


def test_regenerate_and_deploy_guard0_failure_leaves_published_and_cache_untouched(
    interchart_dir, repo_root, tmp_path
):
    """Deploy wrapper exits 4 on missing/empty os/Clavain and leaves artifacts untouched."""
    canonical_url = "https://github.com/gensysven/gsvdotcom.git"
    root = _make_populated_root(tmp_path, plugin_count=16)
    shutil.rmtree(root / "os" / "Clavain")
    (root / "os" / "Clavain").mkdir(parents=True)

    published_bytes = (repo_root / "docs" / "diagrams" / "ecosystem.html").read_bytes()
    bare, checkout = _init_gsvdotcom_fixture(tmp_path, published_bytes, canonical_url)
    before_bare_sha = _git(bare, "rev-parse", "refs/heads/main").stdout.strip()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    harness_bin = _make_git_fetch_push_harness(tmp_path, canonical_url, bare)
    env = _clean_git_env(extra_path=harness_bin)
    env["INTERCHART_SCAN_CACHE"] = str(scan_cache)
    env["TMPDIR"] = str(tmp_path)

    result = _run(interchart_dir / "regenerate-and-deploy.sh", root, checkout, env=env)

    assert result.returncode == 4, result.stderr
    assert _git(bare, "rev-parse", "refs/heads/main").stdout.strip() == before_bare_sha
    assert scan_cache.read_bytes() == before_cache
    worktrees = [
        line for line in _git(checkout, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ")
    ]
    assert len(worktrees) == 1


@pytest.mark.parametrize(
    "canonical_url",
    [
        "https://github.com/gensysven/gsvdotcom.git",
        "https://github.com/gensysven/generalsystemsventures.git",
    ],
)
def test_regenerate_and_deploy_noop_and_legitimate_update_with_clean_worktree(
    interchart_dir, tmp_path, canonical_url
):
    """Valid deploy is idempotent when unchanged and publishes cleanly on non-collapsed growth."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    seed_html = tmp_path / "seed.html"
    scan_cache = tmp_path / "scan.json"
    seed_run = _run(
        interchart_dir / "generate.sh",
        root,
        seed_html,
        env={**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)},
    )
    assert seed_run.returncode == 0, seed_run.stderr

    bare, checkout = _init_gsvdotcom_fixture(tmp_path, seed_html.read_bytes(), canonical_url)
    sha0 = _git(bare, "rev-parse", "refs/heads/main").stdout.strip()

    harness_bin = _make_git_fetch_push_harness(tmp_path, canonical_url, bare)
    env = _clean_git_env(extra_path=harness_bin)
    env["INTERCHART_SCAN_CACHE"] = str(scan_cache)
    env["TMPDIR"] = str(tmp_path)

    # 1. Identical estate -> no-op, zero commits pushed.
    noop = _run(interchart_dir / "regenerate-and-deploy.sh", root, checkout, env=env)
    assert noop.returncode == 0, noop.stderr
    assert "no changes" in noop.stdout
    assert _git(bare, "rev-parse", "refs/heads/main").stdout.strip() == sha0

    # 2. Add a 17th plugin -> Guard 2 passes, commits & pushes to main.
    pdir = root / "interverse" / "interdemo16"
    (pdir / ".claude-plugin").mkdir(parents=True)
    (pdir / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "interdemo16", "version": "0.1.0", "description": "Added synthetic plugin"}),
        encoding="utf-8",
    )
    publish = _run(interchart_dir / "regenerate-and-deploy.sh", root, checkout, env=env)
    assert publish.returncode == 0, publish.stderr
    assert "published to" in publish.stdout

    sha1 = _git(bare, "rev-parse", "refs/heads/main").stdout.strip()
    assert sha1 != sha0
    updated_html = _git(bare, "show", "refs/heads/main:public/interchart/embed/index.html").stdout
    assert '"interdemo16"' in updated_html

    worktrees = [
        line for line in _git(checkout, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ")
    ]
    assert len(worktrees) == 1


@pytest.mark.parametrize(
    "bad_url",
    [
        "fake-gsvdotcom",
        "/tmp/fake-gsvdotcom",
        "file:///tmp/fake-gsvdotcom.git",
        "https://evil.example/gsvdotcom.git",
        "https://evil.example/gensysven/gsvdotcom.git",
        "https://github.com/otherorg/gsvdotcom.git",
        "https://github.com/otherorg/gsvdotcom",
        "https://github.com/mistakeknot/gsvdotcom",
        "https://github.com/mistakeknot/gsvdotcom.git",
        "git@github.com:mistakeknot/gsvdotcom",
        "git@github.com:mistakeknot/gsvdotcom.git",
        "ssh://git@github.com/mistakeknot/gsvdotcom",
        "ssh://git@github.com/mistakeknot/gsvdotcom.git",
        "https://github.com/mistakeknot/generalsystemsventures.git",
        "https://github.com/gensysven/fake-gsvdotcom.git",
        "https://github.com/gensysven/gsvdotcom-fork.git",
        "https://github.com/gensysven/generalsystemsventures-fork.git",
        "https://github.com/gensysven/gsvdotcom.git.evil.example",
        "https://github.com/gensysven/gsvdotcom/extra",
        "http://github.com/gensysven/gsvdotcom.git",
        "http://github.com/gensysven/generalsystemsventures.git",
        "git@evil.example:gensysven/gsvdotcom.git",
        "git@github.com:otherorg/gsvdotcom.git",
        "ssh://git@github.com/otherorg/gsvdotcom.git",
    ],
)
def test_regenerate_and_deploy_rejects_non_canonical_origin_urls(interchart_dir, tmp_path, bad_url):
    """R3 Finding #2: archived mistakeknot/gsvdotcom, substrings, and non-canonical origins fail closed."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    gsv = tmp_path / "repo"
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=main", str(gsv)],
        check=True,
        capture_output=True,
        env=_clean_git_env(),
    )
    _git(gsv, "remote", "add", "origin", bad_url)

    scan_cache = tmp_path / "scan.json"
    env = _clean_git_env()
    env["INTERCHART_SCAN_CACHE"] = str(scan_cache)
    env["TMPDIR"] = str(tmp_path)

    result = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=env)
    assert result.returncode == 1, f"expected rejection for {bad_url!r}, got stdout={result.stdout!r} stderr={result.stderr!r}"
    assert "refusing unapproved gsvdotcom origin" in result.stderr
    assert not scan_cache.exists(), "destination failure must stop before running generate.sh"


def test_regenerate_and_deploy_rejects_spoofed_mixed_pushurl_and_wrong_remote_or_branch(interchart_dir, tmp_path):
    """R3 Finding #2: spoofed/mixed fetch/push URLs, multi-URL smuggling, wrong remote, and wrong branch fail closed."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    gsv = tmp_path / "repo"
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=main", str(gsv)],
        check=True,
        capture_output=True,
        env=_clean_git_env(),
    )
    _git(gsv, "remote", "add", "origin", "https://github.com/gensysven/gsvdotcom.git")

    # 1. Spoofed pushurl
    _git(gsv, "remote", "set-url", "--push", "origin", "/tmp/fake-gsvdotcom")
    res_push = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=_clean_git_env())
    assert res_push.returncode == 1
    assert "unapproved gsvdotcom origin push URL" in res_push.stderr

    # 2. Archived owner in pushurl (mixed-owner push URL)
    _git(gsv, "remote", "set-url", "--push", "origin", "https://github.com/mistakeknot/gsvdotcom.git")
    res_archived_push = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=_clean_git_env())
    assert res_archived_push.returncode == 1
    assert "unapproved gsvdotcom origin push URL" in res_archived_push.stderr

    # 3. Mixed canonical repos: gsvdotcom fetch + generalsystemsventures push (and reverse)
    _git(gsv, "remote", "set-url", "--push", "origin", "https://github.com/gensysven/generalsystemsventures.git")
    res_mixed_push = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=_clean_git_env())
    assert res_mixed_push.returncode == 1
    assert "mixed gsvdotcom origin fetch/push URLs" in res_mixed_push.stderr

    _git(gsv, "remote", "set-url", "origin", "https://github.com/gensysven/generalsystemsventures.git")
    _git(gsv, "remote", "set-url", "--push", "origin", "https://github.com/gensysven/gsvdotcom.git")
    res_mixed_push_rev = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=_clean_git_env())
    assert res_mixed_push_rev.returncode == 1
    assert "mixed gsvdotcom origin fetch/push URLs" in res_mixed_push_rev.stderr
    _git(gsv, "remote", "set-url", "origin", "https://github.com/gensysven/gsvdotcom.git")

    # 4. Multi-pushurl smuggling (canonical first, rogue or different canonical second)
    _git(gsv, "remote", "set-url", "--push", "origin", "https://github.com/gensysven/gsvdotcom.git")
    _git(gsv, "remote", "set-url", "--add", "--push", "origin", "https://evil.example/gsvdotcom.git")
    res_multi = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=_clean_git_env())
    assert res_multi.returncode == 1
    assert "unapproved gsvdotcom origin push URL" in res_multi.stderr

    _git(gsv, "config", "--unset-all", "remote.origin.pushurl")
    _git(gsv, "remote", "set-url", "--push", "origin", "https://github.com/gensysven/gsvdotcom.git")
    _git(gsv, "remote", "set-url", "--add", "--push", "origin", "https://github.com/gensysven/generalsystemsventures.git")
    res_multi_mixed = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=_clean_git_env())
    assert res_multi_mixed.returncode == 1
    assert "mixed gsvdotcom origin fetch/push URLs" in res_multi_mixed.stderr

    # 5. Mixed fetch URLs (gensysven/gsvdotcom + gensysven/generalsystemsventures)
    _git(gsv, "config", "--unset-all", "remote.origin.pushurl")
    _git(gsv, "remote", "set-url", "--add", "origin", "https://github.com/gensysven/generalsystemsventures.git")
    res_mixed_fetch = _run(interchart_dir / "regenerate-and-deploy.sh", root, gsv, env=_clean_git_env())
    assert res_mixed_fetch.returncode == 1
    assert "mixed gsvdotcom origin fetch URLs" in res_mixed_fetch.stderr

    # Restore clean single fetch URL and matching protocol-variant push URL (same repo -> valid!)
    _git(gsv, "config", "--unset-all", "remote.origin.url")
    _git(gsv, "remote", "set-url", "--add", "origin", "https://github.com/gensysven/gsvdotcom.git")
    _git(gsv, "remote", "set-url", "--push", "origin", "git@github.com:gensysven/gsvdotcom.git")
    res_same_identity = _run(
        interchart_dir / "regenerate-and-deploy.sh", "--validate-destination", root, gsv, env=_clean_git_env()
    )
    assert res_same_identity.returncode == 0, res_same_identity.stderr

    _git(gsv, "config", "--unset-all", "remote.origin.pushurl")

    # 6. Wrong remote
    env_bad_remote = _clean_git_env()
    env_bad_remote["INTERCHART_DEPLOY_REMOTE"] = "upstream"
    res_remote = _run(
        interchart_dir / "regenerate-and-deploy.sh", "--validate-destination", root, gsv, env=env_bad_remote
    )
    assert res_remote.returncode == 1
    assert "unapproved remote" in res_remote.stderr

    # 7. Wrong branch
    env_bad_branch = _clean_git_env()
    env_bad_branch["INTERCHART_DEPLOY_BRANCH"] = "gh-pages"
    res_branch = _run(
        interchart_dir / "regenerate-and-deploy.sh", "--validate-destination", root, gsv, env=env_bad_branch
    )
    assert res_branch.returncode == 1
    assert "unapproved branch" in res_branch.stderr


@pytest.mark.parametrize(
    "good_url",
    [
        "https://github.com/gensysven/gsvdotcom",
        "https://github.com/gensysven/gsvdotcom.git",
        "git@github.com:gensysven/gsvdotcom",
        "git@github.com:gensysven/gsvdotcom.git",
        "ssh://git@github.com/gensysven/gsvdotcom",
        "ssh://git@github.com/gensysven/gsvdotcom.git",
        "https://github.com/gensysven/generalsystemsventures",
        "https://github.com/gensysven/generalsystemsventures.git",
        "git@github.com:gensysven/generalsystemsventures",
        "git@github.com:gensysven/generalsystemsventures.git",
        "ssh://git@github.com/gensysven/generalsystemsventures",
        "ssh://git@github.com/gensysven/generalsystemsventures.git",
    ],
)
def test_regenerate_and_deploy_accepts_canonical_gsvdotcom_urls(interchart_dir, tmp_path, good_url):
    """R3 Finding #2: exact canonical gensysven/gsvdotcom & gensysven/generalsystemsventures URLs pass."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    gsv = tmp_path / "repo"
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=main", str(gsv)],
        check=True,
        capture_output=True,
        env=_clean_git_env(),
    )
    _git(gsv, "remote", "add", "origin", good_url)

    result = _run(
        interchart_dir / "regenerate-and-deploy.sh",
        "--validate-destination",
        root,
        gsv,
        env=_clean_git_env(),
    )
    assert result.returncode == 0, f"expected acceptance for {good_url!r}, got stderr={result.stderr!r}"
    assert "destination validated" in result.stdout


@pytest.mark.parametrize(
    "case_name,baseline_html",
    [
        pytest.param(
            "malformed-unclosed-script",
            '<html><body><script>const data = {"stats":{"nodes":244};</body></html>',
            id="malformed-unclosed-script",
        ),
        pytest.param(
            "malformed-invalid-json",
            "<html><body><script>const data = {stats: {nodes: 244}};</script></body></html>",
            id="malformed-invalid-json",
        ),
        pytest.param(
            "count-free-html",
            "<html><body><h1>Interchart</h1><script>console.log('ready');</script></body></html>",
            id="count-free-html",
        ),
        pytest.param("empty-file", "", id="empty-file"),
        pytest.param(
            "zero-count-payload",
            '<html><body><script>const data = {"stats":{"nodes":0},"nodes":[]};</script></body></html>',
            id="zero-count-payload",
        ),
        pytest.param(
            "zero-count-no-nodes-array",
            '<html><body><script>const data = {"stats":{"nodes":0}};</script></body></html>',
            id="zero-count-no-nodes-array",
        ),
        pytest.param(
            "mismatched-node-array",
            '<html><body><script>const data = {"stats":{"nodes":244},"nodes":[{"id":"only-one"}]};</script></body></html>',
            id="mismatched-node-array",
        ),
        pytest.param(
            "ambiguous-duplicate-payload",
            '<html><body><script>const data = {"stats":{"nodes":1},"nodes":[{"id":"a"}]};</script>'
            '<script>const data = {"stats":{"nodes":244},"nodes":'
            + json.dumps([{"id": f"n{i}"} for i in range(244)])
            + "};</script></body></html>",
            id="ambiguous-duplicate-payload",
        ),
    ],
)
def test_guard2_fails_closed_on_unusable_existing_baseline(interchart_dir, tmp_path, case_name, baseline_html):
    """R3 Finding #1: malformed, count-free, zero-count, mismatched, or ambiguous baselines exit 3."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    out = tmp_path / f"{case_name}.html"
    out.write_text(baseline_html, encoding="utf-8")
    before_html = out.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 3, f"{case_name}: expected exit 3, got {result.returncode}, stderr={result.stderr!r}"
    assert "REFUSING TO WRITE" in result.stderr
    assert out.read_bytes() == before_html, f"{case_name}: existing output HTML must be preserved byte-identically"
    assert scan_cache.read_bytes() == before_cache, f"{case_name}: scan cache must be preserved byte-identically"


def test_guard2_fails_closed_on_missing_explicit_baseline_env(interchart_dir, repo_root, tmp_path):
    """R3 Finding #1: missing INTERCHART_BASELINE_HTML fails closed (exit 3) and preserves files."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    missing_baseline = tmp_path / "does-not-exist.html"

    # (a) When output already exists -> preserved byte-identically
    out_existing = tmp_path / "existing.html"
    out_existing.write_bytes((repo_root / "docs" / "diagrams" / "ecosystem.html").read_bytes())
    before_html = out_existing.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {
        **os.environ,
        "INTERCHART_SCAN_CACHE": str(scan_cache),
        "INTERCHART_BASELINE_HTML": str(missing_baseline),
    }
    res_existing = _run(interchart_dir / "generate.sh", root, out_existing, env=env)
    assert res_existing.returncode == 3, res_existing.stderr
    assert "missing or unreadable" in res_existing.stderr
    assert out_existing.read_bytes() == before_html
    assert scan_cache.read_bytes() == before_cache

    # (b) Even when output does not exist -> explicit missing baseline still fails closed (exit 3)
    out_absent = tmp_path / "absent.html"
    res_absent = _run(interchart_dir / "generate.sh", root, out_absent, env=env)
    assert res_absent.returncode == 3, res_absent.stderr
    assert not out_absent.exists()
    assert scan_cache.read_bytes() == before_cache


@pytest.mark.parametrize(
    "prefix",
    [
        pytest.param('<!-- "nodes":1 -->\n', id="html-comment-nodes-1"),
        pytest.param(
            '<!-- <script>const data = {"stats":{"nodes":1},"nodes":[{"id":"x"}]};</script> -->\n',
            id="html-comment-fake-script",
        ),
    ],
)
def test_guard2_ignores_prepended_html_comment_spoofing(interchart_dir, repo_root, tmp_path, prefix):
    """R3 Finding #1: HTML comments before the real 244-node payload cannot bypass Guard 2."""
    root = _make_populated_root(tmp_path, plugin_count=16)  # ~40 nodes -> -83.6% vs 244
    genuine = (repo_root / "docs" / "diagrams" / "ecosystem.html").read_text(encoding="utf-8")
    out = tmp_path / "comment-spoofed.html"
    out.write_text(prefix + genuine, encoding="utf-8")
    before_html = out.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 3, result.stderr
    assert "scan collapsed: 244 nodes" in result.stderr
    assert out.read_bytes() == before_html
    assert scan_cache.read_bytes() == before_cache


@pytest.mark.parametrize(
    "case_name,published_bytes_kind",
    [
        ("missing-published", "missing"),
        ("count-free-published", "count_free"),
        ("zero-count-published", "zero_count"),
        ("comment-spoofed-244-published", "comment_spoofed"),
    ],
)
def test_regenerate_and_deploy_fails_closed_on_missing_or_unusable_or_spoofed_baseline(
    interchart_dir, repo_root, tmp_path, case_name, published_bytes_kind
):
    """R3 Finding #1: deploy wrapper exits 3 on missing, count-free, zero-count, or comment-spoofed baselines."""
    canonical_url = "https://github.com/gensysven/gsvdotcom.git"
    root = _make_populated_root(tmp_path, plugin_count=16)

    if published_bytes_kind == "missing":
        published_bytes = None
    elif published_bytes_kind == "count_free":
        published_bytes = b"<html><body><p>placeholder without embedded data</p></body></html>\n"
    elif published_bytes_kind == "zero_count":
        published_bytes = b'<html><body><script>const data = {"stats":{"nodes":0},"nodes":[]};</script></body></html>\n'
    elif published_bytes_kind == "comment_spoofed":
        genuine = (repo_root / "docs" / "diagrams" / "ecosystem.html").read_bytes()
        published_bytes = b'<!-- "nodes":1 -->\n' + genuine
    else:
        raise AssertionError(published_bytes_kind)

    bare, checkout = _init_gsvdotcom_fixture(tmp_path, published_bytes, canonical_url)
    before_bare_sha = _git(bare, "rev-parse", "refs/heads/main").stdout.strip()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    harness_bin = _make_git_fetch_push_harness(tmp_path, canonical_url, bare)
    env = _clean_git_env(extra_path=harness_bin)
    env["INTERCHART_SCAN_CACHE"] = str(scan_cache)
    env["TMPDIR"] = str(tmp_path)

    result = _run(interchart_dir / "regenerate-and-deploy.sh", root, checkout, env=env)

    assert result.returncode == 3, f"{case_name}: expected exit 3, got {result.returncode}, stderr={result.stderr!r}"
    assert "REFUSING TO WRITE" in result.stderr
    if published_bytes_kind == "comment_spoofed":
        assert "scan collapsed: 244 nodes" in result.stderr
    assert _git(bare, "rev-parse", "refs/heads/main").stdout.strip() == before_bare_sha
    if published_bytes is not None:
        assert (
            _git(bare, "show", "refs/heads/main:public/interchart/embed/index.html").stdout.encode("utf-8")
            == published_bytes
        )
        assert (checkout / "public" / "interchart" / "embed" / "index.html").read_bytes() == published_bytes
    assert scan_cache.read_bytes() == before_cache

    worktrees = [
        line for line in _git(checkout, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ")
    ]
    assert len(worktrees) == 1, f"{case_name}: detached worktree leaked: {worktrees}"


def test_first_time_bootstrap_succeeds_only_when_baseline_unset_and_output_absent(interchart_dir, tmp_path):
    """R3 Finding #1: legitimate first-time bootstrap (no baseline env + nonexistent output) succeeds."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    out = tmp_path / "brand-new.html"
    scan_cache = tmp_path / "brand-new-scan.json"
    env = {k: v for k, v in os.environ.items() if k != "INTERCHART_BASELINE_HTML"}
    env["INTERCHART_SCAN_CACHE"] = str(scan_cache)

    result = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert result.returncode == 0, result.stderr
    assert "Generated:" in result.stdout
    assert out.exists() and scan_cache.exists()


def test_canonical_clavain_hub_emits_structural_edges(interchart_dir, tmp_path):
    """R3 Finding #3: exact canonical 'clavain' hub emits part-of and depends-on structural edges."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    proc = subprocess.run(
        ["node", str(interchart_dir / "scan.js"), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "missing-input:" not in proc.stderr
    scanned = json.loads(proc.stdout)
    edge_tuples = {(e["source"], e["target"], e["type"]) for e in scanned["edges"]}
    assert ("clavain", "sylveste", "part-of") in edge_tuples
    assert ("clavain", "intercore", "depends-on") in edge_tuples
    assert ("interdemo0", "clavain", "companion-of") in edge_tuples


def test_atomic_replacement_preserves_file_modes_and_creates_0644_new_files(interchart_dir, tmp_path):
    """R3 Finding #4: new files get 0644 (not 0600); existing 0644 and 0640 modes are preserved on update."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    out = tmp_path / "ecosystem.html"
    scan_cache = tmp_path / "scan.json"
    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}

    # 1. Brand-new files must be created 0644 (not mktemp's 0600).
    res_new = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert res_new.returncode == 0, res_new.stderr
    assert stat.S_IMODE(out.stat().st_mode) == 0o644
    assert stat.S_IMODE(scan_cache.stat().st_mode) == 0o644

    # 2. Updating existing 0644 files preserves 0644 on both output HTML and scan.json.
    p1 = root / "interverse" / "interdemo16"
    (p1 / ".claude-plugin").mkdir(parents=True)
    (p1 / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "interdemo16", "version": "0.1.0", "description": "Added plugin 16"}),
        encoding="utf-8",
    )
    res_644 = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert res_644.returncode == 0, res_644.stderr
    assert "Generated:" in res_644.stdout
    assert stat.S_IMODE(out.stat().st_mode) == 0o644
    assert stat.S_IMODE(scan_cache.stat().st_mode) == 0o644

    # 3. Updating existing custom 0640 files preserves 0640 on both output HTML and scan.json.
    out.chmod(0o640)
    scan_cache.chmod(0o640)
    p2 = root / "interverse" / "interdemo17"
    (p2 / ".claude-plugin").mkdir(parents=True)
    (p2 / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "interdemo17", "version": "0.1.0", "description": "Added plugin 17"}),
        encoding="utf-8",
    )
    res_640 = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert res_640.returncode == 0, res_640.stderr
    assert "Generated:" in res_640.stdout
    assert stat.S_IMODE(out.stat().st_mode) == 0o640
    assert stat.S_IMODE(scan_cache.stat().st_mode) == 0o640


def _build_r4_invalid_baseline(interchart_dir, kind):
    """Build R3→R4 regression payloads covering terminator, duplicate-key, and nodes-array bypasses."""
    real_244_json = (interchart_dir / "data" / "scan.json").read_text(encoding="utf-8").strip()
    if kind == "newline-and-continuation-244":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            f'  && {real_244_json};\n'
            '</script></body></html>\n'
        )
    if kind == "newline-or-continuation-244":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            f'  || {real_244_json};\n'
            '</script></body></html>\n'
        )
    if kind == "newline-nullish-continuation-244":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            f'  ?? {real_244_json};\n'
            '</script></body></html>\n'
        )
    if kind == "comma-continuation":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            '  , extra = 1;\n'
            '</script></body></html>\n'
        )
    if kind == "plus-continuation":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            '  + "";\n'
            '</script></body></html>\n'
        )
    if kind == "member-dot-continuation":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            '  .stats;\n'
            '</script></body></html>\n'
        )
    if kind == "bracket-continuation":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            '  ["stats"];\n'
            '</script></body></html>\n'
        )
    if kind == "call-paren-continuation":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            '  ();\n'
            '</script></body></html>\n'
        )
    if kind == "ternary-continuation":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]}\n'
            '  ? 1 : 2;\n'
            '</script></body></html>\n'
        )
    if kind == "cr-comment-continuation-244":
        return (
            '<html><body><script>\n'
            'const data = {"stats":{"nodes":1},"nodes":[{}]} // note\r'
            f'  && {real_244_json}\n;\n'
            '</script></body></html>\n'
        )
    if kind == "bare-newline-eof-244":
        return f'<html><body><script>const data = {real_244_json}\n</script></body></html>\n'
    if kind == "eof-without-semicolon-244":
        return f'<html><body><script>const data = {real_244_json}</script></body></html>\n'
    if kind == "bare-newline-next-stmt-244":
        return (
            f'<html><body><script>const data = {real_244_json}\n'
            'const TYPE_COLORS = {};\n</script></body></html>\n'
        )
    if kind == "dup-key-stats-nodes":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":244,"nodes":1},"nodes":[{}]};'
            '</script></body></html>\n'
        )
    if kind == "dup-key-unicode-escape-nodes":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":244,"\\u006eodes":1},"nodes":[{}]};'
            '</script></body></html>\n'
        )
    if kind == "dup-key-top-level-stats":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":244},"stats":{"nodes":1},"nodes":[{}]};'
            '</script></body></html>\n'
        )
    if kind == "dup-key-top-level-nodes":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":1},"nodes":[{"id":"a"},{"id":"b"}],"nodes":[{}]};'
            '</script></body></html>\n'
        )
    if kind == "dup-key-nested-node-obj":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":1},"nodes":[{"id":"a","id":"b"}]};'
            '</script></body></html>\n'
        )
    if kind == "missing-nodes-array":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":1}};'
            '</script></body></html>\n'
        )
    if kind == "non-array-nodes-object":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":1},"nodes":{}};'
            '</script></body></html>\n'
        )
    if kind == "non-array-nodes-null":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":1},"nodes":null};'
            '</script></body></html>\n'
        )
    if kind == "non-object-nodes-element":
        return (
            '<html><body><script>'
            'const data = {"stats":{"nodes":1},"nodes":[null]};'
            '</script></body></html>\n'
        )
    raise AssertionError(f"unknown R4 baseline kind: {kind}")


@pytest.mark.parametrize(
    "kind",
    [
        "newline-and-continuation-244",
        "newline-or-continuation-244",
        "newline-nullish-continuation-244",
        "comma-continuation",
        "plus-continuation",
        "member-dot-continuation",
        "bracket-continuation",
        "call-paren-continuation",
        "ternary-continuation",
        "cr-comment-continuation-244",
        "bare-newline-eof-244",
        "eof-without-semicolon-244",
        "bare-newline-next-stmt-244",
    ],
)
def test_r4_guard2_rejects_missing_semicolon_and_continuation_expressions(interchart_dir, tmp_path, kind):
    """R4 Finding #1 (R3 FAIL -> R4 PASS): require explicit ';' immediately after const data = { ... }."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    out = tmp_path / f"{kind}.html"
    out.write_text(_build_r4_invalid_baseline(interchart_dir, kind), encoding="utf-8")
    before_html = out.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 3, f"{kind}: expected exit 3, got {result.returncode}, stderr={result.stderr!r}"
    assert "REFUSING TO WRITE" in result.stderr
    assert 'explicit ";"' in result.stderr
    assert out.read_bytes() == before_html, f"{kind}: existing output HTML must be preserved byte-identically"
    assert scan_cache.read_bytes() == before_cache, f"{kind}: scan cache must be preserved byte-identically"


@pytest.mark.parametrize(
    "kind,expected_err",
    [
        ("dup-key-stats-nodes", 'duplicate JSON key "nodes"'),
        ("dup-key-unicode-escape-nodes", 'duplicate JSON key "nodes"'),
        ("dup-key-top-level-stats", 'duplicate JSON key "stats"'),
        ("dup-key-top-level-nodes", 'duplicate JSON key "nodes"'),
        ("dup-key-nested-node-obj", 'duplicate JSON key "id"'),
        ("missing-nodes-array", "missing required nodes array"),
        ("non-array-nodes-object", "missing required nodes array"),
        ("non-array-nodes-null", "missing required nodes array"),
        ("non-object-nodes-element", "nodes[0] must be a JSON object"),
    ],
)
def test_r4_guard2_rejects_duplicate_json_keys_and_missing_or_invalid_nodes(
    interchart_dir, tmp_path, kind, expected_err
):
    """R4 Finding #2 (R3 FAIL -> R4 PASS): reject duplicate JSON keys at any depth and require nodes array."""
    root = _make_populated_root(tmp_path, plugin_count=16)
    out = tmp_path / f"{kind}.html"
    out.write_text(_build_r4_invalid_baseline(interchart_dir, kind), encoding="utf-8")
    before_html = out.read_bytes()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}
    result = _run(interchart_dir / "generate.sh", root, out, env=env)

    assert result.returncode == 3, f"{kind}: expected exit 3, got {result.returncode}, stderr={result.stderr!r}"
    assert "REFUSING TO WRITE" in result.stderr
    assert expected_err in result.stderr
    assert out.read_bytes() == before_html, f"{kind}: existing output HTML must be preserved byte-identically"
    assert scan_cache.read_bytes() == before_cache, f"{kind}: scan cache must be preserved byte-identically"


@pytest.mark.parametrize(
    "kind,expected_err",
    [
        ("newline-and-continuation-244", 'explicit ";"'),
        ("bare-newline-eof-244", 'explicit ";"'),
        ("dup-key-stats-nodes", 'duplicate JSON key "nodes"'),
        ("dup-key-top-level-stats", 'duplicate JSON key "stats"'),
        ("dup-key-top-level-nodes", 'duplicate JSON key "nodes"'),
        ("missing-nodes-array", "missing required nodes array"),
        ("non-array-nodes-object", "missing required nodes array"),
    ],
)
def test_r4_regenerate_and_deploy_fails_closed_on_continuation_dup_keys_and_missing_nodes(
    interchart_dir, tmp_path, kind, expected_err
):
    """R4 Findings #1 & #2 (R3 FAIL -> R4 PASS): deploy wrapper exits 3 and preserves repo & cache."""
    canonical_url = "https://github.com/gensysven/gsvdotcom.git"
    root = _make_populated_root(tmp_path, plugin_count=16)
    published_bytes = _build_r4_invalid_baseline(interchart_dir, kind).encode("utf-8")

    bare, checkout = _init_gsvdotcom_fixture(tmp_path, published_bytes, canonical_url)
    before_bare_sha = _git(bare, "rev-parse", "refs/heads/main").stdout.strip()

    scan_cache = tmp_path / "scan.json"
    scan_cache.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = scan_cache.read_bytes()

    harness_bin = _make_git_fetch_push_harness(tmp_path, canonical_url, bare)
    env = _clean_git_env(extra_path=harness_bin)
    env["INTERCHART_SCAN_CACHE"] = str(scan_cache)
    env["TMPDIR"] = str(tmp_path)

    result = _run(interchart_dir / "regenerate-and-deploy.sh", root, checkout, env=env)

    assert result.returncode == 3, f"{kind}: expected exit 3, got {result.returncode}, stderr={result.stderr!r}"
    assert "REFUSING TO WRITE" in result.stderr
    assert expected_err in result.stderr
    assert _git(bare, "rev-parse", "refs/heads/main").stdout.strip() == before_bare_sha
    assert (
        _git(bare, "show", "refs/heads/main:public/interchart/embed/index.html").stdout.encode("utf-8")
        == published_bytes
    )
    assert (checkout / "public" / "interchart" / "embed" / "index.html").read_bytes() == published_bytes
    assert scan_cache.read_bytes() == before_cache

    worktrees = [
        line for line in _git(checkout, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ")
    ]
    assert len(worktrees) == 1, f"{kind}: detached worktree leaked: {worktrees}"


def test_r4_strict_parser_accepts_real_generated_html_and_detects_244_collapse(
    interchart_dir, repo_root, tmp_path
):
    """Real generate.sh output and checked-in 244-node diagram pass strict parsing and enforce Guard 2."""
    # 1. Template explicitly terminates const data with ';'
    tmpl = (interchart_dir / "templates" / "ecosystem.html").read_text(encoding="utf-8")
    assert "const data = /*DATA_PLACEHOLDER*/;" in tmpl

    # 2. Repeated generation on genuine generate.sh output passes strict parser cleanly.
    root = _make_populated_root(tmp_path, plugin_count=16)
    out = tmp_path / "ecosystem.html"
    scan_cache = tmp_path / "scan.json"
    env = {**os.environ, "INTERCHART_SCAN_CACHE": str(scan_cache)}

    first = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert first.returncode == 0, first.stderr
    assert "Generated:" in first.stdout

    second = _run(interchart_dir / "generate.sh", root, out, env=env)
    assert second.returncode == 0, second.stderr
    assert "Unchanged:" in second.stdout

    # 3. Genuine checked-in 244-node ecosystem.html parses cleanly and trips Guard 2 on a 40-node scan.
    genuine_244 = repo_root / "docs" / "diagrams" / "ecosystem.html"
    baseline_copy = tmp_path / "genuine-244.html"
    baseline_copy.write_bytes(genuine_244.read_bytes())
    before_html = baseline_copy.read_bytes()

    cache_244 = tmp_path / "scan-244.json"
    cache_244.write_bytes((interchart_dir / "data" / "scan.json").read_bytes())
    before_cache = cache_244.read_bytes()

    collapse = _run(
        interchart_dir / "generate.sh",
        root,
        baseline_copy,
        env={**os.environ, "INTERCHART_SCAN_CACHE": str(cache_244)},
    )
    assert collapse.returncode == 3, collapse.stderr
    assert "scan collapsed: 244 nodes" in collapse.stderr
    assert baseline_copy.read_bytes() == before_html
    assert cache_244.read_bytes() == before_cache

    # 4. Whitespace/comment before explicit ';' is still valid and enforces Guard 2 against 244 nodes.
    real_244_json = (interchart_dir / "data" / "scan.json").read_text(encoding="utf-8").strip()
    comment_semi = tmp_path / "comment-before-semicolon.html"
    comment_semi.write_text(
        f'<html><body><script>const data = {real_244_json} /* trailing comment */ ;</script></body></html>\n',
        encoding="utf-8",
    )
    before_comment_semi = comment_semi.read_bytes()
    collapse_comment = _run(
        interchart_dir / "generate.sh",
        root,
        comment_semi,
        env={**os.environ, "INTERCHART_SCAN_CACHE": str(cache_244)},
    )
    assert collapse_comment.returncode == 3, collapse_comment.stderr
    assert "scan collapsed: 244 nodes" in collapse_comment.stderr
    assert comment_semi.read_bytes() == before_comment_semi
    assert cache_244.read_bytes() == before_cache

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import interverse_inventory as inventory


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_plugin(
    root: Path,
    name: str,
    manifest: dict[str, object],
    *,
    skill_names: list[str] | None = None,
    command_names: list[str] | None = None,
    agent_names: list[str] | None = None,
) -> Path:
    plugin_root = root / "interverse" / name
    write_json(
        plugin_root / ".claude-plugin" / "plugin.json",
        {"name": name, "version": "1.0.0", **manifest},
    )
    for skill_name in skill_names or []:
        skill_dir = plugin_root / "skills" / skill_name
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(f"# {skill_name}\n", encoding="utf-8")
    for command_name in command_names or []:
        command_path = plugin_root / "commands" / f"{command_name}.md"
        command_path.parent.mkdir(parents=True, exist_ok=True)
        command_path.write_text(f"# {command_name}\n", encoding="utf-8")
    for agent_name in agent_names or []:
        agent_path = plugin_root / "agents" / f"{agent_name}.md"
        agent_path.parent.mkdir(parents=True, exist_ok=True)
        agent_path.write_text(f"# {agent_name}\n", encoding="utf-8")
    return plugin_root


def write_rig(root: Path, *sources: tuple[str, str]) -> Path:
    sections: dict[str, list[dict[str, str]]] = {
        "required": [],
        "recommended": [],
        "optional": [],
    }
    for tier, source in sources:
        sections[tier].append({"source": source, "description": f"{source} plugin"})
    path = root / "os" / "Clavain" / "agent-rig.json"
    write_json(path, {"plugins": sections})
    return path


def write_marketplace(root: Path, *names: str) -> Path:
    path = root / "core" / "marketplace" / ".claude-plugin" / "marketplace.json"
    write_json(
        path,
        {
            "name": "interagency-marketplace",
            "plugins": [
                {"name": name, "version": "1.0.0", "source": {"source": "url", "url": f"https://example.invalid/{name}.git"}}
                for name in names
            ],
        },
    )
    return path


def write_agency(root: Path, name: str, *, install_script: bool = True) -> Path:
    agency_root = root / "os" / name.title()
    write_json(agency_root / "schemas" / "agency-v1.json", {"type": "object"})
    write_json(
        agency_root / "agency.json",
        {
            "$schema": "./schemas/agency-v1.json",
            "schema_version": "interverse.agency/v1",
            "kind": "agency",
            "name": name,
            "display_name": name.title(),
            "description": f"{name} test agency",
            "version": "1.0.0",
            "layer": "L2",
            "class": "portfolio",
            "repository": f"https://example.invalid/{name}",
            "install": {
                "script": "scripts/install.sh",
                "check_args": ["--check"],
                "default_args": ["--no-enable"],
                "supported_os": ["linux", "darwin"],
            },
            "runtime": {
                "binary": name,
                "doctor_args": ["doctor", "--json"],
                "status_args": ["status", "--json"],
                "service_manager": "systemd-user",
                "service": f"{name}.service",
                "timer": f"{name}.timer",
            },
            "capabilities": ["portfolio.observe"],
            "authority": {
                "may": ["evidence.read"],
                "requires_approval": ["experiment.execute"],
                "never": ["git.push", "git.merge", "deployment.deploy", "release.publish"],
            },
            "contracts": [f"{name}.cycle/v1"],
        },
    )
    if install_script:
        script = agency_root / "scripts" / "install.sh"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    return agency_root


def test_inventory_lists_plugins_component_counts_and_presence(tmp_path: Path) -> None:
    write_plugin(
        tmp_path,
        "alpha",
        {
            "skills": ["./skills/review"],
            "commands": ["./commands/run.md"],
            "agents": ["./agents/auditor.md"],
            "mcpServers": {"alpha": {"type": "stdio", "command": "./bin/alpha"}},
        },
        skill_names=["review"],
        command_names=["run"],
        agent_names=["auditor"],
    )
    rig_path = write_rig(tmp_path, ("recommended", "alpha@interagency-marketplace"))
    marketplace_path = write_marketplace(tmp_path, "alpha")

    ledger = inventory.build_inventory(tmp_path, rig_path=rig_path, marketplace_path=marketplace_path)

    assert ledger["summary"]["plugin_count"] == 1
    assert ledger["summary"]["fail_count"] == 0
    alpha = ledger["plugins"][0]
    assert alpha["name"] == "alpha"
    assert alpha["rig"]["tier"] == "recommended"
    assert alpha["marketplace"]["present"] is True
    assert alpha["surface_types"] == ["skills", "commands", "agents", "mcpServers"]
    assert alpha["components"]["declared"] == {
        "skills": 1,
        "commands": 1,
        "agents": 1,
        "hooks": 0,
        "mcpServers": 1,
        "lspServers": 0,
    }
    assert alpha["components"]["disk"]["skills"] == 1
    assert alpha["components"]["disk"]["commands"] == 1
    assert alpha["components"]["disk"]["agents"] == 1
    assert alpha["drift"]["status"] == "ok"


def test_inventory_flags_missing_declared_paths_and_orphaned_rig_as_high_drift(tmp_path: Path) -> None:
    write_plugin(
        tmp_path,
        "beta",
        {
            "skills": ["./skills/present"],
            "commands": ["./commands/missing.md"],
        },
        skill_names=["present"],
    )
    rig_path = write_rig(
        tmp_path,
        ("recommended", "beta@interagency-marketplace"),
        ("optional", "ghost@interagency-marketplace"),
    )
    marketplace_path = write_marketplace(tmp_path, "beta")

    ledger = inventory.build_inventory(tmp_path, rig_path=rig_path, marketplace_path=marketplace_path)

    beta = next(plugin for plugin in ledger["plugins"] if plugin["name"] == "beta")
    assert ledger["summary"]["fail_count"] == 2
    assert beta["drift"]["status"] == "fail"
    assert any("commands/missing.md" in item["path"] for item in beta["drift"]["high"])
    assert ledger["orphaned"]["rig"] == [
        {
            "name": "ghost",
            "source": "ghost@interagency-marketplace",
            "tier": "optional",
            "severity": "high",
            "message": "agent-rig.json references a first-party plugin that is missing from interverse/",
        }
    ]


def test_unmarketed_local_plugin_warns_without_failing_check(tmp_path: Path) -> None:
    write_plugin(tmp_path, "gamma", {}, skill_names=["local"])
    rig_path = write_rig(tmp_path)
    marketplace_path = write_marketplace(tmp_path)

    ledger = inventory.build_inventory(tmp_path, rig_path=rig_path, marketplace_path=marketplace_path)

    gamma = ledger["plugins"][0]
    assert ledger["summary"]["fail_count"] == 0
    assert gamma["drift"]["status"] == "warn"
    assert gamma["marketplace"]["present"] is False
    assert any(item["code"] == "plugin_not_in_marketplace" for item in gamma["drift"]["warnings"])


def test_inventory_assigns_profile_taxonomy_and_install_packs(tmp_path: Path) -> None:
    write_plugin(
        tmp_path,
        "interphase",
        {"description": "Beads lifecycle and phase tracking", "skills": ["./skills/beads-workflow"]},
        skill_names=["beads-workflow"],
    )
    write_plugin(
        tmp_path,
        "interflux",
        {"description": "Multi-agent review engine", "skills": ["./skills/flux-drive"]},
        skill_names=["flux-drive"],
    )
    write_plugin(
        tmp_path,
        "intermcpdemo",
        {
            "description": "Cross-session semantic MCP service",
            "mcpServers": {"intermcpdemo": {"type": "stdio", "command": "intermcpdemo-mcp"}},
        },
    )
    rig_path = write_rig(
        tmp_path,
        ("recommended", "interphase@interagency-marketplace"),
        ("recommended", "interflux@interagency-marketplace"),
        ("optional", "intermcpdemo@interagency-marketplace"),
    )
    marketplace_path = write_marketplace(tmp_path, "interphase", "interflux", "intermcpdemo")

    ledger = inventory.build_inventory(tmp_path, rig_path=rig_path, marketplace_path=marketplace_path)

    plugins = {plugin["name"]: plugin for plugin in ledger["plugins"]}
    assert plugins["interphase"]["profile"] == {
        "primary": "core",
        "visibility": "default",
        "packs": ["core", "default"],
    }
    assert plugins["interflux"]["profile"] == {
        "primary": "review",
        "visibility": "optional",
        "packs": ["review"],
    }
    assert plugins["intermcpdemo"]["profile"] == {
        "primary": "mcp",
        "visibility": "optional",
        "packs": ["mcp"],
    }
    assert ledger["profiles"]["packs"]["default"] == ["interphase"]
    assert ledger["profiles"]["packs"]["review"] == ["interflux"]
    assert ledger["profiles"]["packs"]["mcp"] == ["intermcpdemo"]
    assert set(ledger["profiles"]["taxonomy"]) >= {"default", "core", "review", "mcp", "all"}


def test_inventory_lists_agencies_separately_from_plugins(tmp_path: Path) -> None:
    write_agency(tmp_path, "remontoire")
    rig_path = write_rig(tmp_path)
    marketplace_path = write_marketplace(tmp_path)

    ledger = inventory.build_inventory(tmp_path, rig_path=rig_path, marketplace_path=marketplace_path)

    assert ledger["summary"]["plugin_count"] == 0
    assert ledger["summary"]["agency_count"] == 1
    assert len(ledger["agencies"]) == 1
    agency = ledger["agencies"][0]
    assert agency["kind"] == "agency"
    assert agency["name"] == "remontoire"
    assert agency["path"].endswith("os/Remontoire")
    assert agency["install"]["script"] == "scripts/install.sh"
    assert agency["install"]["default_args"] == ["--no-enable"]
    assert agency["runtime"]["binary"] == "remontoire"
    assert agency["drift"]["status"] == "ok"


def test_inventory_fails_when_agency_installer_is_missing(tmp_path: Path) -> None:
    write_agency(tmp_path, "remontoire", install_script=False)
    rig_path = write_rig(tmp_path)
    marketplace_path = write_marketplace(tmp_path)

    ledger = inventory.build_inventory(tmp_path, rig_path=rig_path, marketplace_path=marketplace_path)

    assert ledger["summary"]["agency_count"] == 1
    assert ledger["summary"]["failing_agency_count"] == 1
    assert ledger["summary"]["high_drift_count"] == 1
    assert ledger["agencies"][0]["drift"]["high"][0]["code"] == "missing_agency_install_script"


def test_cli_json_check_returns_nonzero_only_for_high_drift(tmp_path: Path, capsys) -> None:
    write_plugin(tmp_path, "beta", {"commands": ["./commands/missing.md"]})
    rig_path = write_rig(tmp_path, ("recommended", "beta@interagency-marketplace"))
    marketplace_path = write_marketplace(tmp_path, "beta")

    exit_code = inventory.main(
        [
            "--root",
            str(tmp_path),
            "--rig",
            str(rig_path),
            "--marketplace",
            str(marketplace_path),
            "--json",
            "--check",
        ]
    )

    assert exit_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["fail_count"] == 1
    assert payload["summary"]["high_drift_count"] == 1


def test_check_rig_drift_wrapper_uses_case_sensitive_repo_rig_path(tmp_path: Path) -> None:
    write_plugin(tmp_path, "alpha", {}, skill_names=["review"])
    rig_path = write_rig(tmp_path, ("recommended", "alpha@interagency-marketplace"))
    marketplace_path = write_marketplace(tmp_path, "alpha")

    env = os.environ.copy()
    env.update(
        {
            "SYLVESTE_ROOT": str(tmp_path),
            "INTERVERSE_INVENTORY_RIG": str(rig_path),
            "INTERVERSE_INVENTORY_MARKETPLACE": str(marketplace_path),
        }
    )

    result = subprocess.run(
        [str(ROOT / "scripts" / "check-rig-drift.sh"), "--json"],
        check=False,
        env=env,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["rig"]["path"].endswith("os/Clavain/agent-rig.json")
    assert payload["summary"]["plugin_count"] == 1


def test_publish_path_runs_inventory_gate_before_version_updates() -> None:
    script = (ROOT / "scripts" / "interbump.sh").read_text(encoding="utf-8")

    assert "Interverse inventory drift gate" in script
    assert "check-rig-drift.sh" in script
    assert script.index("Interverse inventory drift gate") < script.index('phase "update-files"')


def test_profile_overrides_exclude_wave1_deprecated_plugins_and_keep_interject() -> None:
    wave1_deprecated = {
        "interfluence",
        "interscout",
        "intersense",
        "interseed",
        "interop",
        "interboxd",
        "intercache",
        "interchart",
        "interdeploy",
        "interform",
        "intername",
        "interslack",
        "intertrack",
        "interkasten",
        "intertree",
        "intership",
        "interfer",
    }
    assert not (wave1_deprecated & set(inventory.PROFILE_NAME_OVERRIDES))
    assert not (wave1_deprecated & set(inventory.DEFAULT_PROFILE_PLUGINS))
    assert inventory.WAVE1_RETIRED_PLUGINS == wave1_deprecated
    assert "interject" not in inventory.WAVE1_RETIRED_PLUGINS
    assert inventory.PROFILE_NAME_OVERRIDES["interject"] == "mcp"


def test_wave1_retired_plugins_excluded_from_all_packs_when_dirs_exist_and_interject_kept(tmp_path: Path) -> None:
    """Populated Wave 1 retired plugin dirs cannot return via fallback keywords or stale rig profiles."""
    retired_manifests: dict[str, dict[str, object]] = {
        "interboxd": {"description": "Runtime operator sandbox daemon", "keywords": ["runtime", "operator"]},
        "intercache": {
            "description": "Cross-session semantic cache",
            "mcpServers": {"intercache": {"type": "stdio", "command": "intercache-mcp"}},
        },
        "interchart": {"description": "Interactive ecosystem diagram plugin publishing tool", "keywords": ["plugin", "publishing"]},
        "interdeploy": {"description": "Deployment runtime orchestrator", "keywords": ["deploy", "runtime"]},
        "interfer": {"description": "Local model benchmark and telemetry inference", "keywords": ["benchmark", "telemetry"]},
        "interfluence": {"description": "Voice style documentation and profile learning", "keywords": ["profile", "documentation"]},
        "interform": {"description": "Distinctive UI/UX interface design system", "keywords": ["design", "ui", "interface"]},
        "interkasten": {"description": "Documentation and Notion artifact sync", "keywords": ["documentation", "artifact"]},
        "intername": {"description": "Creative project naming skill", "keywords": ["skill"]},
        "interop": {"description": "Operator runtime daemon", "keywords": ["operator", "runtime"]},
        "interscout": {"description": "Research and status diagnostic monitor", "keywords": ["research", "diagnostic"]},
        "interseed": {"description": "Plugin scaffolding and skill generator", "keywords": ["plugin", "skill"]},
        "intersense": {"description": "Domain search and review detector", "keywords": ["search", "review"]},
        "intership": {"description": "Spinner statusline visuals", "keywords": ["statusline", "visual"]},
        "interslack": {"description": "Slack messaging for operator workflows", "keywords": ["slack", "operator"]},
        "intertrack": {"description": "Observability metric and dashboard tracking", "keywords": ["metric", "dashboard"]},
        "intertree": {"description": "Documentation hierarchy map", "keywords": ["documentation", "map"]},
    }
    assert set(retired_manifests) == inventory.WAVE1_RETIRED_PLUGINS

    for name, manifest in retired_manifests.items():
        write_plugin(tmp_path, name, manifest, skill_names=["core"])

    write_plugin(
        tmp_path,
        "interject",
        {
            "description": "Ambient discovery and research engine",
            "mcpServers": {"interject": {"type": "stdio", "command": "interject-mcp"}},
        },
        skill_names=["discover"],
    )
    write_plugin(
        tmp_path,
        "interflux",
        {"description": "Multi-agent review engine", "skills": ["./skills/flux-drive"]},
        skill_names=["flux-drive"],
    )

    # Even if a stale agent-rig.json still mentions retired plugins in profiles,
    # inventory classification must keep them deprecated and out of all packs.
    rig_path = tmp_path / "os" / "Clavain" / "agent-rig.json"
    write_json(
        rig_path,
        {
            "plugins": {
                "required": [],
                "recommended": [
                    {"source": "interflux@interagency-marketplace", "description": "review"},
                    {"source": "interslack@interagency-marketplace", "description": "slack ops"},
                ],
                "optional": [
                    {"source": "interject@interagency-marketplace", "description": "ambient discovery"},
                    {"source": "interchart@interagency-marketplace", "description": "ecosystem diagram"},
                ],
                "profiles": {
                    "ops": ["interslack@interagency-marketplace"],
                    "plugin-dev": ["interchart@interagency-marketplace"],
                    "mcp": ["interject@interagency-marketplace"],
                },
            }
        },
    )
    marketplace_path = write_marketplace(tmp_path, "interflux", "interject")

    ledger = inventory.build_inventory(tmp_path, rig_path=rig_path, marketplace_path=marketplace_path)
    plugins = {plugin["name"]: plugin for plugin in ledger["plugins"]}

    for name in sorted(retired_manifests):
        assert plugins[name]["profile"] == {
            "primary": "deprecated",
            "visibility": "deprecated",
            "packs": [],
        }, f"{name} leaked out of deprecated classification: {plugins[name]['profile']}"

    for pack_name, members in ledger["profiles"]["packs"].items():
        leaked = sorted(inventory.WAVE1_RETIRED_PLUGINS & set(members))
        assert not leaked, f"pack '{pack_name}' still contains Wave 1 retired plugins: {leaked}"

    assert plugins["interject"]["profile"] == {
        "primary": "mcp",
        "visibility": "optional",
        "packs": ["mcp"],
    }
    assert "interject" in ledger["profiles"]["packs"]["mcp"]
    assert "interject" in ledger["profiles"]["packs"]["all"]
    assert "interflux" in ledger["profiles"]["packs"]["review"]
    assert "interflux" in ledger["profiles"]["packs"]["all"]

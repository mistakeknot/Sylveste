"""Regression coverage for relocated interchart templates and checked-in scan cache."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def interchart_dir():
    return Path(__file__).resolve().parents[1]


def test_scan_cache_tracks_intercheck_quality(interchart_dir):
    """Cached scan output should use the canonical intercheck quality skill id."""
    scan_path = interchart_dir / "data" / "scan.json"
    data = json.loads(scan_path.read_text(encoding="utf-8"))

    node_ids = {node["id"] for node in data["nodes"]}
    assert "intercheck:quality" in node_ids
    assert "intercheck:status" not in node_ids

    edge_targets = {edge["target"] for edge in data["edges"]}
    assert "intercheck:quality" in edge_targets
    assert "intercheck:status" not in edge_targets


def test_workflow_template_tracks_intercheck_quality(interchart_dir):
    """Workflow overlays should point at the canonical intercheck quality skill."""
    template_path = interchart_dir / "templates" / "ecosystem.html"
    template = template_path.read_text(encoding="utf-8")

    assert "intercheck:quality" in template
    assert "intercheck:status" not in template


def test_workflow_template_excludes_wave1_deprecated_overlays(interchart_dir):
    """Wave 1 deprecated plugins (interfluence, interkasten) are absent from overlays."""
    template = (interchart_dir / "templates" / "ecosystem.html").read_text(encoding="utf-8")

    assert "interfluence" not in template
    assert "interkasten" not in template

"""Figure tests for docs/wiki: every checked fact is compared with its source file."""
import json
import re
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
WIKI = ROOT / "docs" / "wiki" / "src"
ARCH = (ROOT / "agents" / "architecture.md").read_text()
PLUGINS = json.loads((ROOT / "ARCHITECTURE.json").read_text())


def page(rel):
    return (WIKI / rel).read_text()


def table(text, header):
    """Every row of the one markdown table that starts with this header.

    Markdown still renders an indented row, so indentation never hides one here.
    """
    lines = [line.strip() for line in text.splitlines()]
    starts = [i for i, line in enumerate(lines) if line.startswith(header)]
    assert len(starts) == 1, f"expected one table headed {header}"
    rows = []
    for line in lines[starts[0] + 2:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip().strip("*") for cell in line.strip("|").split("|")])
    return rows


def layout_rows(text):
    """(path, project, notes) for each module row of a markdown table."""
    return re.findall(r"^[ \t]*\| `([^`]+)` \| ([^|]*?) \| (.*) \|[ \t]*$", text, flags=re.M)


def plugin_rows(text):
    """(plugin, version, skills, commands, agents, servers) for each plugin row."""
    return re.findall(r"^[ \t]*\| ([^ |]+) \| ([^ |]+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|[ \t]*$", text, flags=re.M)


def layout_paths():
    return [r[0] for r in layout_rows(ARCH)]


def test_indented_rows_are_read():
    # Any number of leading spaces, a tab, or trailing spaces must not hide a row.
    for lead, tail in ((" ", ""), ("   ", ""), ("\t", ""), ("", "  ")):
        text = f"| Part | Components |\n|---|---|\n| A | a |\n{lead}| B | b |{tail}\n| C | c |\n\n| after | the table |"
        assert table(text, "| Part | Components |") == [["A", "a"], ["B", "b"], ["C", "c"]]
        assert layout_rows(f"{lead}| `x/` | X | note |{tail}") == [("x/", "X", "note")]
        assert plugin_rows(f"{lead}| x | 1.0.0 | 1 | 2 | 3 | 4 |{tail}") == [("x", "1.0.0", "1", "2", "3", "4")]


def test_part_names_and_layers_match_sources():
    glossary = re.search(r"\*\*Part\*\* \| One of the (\d+) parts of Sylveste: ([^.]+)\.", ARCH)
    count, names = int(glossary.group(1)), [n.strip() for n in glossary.group(2).split(",")]
    assert len(names) == count
    text = page("architecture/parts.md")
    assert f"Sylveste has {count} parts" in text
    # docs/architecture.md owns the components of each part. Whole tables are
    # compared, so an extra or repeated row fails too.
    doc = (ROOT / "docs" / "architecture.md").read_text()
    want = [r[:2] for r in table(doc, "| Part | Components |")]
    assert [r[0] for r in want] == names
    assert table(text, "| Part | Components |") == want
    # Layers: the glossary defines L1/L2/L3; Skaffen is "L2" in its own entry.
    layers = [("Intercore", "L1"), ("Clavain", "L2"), ("Interverse", "L2"), ("Skaffen", "L2"), ("Autarch", "L3"), ("Interspect", "cross-cutting")]
    assert "L1 (Kernel/Intercore)" in ARCH and "L2 (OS/Clavain + Drivers/Interverse)" in ARCH and "L3 (Apps/Autarch)" in ARCH
    assert re.search(r"Skaffen\*\* \| .*L2", ARCH) and "Cross-cutting (not a layer)" in ARCH
    assert [tuple(r[:2]) for r in table(text, "| Project | Layer |")] == layers


def test_layout_table_matches_architecture_doc():
    paths = layout_paths()
    assert paths, "no module paths found in agents/architecture.md"
    text = page("architecture/layout.md")
    assert f"lists {len(paths)} module paths" in text
    want = [r for r in layout_rows(ARCH) if r[0] != "interverse/"]
    got = [r for r in layout_rows(text) if r[0] != "interverse/"]
    assert got == want  # path, project and notes must all match
    assert [r[0] for r in layout_rows(text)] == paths
    assert dict((r[0], r[1]) for r in layout_rows(text))["interverse/"] == "Interverse"


def test_dependency_chains_match_architecture_doc():
    chain = ARCH.split("## Key Dependency Chains")[1].split("```")[1].strip("\n")
    lines = [l for l in chain.splitlines() if l.strip()]
    text = page("architecture/dependency-chains.md")
    assert f"records {len(lines)} key dependency chains" in text
    assert chain in text


def test_plugin_count_and_table_match_architecture_json():
    plugins = PLUGINS["plugins"]
    assert PLUGINS["plugin_count"] == len(plugins)
    for rel in ("plugins/README.md", "plugins/map.md"):
        assert f"{len(plugins)} " in page(rel)
    rows = plugin_rows(page("plugins/map.md"))
    want = [
        (k, v["version"], str(len(v["skills"])), str(len(v["commands"])), str(len(v["agents"])), str(len(v["mcp_servers"])))
        for k, v in plugins.items()
    ]
    assert sorted(rows) == sorted(want)  # lists, so a repeated plugin fails too


def test_summary_lists_every_page_and_all_exist():
    summary = (WIKI / "SUMMARY.md").read_text()
    linked = set(re.findall(r"\]\(([^)]+\.md)\)", summary))
    for rel in linked:
        assert (WIKI / rel).is_file(), f"SUMMARY.md links missing page {rel}"
    on_disk = {str(p.relative_to(WIKI)) for p in WIKI.rglob("*.md")} - {"SUMMARY.md"}
    assert on_disk == linked


BAD = [r"/home/", r"/Users/", r"\bq\d{3,4}\b", r"\.ts\.net", r"localhost", r"\b" + "zk" + r"lw\b", r"\.internal\b",
       r"\bclavain\.local\b", r"\bjawn" + r"verse\b", r"\bms" + r"q-\d+", r"\bauth\.[a-z]+\.com"]
ALLOWED_HOSTS = {"github.com", "rust-lang.github.io"}


def hygiene_violations(text):
    found = [f"matches {pat}" for pat in BAD if re.search(pat, text, flags=re.I)]
    for url in re.findall(r"(?:[a-z][a-z0-9+.-]*:)?//[^\s)>\]]+", text, flags=re.I):
        if urlparse(url if not url.startswith("//") else "https:" + url).hostname not in ALLOWED_HOSTS:
            found.append(f"links {url}")
    return found


def test_wiki_pages_follow_public_repo_hygiene():
    for p in WIKI.rglob("*.md"):
        assert not hygiene_violations(p.read_text()), f"{p.relative_to(WIKI)}: {hygiene_violations(p.read_text())}"


def test_hygiene_check_catches_bad_content():
    # Exercise the production scanner: a vacuous pattern list or URL check must fail here.
    host = "zk" + "lw"
    ruling = "ru" + "ling q" + "123"
    samples = ("see /home/x", ruling, "host " + host, "https://github.com.internal.example/x",
               "HTTPS://private.example/x", "[p](//private.example/x)", "ftp://private.example/x")
    for sample in samples:
        assert hygiene_violations(sample), sample
    assert not hygiene_violations("[ok](https://github.com/mistakeknot/Sylveste) and https://rust-lang.github.io/mdBook/")

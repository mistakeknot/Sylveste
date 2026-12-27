"""install.sh must work when piped from curl, and must report what really happened.

Every run gets a temporary HOME and stand-ins for git, go, claude and jq, so no
test touches a real installation or the network.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.sh"

GIT = """
echo "git $*" >> "$LOG"
[ "$1" = clone ] || exit 1
[ -z "$GIT_FAILS" ] || { echo "fatal: no network here" >&2; exit 128; }
for dir in "$@"; do :; done
mkdir -p "$dir"
"""

GO = """
case "$1" in
  version) [ "$GOTOOLCHAIN" = local ] || { echo "go: download go1.99: no network" >&2; exit 1; }
           echo "go version go${GO_VERSION:-1.25.3} linux/amd64"; exit 0 ;;
  env) [ "$PWD" = / ] || { echo "go: download go1.99: no network" >&2; exit 1; }
       echo "${GO_TOOLCHAIN:-auto}"; exit 0 ;;
esac
echo "go $*" >> "$LOG"
[ -z "$GO_FAILS" ] || { echo "main.go:1: undefined: thing" >&2; exit 1; }
while [ "$1" != -o ]; do shift; done
printf '#!/bin/sh\\necho "ic $* in $PWD" >> "$LOG"\\n%s\\n' "${IC_BODY:-exit 0}" > "$2"
chmod +x "$2"
"""

CLAUDE = """
echo "claude $*" >> "$LOG"
cat > /dev/null
case "$*" in
  "plugin uninstall "*|"plugin marketplace remove "*) [ -z "$CLAUDE_STUCK" ] || { echo "EACCES: permission denied"; exit 1; }
    touch "$HOME/.gone" ;;
  "plugin marketplace list") [ -e "$HOME/.gone" ] || echo "interagency-marketplace"; exit 0 ;;
  "plugin list") [ -z "$NO_LIST" ] || { echo "no list"; exit 1; }
    [ ! -e "$HOME/.gone" ] || exit 0 ;;
esac
case "$*" in
  "plugin marketplace add "*) [ -z "$MARKET_FAILS" ] || { echo "no marketplace"; exit 1; } ;;
  "plugin install "*) [ -z "$PLUGIN_PRESENT" ] || { echo "already installed"; exit 1; } ;;
  "plugin list") [ -n "$NOT_LISTED" ] || echo "clavain@interagency-marketplace" ;;
esac
exit 0
"""

JQ = "exit 0\n"


class Box:
    def __init__(self, tmp_path):
        self.home = tmp_path / "home"
        self.bin = tmp_path / "bin"
        self.work = tmp_path / "work"
        self.temp = tmp_path / "temp"
        self.log = tmp_path / "calls.log"
        for folder in (self.home, self.bin, self.work, self.temp):
            folder.mkdir()
        self.log.touch()
        for name, body in (("git", GIT), ("go", GO), ("claude", CLAUDE), ("jq", JQ)):
            self.stand_in(name, body)

    def stand_in(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def real(self, name):
        """Use the program of this machine instead of the stand-in."""
        (self.bin / name).unlink()
        assert shutil.which(name, path="/usr/bin:/bin"), f"these tests need {name}"

    def run(self, *args, script=INSTALLER, piped=True, answer="", **settings):
        env = {
            "HOME": str(self.home),
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "TMPDIR": str(self.temp),
            "LOG": str(self.log),
            **settings,
        }
        command = ["bash", "-s", "--", *args] if piped else ["bash", str(script), *args]
        done = subprocess.run(
            command,
            input=script.read_text() if piped else answer,
            cwd=self.work,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,  # no terminal to ask
            timeout=60,
        )
        return done.returncode, done.stdout

    def files(self):
        return {
            str(path): path.read_bytes() if path.is_file() else None
            for folder in (self.home, self.work, self.temp)
            for path in folder.rglob("*")
        }

    def calls(self):
        return self.log.read_text()


@pytest.fixture
def box(tmp_path):
    return Box(tmp_path)


@pytest.mark.parametrize("piped", [True, False])
def test_everything_installs(box, piped):
    companions(box, {"installed": ["a"], "already_present": [], "failed": [], "disabled": []})
    code, out = box.run(piped=piped)
    assert code == 0, out
    assert "Kernel (ic): installed" in out
    assert "Clavain plugin: installed" in out
    assert "Sylveste is installed." in out
    assert (box.home / ".local/bin/ic").exists()


def test_plugin_that_was_already_there(box):
    code, out = box.run(PLUGIN_PRESENT="1")
    assert code == 0, out
    assert "Clavain plugin: already there" in out


def test_without_claude_the_plugin_is_named_as_missing(box):
    (box.bin / "claude").unlink()
    code, out = box.run()
    assert code == 0, out
    assert "Installed without the Clavain plugin, which needs Claude Code." in out
    assert "Clavain plugin: not installed, because Claude Code was not found" in out
    assert "Sylveste is installed" not in out
    assert "/clavain:route" not in out


def test_other_parts_count_when_claude_is_missing(box, tmp_path):
    (box.bin / "claude").unlink()
    box.stand_in("gemini", "exit 0\n")
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / "install.sh").write_text(INSTALLER.read_text())
    plant(checkout)
    code, out = box.run(script=checkout / "install.sh", piped=False)
    assert code == 0, out
    assert "Gemini skills: installed" in out
    assert "Only the kernel" not in out
    assert "Installed without the Clavain plugin" in out


def test_nothing_installed_is_a_failure(box):
    (box.bin / "claude").unlink()
    code, out = box.run(GIT_FAILS="1")
    assert code == 1, out
    assert "Sylveste was not installed." in out
    assert "fatal: no network here" in out
    assert "installed successfully" not in out


def test_failed_kernel_build_still_installs_the_plugin(box):
    code, out = box.run(GO_FAILS="1")
    assert code == 1, out
    assert "Kernel (ic): failed, the build failed" in out
    assert "undefined: thing" in out
    assert "Clavain plugin: installed" in out
    assert "only partly installed" in out


def test_kernel_that_does_not_run_is_a_failure(box):
    code, out = box.run(IC_BODY="exit 1")
    assert code == 1, out
    assert "does not run" in out


def test_kernel_with_a_failing_health_check_is_named(box):
    code, out = box.run(IC_BODY='[ "$1" = version ]')
    assert code == 0, out
    assert "Kernel (ic): installed, but its health check failed" in out


def test_older_kernel_is_not_reported_as_new(box):
    assert box.run()[0] == 0
    code, out = box.run(GIT_FAILS="1")
    assert code == 1, out
    assert "the copy from an earlier install still runs" in out


def test_failed_marketplace_still_builds_the_kernel(box):
    code, out = box.run(MARKET_FAILS="1")
    assert code == 1, out
    assert "Clavain plugin: failed, the plugin marketplace could not be added" in out
    assert "Kernel (ic): installed" in out


def test_plugin_must_be_in_claudes_own_list(box):
    code, out = box.run(NOT_LISTED="1")
    assert code == 1, out
    assert "Clavain plugin: failed, it is missing from 'claude plugin list'" in out


OURS = "interagency-marketplace"


def marketplaces(box, text):
    box.real("jq")
    known = box.home / ".claude/plugins/known_marketplaces.json"
    known.parent.mkdir(parents=True)
    known.write_text(text if isinstance(text, str) else json.dumps(text))
    return known


def test_other_marketplaces_are_left_alone(box, tmp_path):
    local = tmp_path / "my-marketplace"
    local.mkdir()
    others = {
        "superpowers-marketplace": {"installLocation": "/gone/superpowers"},
        "every-marketplace": {"installLocation": str(local)},
        "mine": {"installLocation": str(local)},
    }
    known = marketplaces(box, {**others, OURS: {"installLocation": "/gone/ours"}})
    cloned = box.home / ".claude/plugins/marketplaces/superpowers-marketplace/file"
    cloned.parent.mkdir(parents=True)
    cloned.touch()
    code, out = box.run()
    assert code == 0, out
    after = json.loads(known.read_text())
    assert after.pop(OURS) == {
        "installLocation": str(box.home / ".claude/plugins/marketplaces" / OURS)
    }
    assert after == others
    assert cloned.exists()


def test_our_marketplace_from_a_local_folder_stays(box, tmp_path):
    known = marketplaces(box, {OURS: {"installLocation": str(tmp_path)}})
    before = known.read_text()
    assert box.run()[0] == 0
    assert known.read_text() == before


@pytest.mark.parametrize("text", ["{ not json", "", "[]", '"text"'])
def test_unreadable_marketplace_file_does_not_end_the_run(box, text):
    known = marketplaces(box, text)
    code, out = box.run()
    assert code == 0, out
    assert "Kernel (ic): installed" in out
    assert "Clavain plugin: installed" in out
    assert ("Could not read" in out) == (text != "")
    assert known.read_text() == text


def test_marketplace_file_that_cannot_be_replaced_does_not_end_the_run(box):
    known = marketplaces(box, {OURS: {"installLocation": "/gone/ours"}})
    before = known.read_text()
    box.stand_in("mv", "exit 1\n")
    code, out = box.run()
    assert code == 0, out
    assert "Could not fix the path" in out
    assert "Kernel (ic): installed" in out
    assert known.read_text() == before
    assert not known.with_name(known.name + ".tmp").exists()


def companions(box, report, code=0):
    """A Clavain in the plugin cache whose companion installer prints this report."""
    box.real("jq")
    rig = box.home / ".claude/plugins/cache" / OURS / "clavain/1.0.0"
    (rig / "scripts").mkdir(parents=True)
    names = [f"interflux@{OURS}", "context7@claude-plugins-official", f"interlock@{OURS}"]
    (rig / "agent-rig.json").write_text(
        json.dumps({"plugins": {"recommended": [{"source": name} for name in names]}})
    )
    (rig / "scripts/modpack-install.sh").write_text(f"echo '{json.dumps(report)}'\nexit {code}\n")


def test_linked_marketplace_file_stays_a_link(box, tmp_path):
    known = marketplaces(box, {OURS: {"installLocation": "/gone"}})
    target = known.rename(tmp_path / "settings.json")
    known.symlink_to(target)
    code, out = box.run()
    assert code == 0, out
    assert known.is_symlink() and "/gone" in target.read_text()
    assert "please correct it yourself" in out


LISTED = """Installed plugins:

  ❯ other@somewhere
    Status: ✘ disabled

  ❯ clavain@interagency-marketplace
    Version: 1.0.0
    Scope: user
    Status: {}

  ❯ last@somewhere
    Status: {}
"""


@pytest.mark.parametrize("ours, last, off", [("✘ disabled", "✔ enabled", True), ("✔ enabled", "✘ disabled", False)])
def test_clavain_that_is_turned_off_is_named(box, ours, last, off):
    companions(box, {})
    box.stand_in("claude", CLAUDE.replace('echo "clavain@interagency-marketplace"', f"echo '{LISTED.format(ours, last)}'"))
    code, out = box.run(PLUGIN_PRESENT="1")
    assert code == 0, out
    assert ("Clavain plugin: already there, but it is turned off" in out) == off
    assert ("claude plugin enable clavain@interagency-marketplace" in out) == off
    assert ("✓ Sylveste is installed.\n" in out) != off


def test_plugins_that_were_turned_off_are_named(box):
    companions(box, {"installed": ["a"], "already_present": [], "failed": [], "disabled": ["x@y"]})
    code, out = box.run()
    assert code == 0, out
    assert "Turned off, because they clash with Clavain: x@y" in out
    assert "claude plugin enable" in out
    assert "✓ Sylveste is installed.\n" in out


def test_failed_companions_are_not_a_full_success(box):
    companions(box, {"installed": [], "already_present": [], "failed": ["a"], "disabled": []})
    code, out = box.run()
    assert code == 0, out
    assert "Companion plugins: incomplete, 1 of them failed to install" in out
    assert "Sylveste is installed, except for the parts marked above." in out


def test_the_current_project_is_not_touched(box):
    """The kernel's database belongs in the home folder; Beads is asked about later."""
    box.stand_in("bd", 'echo "bd $*" >> "$LOG"\n')
    box.real("git")
    subprocess.run(["git", "init", "-q", str(box.work)], check=True)
    box.stand_in("git", GIT.replace("exit 1\n", 'exec /usr/bin/git "$@"\n', 1))
    code, out = box.run()
    assert code == 0, out
    calls = box.calls()
    assert "bd " not in calls
    assert f"ic init in {box.home}\n" in calls
    assert "Projects outside your home folder: run ic init in each" in out
    assert str(box.work) not in calls
    assert [path.name for path in box.work.iterdir()] == [".git"]


def checkout_of(box, name, origin):
    folder = box.home / ".codex" / name
    folder.parent.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    subprocess.run(["git", "-C", str(folder), "remote", "add", "origin", origin], check=True)
    link = box.home / ".agents/skills" / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(folder)
    return folder, link


def uninstall(box, tmp_path, **settings):
    script = tmp_path / "install.sh"
    script.write_text(INSTALLER.read_text())
    return box.run("--uninstall", script=script, piped=False, answer="y\n", **settings)


def test_uninstall_removes_only_what_is_ours(box, tmp_path):
    companions(box, {})
    box.real("git")
    url = "https://github.com/mistakeknot"
    ours = [
        checkout_of(box, "clavain", f"{url}/Clavain.git"),
        checkout_of(box, "interflux", f"{url}/interflux.git"),
        checkout_of(box, "tool-time", "git@github.com:mistakeknot/tool-time.git"),
    ]
    theirs = [
        checkout_of(box, "internal-tools", "https://github.com/someone/internal-tools.git"),
        checkout_of(box, "interview", "https://example.com/mistakeknot/interview.git"),
        checkout_of(box, "notes", "https://github.com/someone/notes.git"),
    ]
    databases = [folder / ".clavain/intercore.db" for folder in (box.home, box.work)]
    for database in databases:
        database.parent.mkdir()
        database.touch()

    code, out = uninstall(box, tmp_path)

    assert code == 0, out
    for folder, link in ours:
        assert not folder.exists() and not link.is_symlink(), out
    for folder, link in theirs:
        assert folder.exists() and link.is_symlink(), out
    saved = saved_folder(box)
    assert "None of our plugins are left in Claude Code" in out
    assert {path.name for path in saved.iterdir()} == {"clavain", "interflux", "tool-time", "intercore.db"}
    assert f"Moved, not deleted: {saved}." in out
    assert "Codex skill links removed: 3" in out
    assert f"Keeping {theirs[0][0]}" in out
    assert [database.exists() for database in databases] == [False, True]
    assert "Kernel data in .clavain/ directories of your projects" in out
    calls = box.calls()
    assert f"claude plugin uninstall interflux@{OURS}" in calls
    assert f"claude plugin uninstall interlock@{OURS}" in calls
    assert "context7" not in calls


def test_uninstall_without_git_keeps_the_checkouts(box, tmp_path):
    folder, link = checkout_of(box, "clavain", "https://github.com/mistakeknot/Clavain.git")
    box.stand_in("git", "exit 127\n")
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    assert folder.exists() and link.is_symlink()
    assert f"Keeping {folder}: without git its origin can't be checked" in out
    assert "Codex skill links removed: 0" in out


def saved_folder(box):
    (saved,) = box.home.glob("sylveste-removed-*")
    return saved


def git(folder, *args):
    command = ["git", "-C", str(folder), "-c", "user.name=x", "-c", "user.email=x@example.invalid"]
    return subprocess.run([*command, *args], check=True, capture_output=True, text=True).stdout


@pytest.mark.parametrize("work", ["unpushed", "branch", "detached", "stash", "ignored", "uncommitted"])
def test_uninstall_never_deletes_work_in_a_checkout(box, tmp_path, work):
    """`git status` is empty in most of these cases, so an unchanged look proves nothing."""
    box.real("git")
    folder, link = checkout_of(box, "clavain", "https://github.com/mistakeknot/Clavain.git")
    (folder / "file").write_text("1")
    (folder / ".gitignore").write_text("notes\n")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "first")
    branch = git(folder, "branch", "--show-current").strip()
    if work == "branch":
        git(folder, "checkout", "-qb", "mine")
    elif work == "detached":
        git(folder, "checkout", "-q", "--detach")
    (folder / ("notes" if work == "ignored" else "file")).write_text("my work")
    if work in ("unpushed", "branch", "detached"):
        git(folder, "commit", "-qam", "mine")
    if work == "branch":
        git(folder, "checkout", "-q", branch)
    if work == "stash":
        git(folder, "stash")

    code, out = uninstall(box, tmp_path)

    assert code == 0, out
    assert not folder.exists() and not link.is_symlink()
    saved = saved_folder(box) / "clavain"
    show = {"branch": ("show", "mine:file"), "stash": ("show", "stash@{0}:file"), "ignored": None, "uncommitted": None}
    command = show.get(work, ("show", "HEAD:file"))
    found = git(saved, *command) if command else (saved / ("notes" if work == "ignored" else "file")).read_text()
    assert found == "my work"


def test_uninstall_goes_on_when_the_skill_is_a_real_folder(box, tmp_path):
    box.real("git")
    (box.home / ".kimi-code").mkdir()
    own = box.home / ".agents/skills/clavain/SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("mine")
    cli = box.home / ".local/bin/clavain-cli"
    cli.parent.mkdir(parents=True)
    cli.symlink_to("/nowhere")
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    assert own.read_text() == "mine"
    assert not cli.is_symlink()
    assert "✓ Sylveste uninstalled." in out


def test_uninstall_names_what_it_could_not_remove(box, tmp_path):
    box.stand_in("mv", "exit 1\n")
    box.real("git")
    folder, link = checkout_of(box, "clavain", "https://github.com/mistakeknot/Clavain.git")
    cli = box.home / ".local/bin/clavain-cli"
    cli.parent.mkdir(parents=True)
    cli.symlink_to("/nowhere")
    code, out = uninstall(box, tmp_path)
    assert code == 1, out
    assert folder.exists() and link.is_symlink()
    assert not cli.is_symlink()
    assert f"Could not move {folder}, so it stays" in out
    assert "only partly uninstalled" in out and "✓ Sylveste uninstalled" not in out


def test_uninstall_moves_only_prompts_that_we_wrote(box, tmp_path):
    prompts = box.home / ".codex/prompts"
    prompts.mkdir(parents=True)
    ours = "Interverse prompt wrapper generated from companion command source."
    (prompts / "interflux:run.md").write_text(ours)
    edited = "Codex prompt wrapper generated from Clavain command source.\n\nmy own rules"
    (prompts / "clavain-work.md").write_text(edited)
    (prompts / "clavain-mine.md").write_text("my own prompt")
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    assert [path.name for path in prompts.iterdir()] == ["clavain-mine.md"]
    saved = saved_folder(box) / "codex-prompts"
    assert {path.name for path in saved.iterdir()} == {"interflux:run.md", "clavain-work.md"}
    assert (saved / "clavain-work.md").read_text() == edited
    assert f"Moved to {saved}: 2 Codex prompts" in out
    assert "our Codex prompts" in out[: out.index("Continue?")]


def test_uninstall_names_plugins_that_claude_could_not_remove(box, tmp_path):
    listed = f"other@somewhere\nclavain@{OURS}\ninterflux@{OURS}"
    box.stand_in("claude", CLAUDE.replace(f"clavain@{OURS}", listed))
    code, out = uninstall(box, tmp_path, CLAUDE_STUCK="1")
    assert code == 1, out
    assert f"Still in Claude Code: clavain@{OURS} interflux@{OURS} and the marketplace {OURS}\n" in out
    assert "EACCES: permission denied" in out
    assert "only partly uninstalled" in out and "None of our plugins" not in out


def test_uninstall_without_a_plugin_list_claims_nothing(box, tmp_path):
    code, out = uninstall(box, tmp_path, NO_LIST="1")
    assert code == 1, out
    assert "we can't tell whether our plugins are gone" in out
    assert "None of our plugins" not in out and "only partly uninstalled" in out


def test_uninstall_of_plugins_that_were_never_there_is_fine(box, tmp_path):
    (box.home / ".gone").touch()
    code, out = uninstall(box, tmp_path, CLAUDE_STUCK="1")
    assert code == 0, out
    assert "None of our plugins are left in Claude Code" in out and "EACCES" not in out


@pytest.mark.parametrize("plugin, code", [(f"clavain@{OURS}", 1), ("other@somewhere", 0)])
def test_uninstall_without_claude_code_names_plugins_that_stay(box, tmp_path, plugin, code):
    (box.bin / "claude").unlink()
    installed = box.home / ".claude/plugins/installed_plugins.json"
    installed.parent.mkdir(parents=True)
    installed.write_text(json.dumps({"plugins": {plugin: []}}))
    done, out = uninstall(box, tmp_path)
    assert done == code, out
    assert ("the claude command that removes them wasn't found" in out) == bool(code)


CODEX_FILES = {
    "hooks.json": '{"command": "bash \'%s/hooks/context-gateway.sh\'"}\n',
    "config.toml": "# BEGIN CLAVAIN MCP SERVERS\n# END CLAVAIN MCP SERVERS\n",
    "AGENTS.md": "<!-- BEGIN CLAVAIN CODEX TOOL MAP -->\n%s/docs\n",
}
CLEANER = """
echo "cleaner $* in $PWD skills=$AGENTS_SKILLS_DIR prompts=$CODEX_PROMPTS_DIR" >> "$LOG"
[ -d "$HOME/.codex/clavain" ] || echo "cleaner came too late" >> "$LOG"
%s
for file in hooks.json config.toml AGENTS.md; do echo mine > "$HOME/.codex/$file"; done
"""


def codex_with_entries(box, cleaner=CLEANER % ""):
    folder, link = checkout_of(box, "clavain", "https://github.com/mistakeknot/Clavain.git")
    (folder / "scripts").mkdir()
    (folder / "scripts/install-codex.sh").write_text(cleaner)
    for name, text in CODEX_FILES.items():
        (box.home / ".codex" / name).write_text(text.replace("%s", str(folder)))
    return folder, link


def test_uninstall_cleans_the_settings_of_codex_first(box, tmp_path):
    box.real("git")
    folder, link = codex_with_entries(box)
    prompt = box.home / ".codex/prompts/clavain-mine.md"
    prompt.parent.mkdir()
    prompt.write_text("mine")
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    assert not folder.exists() and not link.is_symlink()
    assert [(box.home / ".codex" / name).read_text() for name in CODEX_FILES] == ["mine\n"] * 3
    calls = box.calls()
    assert f"cleaner uninstall --source {folder} in" in calls and "too late" not in calls
    # That script would delete these two whoever made them, so it gets other folders.
    assert "skills=/" in calls and f"skills={box.home}/.agents" not in calls
    assert "prompts=/" in calls and f"prompts={box.home}/.codex" not in calls


@pytest.mark.parametrize("cleaner", [CLEANER % 'echo "requires Python 3.11" >&2; exit 1', "exit 0\n", None])
def test_uninstall_keeps_what_codex_still_uses(box, tmp_path, cleaner):
    box.real("git")
    folder, link = codex_with_entries(box, cleaner or "")
    if cleaner is None:
        (folder / "scripts/install-codex.sh").unlink()
    code, out = uninstall(box, tmp_path)
    assert code == 1, out
    assert folder.exists() and link.is_symlink()
    assert f"Keeping {folder}, because Codex still uses it" in out
    names = " ".join(str(box.home / ".codex" / name) for name in CODEX_FILES)
    assert f"Clavain's entries are still in: {names}\n" in out
    assert ("requires Python 3.11" in out) == ("3.11" in (cleaner or ""))
    assert "only partly uninstalled" in out


@pytest.mark.parametrize("name", list(CODEX_FILES))
def test_uninstall_names_the_codex_file_that_still_has_our_entries(box, tmp_path, name):
    (box.home / ".codex").mkdir()
    (box.home / ".codex" / name).write_text(CODEX_FILES[name].replace("%s", "/code/Clavain"))
    code, out = uninstall(box, tmp_path)
    assert code == 1, out
    assert f"Clavain's entries are still in: {box.home}/.codex/{name}\n" in out


def test_uninstall_does_not_run_a_script_of_someone_else(box, tmp_path):
    box.real("git")
    folder, _ = codex_with_entries(box)
    subprocess.run(["git", "-C", str(folder), "remote", "set-url", "origin", "https://github.com/x/Clavain.git"], check=True)
    code, out = uninstall(box, tmp_path)
    assert code == 1, out
    assert folder.exists() and "cleaner" not in box.calls()


def test_uninstall_uses_the_checkout_that_it_is_in(box, tmp_path):
    codex = box.home / ".codex"
    codex.mkdir()
    (codex / "AGENTS.md").write_text(CODEX_FILES["AGENTS.md"])
    scripts = tmp_path / "os/Clavain/scripts"
    scripts.mkdir(parents=True)
    (scripts / "install-codex-interverse.sh").touch()
    (scripts / "install-codex.sh").write_text(CLEANER % "")
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    assert f"cleaner uninstall --source {tmp_path}/os/Clavain in" in box.calls()


@pytest.mark.parametrize("inside", [False, True])
def test_uninstall_keeps_git_worktrees_working(box, tmp_path, inside):
    box.real("git")
    folder, _ = checkout_of(box, "clavain", "https://github.com/mistakeknot/Clavain.git")
    (folder / "file").write_text("1")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "first")
    tree = folder / "trees/wt" if inside else box.home / "wt"
    git(folder, "worktree", "add", "-qb", "mine", str(tree))
    gone = box.home / "gone"
    git(folder, "worktree", "add", "-qb", "gone", str(gone))
    shutil.rmtree(gone)
    (tree / "file").write_text("my work")
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    saved = saved_folder(box) / "clavain"
    tree = saved / "trees/wt" if inside else tree
    assert git(tree, "status", "--short") == " M file\n"
    assert str(tree) in git(saved, "worktree", "list")
    assert f"1 git worktrees of {folder} now use {saved}: keep that folder" in out


def test_uninstall_moves_a_link_and_not_what_it_points_to(box, tmp_path):
    box.real("git")
    folder, _ = checkout_of(box, "clavain", "https://github.com/mistakeknot/Clavain.git")
    target = box.home / "code"
    folder.rename(target)
    folder.symlink_to(target)
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    assert (target / ".git").is_dir() and not folder.is_symlink()


@pytest.mark.parametrize("text, code", [("# BEGIN CLAVAIN KIMI HOOKS\n", 1), ("model = 'x'\n", 0)])
def test_uninstall_mentions_kimi_only_when_our_blocks_are_there(box, tmp_path, text, code):
    config = box.home / ".kimi-code/config.toml"
    config.parent.mkdir()
    config.write_text(text)
    done, out = uninstall(box, tmp_path)
    assert done == code, out
    assert ("Our blocks in ~/.kimi-code stay" in out) == bool(code)


def test_uninstall_says_first_what_happens_to_the_database(box, tmp_path):
    database = box.home / ".clavain/intercore.db"
    database.parent.mkdir()
    database.write_text("data")
    (box.home / ".local/share/Sylveste").mkdir(parents=True)
    code, out = uninstall(box, tmp_path)
    assert code == 0, out
    assert "~/.clavain/intercore.db" in out[: out.index("Continue?")]
    assert (saved_folder(box) / "intercore.db").read_text() == "data"
    assert "~/.local/share/Sylveste" in out[out.index("Remaining") :]


PLANTED = [
    "core/intercore/cmd/ic/main.go",
    "os/Zaka/cmd/zaka/main.go",
    "os/Alwe/cmd/alwe/main.go",
    "os/Clavain/scripts/install-codex-interverse.sh",
    "os/Clavain/scripts/install-kimi.sh",
    "scripts/install-gemini-interverse.sh",
]


def plant(folder):
    for name in PLANTED:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'echo "ran {name}" >> "$LOG"\n')


@pytest.mark.parametrize("piped", [True, False])
@pytest.mark.parametrize("place", ["here", "parent"])
@pytest.mark.parametrize("args", [[], ["--uninstall"]])
def test_nothing_from_the_current_directory_is_run_or_built(box, tmp_path, piped, place, args):
    """Someone may run the one-line install inside a project they don't trust."""
    for name in ("codex", "gemini", "kimi"):
        box.stand_in(name, "exit 0\n")
    (box.home / ".kimi-code").mkdir()
    plant(box.work if place == "here" else tmp_path)
    alone = tmp_path / "download" / "install.sh"
    alone.parent.mkdir()
    alone.write_text(INSTALLER.read_text())
    code, out = box.run(*args, script=alone, piped=piped, answer="y\n")
    calls = box.calls()
    assert "ran " not in calls, calls
    assert "zaka" not in calls and "alwe" not in calls, calls
    if not args:
        assert "clone --depth=1 https://github.com/mistakeknot/intercore.git" in calls, out


def test_sources_next_to_the_script_are_used(box, tmp_path):
    for name in ("codex", "gemini", "kimi"):
        box.stand_in(name, "exit 0\n")
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / "install.sh").write_text(INSTALLER.read_text())
    plant(checkout)
    code, out = box.run(script=checkout / "install.sh", piped=False)
    calls = box.calls()
    assert code == 0, out
    assert "git clone" not in calls
    for name in PLANTED[3:]:
        assert f"ran {name}" in calls
    for name in ("intercore", "Zaka", "Alwe"):
        assert f"{name} -mod=readonly" in calls


def test_failed_codex_download_is_reported(box):
    box.stand_in("codex", "exit 0\n")
    code, out = box.run()
    assert code == 1, out
    assert "Codex skills: failed" in out
    assert "Kernel (ic): installed" in out


@pytest.mark.parametrize("piped", [True, False])
def test_dry_run_changes_nothing_and_claims_nothing(box, piped):
    for name in ("codex", "gemini", "kimi", "bd"):
        box.stand_in(name, f'echo "{name} $*" >> "$LOG"\n')
    known = box.home / ".claude/plugins/known_marketplaces.json"
    known.parent.mkdir(parents=True)
    known.write_text(json.dumps({OURS: {"installLocation": "/old/home"}}))
    box.real("jq")
    before = box.files()
    code, out = box.run("--dry-run", piped=piped)
    assert code == 0, out
    assert box.files() == before
    assert box.calls() == ""
    assert "Would fix the path of interagency-marketplace" in out
    assert "This was a preview. Nothing was changed." in out
    assert "installed" not in out.lower().replace("would install", "")
    assert "Next steps" not in out


def test_help(box):
    code, out = box.run("--help")
    assert code == 0
    assert "Usage:" in out and "Go 1.25+" in out


def test_uninstall_preview(box):
    assert box.run()[0] == 0
    before = box.files()
    code, out = box.run("--uninstall", "--dry-run")
    assert code == 0, out
    assert box.files() == before
    assert "removed" not in out.replace("not removed automatically", "")
    assert "uninstalled" not in out
    assert "This was a preview. Nothing was changed." in out


def test_piped_uninstall_without_a_terminal_changes_nothing(box):
    assert box.run()[0] == 0
    before = box.files()
    code, out = box.run("--uninstall")
    assert code == 0, out
    assert "Aborted." in out
    assert box.files() == before


@pytest.mark.parametrize(
    "version, toolchain, code",
    [
        ("1.25.0", "local", 0),
        ("1.24.1", "auto", 0),
        ("1.22.5", "local", 1),
        ("1.20.9", "auto", 1),
        ("2.0", "local", 0),
    ],
)
def test_go_version(box, version, toolchain, code):
    got, out = box.run(GO_VERSION=version, GO_TOOLCHAIN=toolchain)
    assert got == code, out


def test_go_version_forced_by_the_environment(box):
    assert box.run(GO_VERSION="1.24.1", GOTOOLCHAIN="local")[0] == 1
    assert box.run(GO_VERSION="1.24.1", GOTOOLCHAIN="go1.25.3")[0] == 0


def test_broken_go_is_named(box):
    box.stand_in("go", "exit 127\n")
    code, out = box.run()
    assert code == 1
    assert "'go version' doesn't work" in out


def test_cut_off_download_does_nothing(box, tmp_path):
    whole = INSTALLER.read_text()
    part = tmp_path / "part.sh"
    part.write_text(whole[: whole.index("# --- Result ---")])
    code, _ = box.run(script=part)
    assert code != 0
    assert box.calls() == ""


def test_agency_needs_a_checkout_when_piped(box):
    code, out = box.run("--agency=alpha")
    assert code == 1
    assert "needs a Sylveste checkout" in out


def test_both_copies_of_the_helpers_are_the_same():
    start = "# --- Colors (TTY-aware) ---"
    library = (ROOT / "lib/installer-common.sh").read_text()
    installer = INSTALLER.read_text()
    copy = installer[installer.index(start) : installer.index("# --- End of shared helpers ---")]
    assert copy.strip() == library[library.index(start) :].strip()

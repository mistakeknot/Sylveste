"""install.sh must work when piped from curl, must report what really happened, and must
leave alone what it finds outside its own folder.

Every run gets a temporary HOME and stand-ins for git, go, claude and jq, so no
test touches a real installation or the network.
"""

import fcntl
import json
import os
import re
import shutil
import struct
import subprocess
import termios
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.sh"

GIT = """
echo "git $*${GIT_DIR:+ in GIT_DIR=$GIT_DIR}" >> "$LOG"
[ -z "$GIT_FAILS" ] || { echo "fatal: no network here" >&2; exit 128; }
[ "$1" = clone ] || exit 0
name=$(basename "$2" .git)
mkdir -p "$3"
[ ! -d "$REPOS/$name" ] || cp -R "$REPOS/$name/." "$3"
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
mkdir -p "$(dirname "$2")"
printf '#!/bin/sh\\necho "ic $* in $PWD" >> "$LOG"\\n%s\\n' "${IC_BODY:-exit 0}" > "$2"
chmod +x "$2"
"""

CLAUDE = """
echo "claude $*" >> "$LOG"
cat > /dev/null
case "$*" in
  "plugin marketplace list --json")
    [ -z "$OLD_CLAUDE" ] || { echo "unknown option --json" >&2; exit 1; }
    echo "${OFFICIAL_LIST:-[]}" ;;
  "plugin marketplace add anthropics/claude-plugins-official")
    [ -z "$OFFICIAL_FAILS" ] || { echo "download failed"; exit 1; }
    touch "$HOME/.official" ;;
  "plugin marketplace add "*) [ -z "$MARKET_FAILS" ] || { echo "no marketplace"; exit 1; } ;;
  "plugin install "*) [ -z "$PLUGIN_PRESENT" ] || { echo "already installed"; exit 1; } ;;
  "plugin uninstall "*|"plugin marketplace remove "*)
    [ -z "$CLAUDE_STUCK" ] || { echo "EACCES: permission denied"; exit 1; }
    for last in "$@"; do :; done
    touch "$HOME/.gone-$last" ;;
  "plugin marketplace list") [ -e "$HOME/.gone-interagency-marketplace" ] || echo "interagency-marketplace" ;;
  "plugin list")
    [ -z "$NO_LIST" ] || { echo "no list"; echo "clavain@interagency-marketplace: broken" >&2; exit 1; }
    echo "other@somewhere"
    for name in clavain interflux; do
      [ -n "$NOT_LISTED" ] || [ -e "$HOME/.gone-$name@interagency-marketplace" ] || echo "$name@interagency-marketplace"
    done ;;
esac
exit 0
"""

# What the real one (0.180) does: without -m its list can hang, a removed marketplace hides plugins
# that the settings still name, and adding a plugin again turns it on.
CODEX = """
echo "codex $*" >> "$LOG"
cat > /dev/null
case " $CODEX_FAILS " in *" $2 "*|*" $2-$3 "*) echo "codex: no $2 $3" >&2; exit 1 ;; esac
config="${CODEX_HOME:-$HOME/.codex}/config.toml"
plugin="${3:-none}"
case "$*" in
  "plugin marketplace add mistakeknot/interagency-marketplace") touch "$STATE/market" ;;
  "plugin marketplace upgrade interagency-marketplace") [ -e "$STATE/market" ] ;;
  "plugin marketplace remove interagency-marketplace") rm "${STATE:?}/market" ;;
  "plugin marketplace list") echo "MARKETPLACE  ROOT"; [ ! -e "$STATE/market" ] || echo "interagency-marketplace  /x" ;;
  "plugin add "*) [ -n "$CODEX_LOSES" ] || echo true > "$STATE/$plugin" ;;
  "plugin remove "*)
    rm -f "${STATE:?}/${plugin:?}"
    [ ! -e "$config" ] || { grep -v "^.plugins.*$plugin" "$config" > "$STATE/new"; cat "$STATE/new" > "$config"; } ;;
  "plugin list -m interagency-marketplace --json")
    echo '{"installed": ['
    comma=""
    for path in "$STATE"/*@*; do
      [ -e "$path" ] && [ -e "$STATE/market" ] || continue
      echo "$comma{\\"pluginId\\": \\"$(basename "$path")\\", \\"enabled\\": $(cat "$path")}"
      comma=,
    done
    echo '], "available": []}' ;;
  *) echo "WRONG codex $*" >> "$LOG"; exit 2 ;;
esac
"""

JQ = "exit 0\n"


class Box:
    def __init__(self, tmp_path):
        self.home = tmp_path / "home"
        self.bin = tmp_path / "bin"
        self.work = tmp_path / "work"
        self.temp = tmp_path / "temp"
        self.log = tmp_path / "calls.log"
        self.repos = tmp_path / "repos"  # what the stand-in for git downloads
        self.state = tmp_path / "codex-state"  # the plugins of the stand-in for codex
        for folder in (self.home, self.bin, self.work, self.temp, self.repos, self.state):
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
            "GIT_ALLOW_PROTOCOL": "file",  # the real git must not reach the network
            "TMPDIR": str(self.temp),
            "LOG": str(self.log),
            "REPOS": str(self.repos),
            "STATE": str(self.state),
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

    def program(self, repo, name, body='echo "ran $0 $* in $PWD" >> "$LOG"\n'):
        """Put a script in a repository that can be downloaded."""
        path = self.repos / repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)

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
    assert "Installed without the Clavain plugin, which needs Claude Code or Codex." in out
    assert "Clavain plugin: not installed, because Claude Code was not found" in out
    assert "Sylveste is installed" not in out
    assert "/clavain:route" not in out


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


def companions(box, report, code=0):
    """A Clavain in the plugin cache whose companion installer prints this report."""
    if (box.bin / "jq").exists():
        box.real("jq")
    rig = box.home / ".claude/plugins/cache" / OURS / "clavain/1.0.0"
    (rig / "scripts").mkdir(parents=True)
    names = [f"interflux@{OURS}", "context7@claude-plugins-official", f"interlock@{OURS}"]
    (rig / "agent-rig.json").write_text(
        json.dumps({"plugins": {"recommended": [{"source": name} for name in names]}})
    )
    (rig / "scripts/modpack-install.sh").write_text(f"echo '{json.dumps(report)}'\nexit {code}\n")
    return rig


OFFICIAL = "anthropics/claude-plugins-official"


def test_official_marketplace_before_companions(box):
    rig = companions(box, {})
    (rig / "scripts/modpack-install.sh").write_text("""
if [ -f "$HOME/.official" ]; then
    echo '{"failed":[]}'
else
    echo '{"failed":["context7@claude-plugins-official","explanatory-output-style@claude-plugins-official"]}'
fi
""")
    code, out = box.run()
    assert code == 0, out
    assert box.calls().count(f"claude plugin marketplace add {OFFICIAL}\n") == 1
    code, out = uninstall(box)
    assert code == 0 and "claude-plugins-official" in out
    assert "remove claude-plugins-official" not in box.calls()


@pytest.mark.parametrize("source", [
    {"source": "github", "repo": "Anthropics/claude-plugins-official"},
    {"source": "git", "url": f"git@github.com:{OFFICIAL}"},
])
def test_official_marketplace_already_present(box, source):
    companions(box, {"installed": ["interflux", "interlock"], "failed": []})
    listed = json.dumps([{"name": "claude-plugins-official", **source}])
    code, out = box.run(OFFICIAL_LIST=listed)
    assert code == 0 and "Installed 2 new plugins" in out, out
    assert f"marketplace add {OFFICIAL}" not in box.calls()


@pytest.mark.parametrize("settings", [{"OLD_CLAUDE": "1"}, {"OFFICIAL_LIST": "invalid"}, {"OFFICIAL_FAILS": "1"}])
def test_official_marketplace_problem_still_installs_other_companions(box, settings):
    failed = ["context7@claude-plugins-official"] if "OFFICIAL_FAILS" in settings else []
    companions(box, {"installed": ["interflux", "interlock"], "failed": failed})
    code, out = box.run(**settings)
    assert "Installed 2 new plugins" in out, out
    assert box.calls().count(f"marketplace add {OFFICIAL}\n") == 1
    assert "unknown option" not in out and "download failed" not in out and "parse error" not in out
    assert code == int(bool(failed)), out
    assert (f"Could not add {OFFICIAL}" in out) == bool(failed)
    assert ("Failed: context7@claude-plugins-official" in out) == bool(failed)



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
    companions(box, {"failed": []})
    box.stand_in("claude", CLAUDE.replace('echo "other@somewhere"', f"echo '{LISTED.format(ours, last)}'; exit"))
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
    assert code == 1, out
    assert "Companion plugins: incomplete, 1 of them failed to install" in out
    assert "Sylveste is only partly installed." in out


def test_plugin_list_that_fails_proves_nothing(box):
    code, out = box.run(NO_LIST="1")
    assert code == 1, out
    assert "Clavain plugin: failed, 'claude plugin list' failed, so we can't tell whether it is there" in out
    assert "Kernel (ic): installed" in out


def test_plugin_named_only_in_an_error_message_is_not_listed(box):
    box.stand_in("claude", CLAUDE.replace('echo "other@somewhere"', 'echo "can\'t load clavain@interagency-marketplace" >&2; exit'))
    code, out = box.run()
    assert code == 1, out
    assert "Clavain plugin: failed, it is missing from 'claude plugin list'" in out



@pytest.mark.parametrize("report, status", [({"failed": []}, 3), ({}, 0), ("text", 0)])
def test_companion_installer_that_failed_or_said_nothing_is_a_failure(box, report, status):
    companions(box, report, status)
    code, out = box.run()
    assert code == 1, out
    assert "Companion plugins: incomplete" in out
    assert "only partly installed" in out


def test_dry_run_does_not_start_the_companion_installer(box):
    companions(box, {})
    rig = box.home / ".claude/plugins/cache" / OURS / "clavain/1.0.0"
    (rig / "scripts/modpack-install.sh").write_text('echo "companion installer ran" >> "$LOG"\n')
    (rig / "agent-rig.json").write_text(json.dumps({"plugins": {"hard_conflicts": [{"source": "x@y"}]}}))
    before = box.files()
    code, out = box.run("--dry-run")
    assert code == 0, out
    assert box.files() == before and box.calls() == ""
    assert "official plugins" in out and "x@y" in out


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


def test_help(box):
    code, out = box.run("--help")
    assert code == 0
    assert "Usage:" in out and "Go 1.25+" in out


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


@pytest.mark.parametrize(
    "version, toolchain, code",
    [
        ("1.25.3", "go1.24.1", 1),
        ("1.25.3", "go1.24.1+path", 1),
        ("1.25.3", "go1.24.1+auto", 0),
        ("1.25.3", "path", 0),
        ("1.24.1", "go1.23.0", 1),
        ("1.24.1", "path", 1),
        ("1.24.1", "go1.30.2", 0),
        ("1.20.9", "go1.25.3", 1),
    ],
)
@pytest.mark.parametrize("place", ["setting", "environment"])
def test_go_setting_that_selects_another_version(box, version, toolchain, code, place):
    names = {"setting": "GO_TOOLCHAIN", "environment": "GOTOOLCHAIN"}
    got, out = box.run(GO_VERSION=version, **{names[place]: toolchain})
    assert got == code, out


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


# --- Its own folder, and nothing else ---


def own(box):
    return box.home / ".local/share/sylveste-installer"


GEMINI = "scripts/install-gemini-interverse.sh"
OLD_CODEX = "scripts/install-codex-interverse.sh"


def has_codex(box):
    if (box.bin / "jq").exists():
        box.real("jq")
    box.stand_in("codex", CODEX)


def everything(box):
    """All the hosts are there, and all our repositories can be downloaded."""
    for name in ("gemini", "kimi"):
        box.stand_in(name, f'echo "{name} $*" >> "$LOG"\n')
    has_codex(box)
    box.program("Sylveste", GEMINI)


@pytest.mark.parametrize("args", [[], ["--update"]])
def test_all_downloads_go_to_its_own_folder(box, args):
    everything(box)
    for codex in ("installed", "already there"):  # the first time, and again
        code, out = box.run(*args)
        assert code == 0, out
        assert f"Clavain plugin for Codex: {codex}\n" in out and "Gemini skills: installed" in out
    folder = own(box)
    assert {path.name for path in folder.iterdir()} == {"made-by-sylveste-install.sh", "bin", "intercore", "sylveste"}
    assert [path.name for path in (box.home / ".local/share").iterdir()] == [folder.name]
    outside = [path for path in box.files() if not path.startswith(str(box.home / ".local"))]
    assert outside == []
    links = {path.name: os.readlink(path) for path in (box.home / ".local/bin").iterdir()}
    assert links == {"ic": str(folder / "bin/ic")}
    calls = box.calls()
    for name, place in (("intercore", "intercore"), ("Sylveste", "sylveste")):
        assert calls.count(f"git clone https://github.com/mistakeknot/{name}.git {folder / place}\n") == 1
        assert calls.count(f"git -C {folder / place} pull --ff-only\n") == 1


@pytest.mark.parametrize("piped", [True, False])
@pytest.mark.parametrize("args", [[], ["--dry-run"], ["--uninstall"], ["--uninstall", "--dry-run"]])
def test_no_copy_of_our_files_elsewhere_is_used_or_changed(box, tmp_path, piped, args):
    """Whatever it is and whoever made it: next to the script, in the current directory, in a
    setting, or where an older version put it."""
    everything(box)
    alone = tmp_path / "checkout/install.sh"
    alone.parent.mkdir()
    places = [alone.parent, box.work, tmp_path, tmp_path / "setting", box.home / ".codex/clavain", box.home / ".local/share/Sylveste"]
    for place in places:
        for name in ("core/intercore/cmd/ic/main.go", "os/Zaka/cmd/zaka/main.go", GEMINI, OLD_CODEX, f"os/Clavain/{OLD_CODEX}", "os/Clavain/scripts/install-kimi.sh"):
            path = place / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'echo "WRONG {path}" >> "$LOG"\n')
    alone.write_text(INSTALLER.read_text())
    before = box.files()
    code, out = box.run(*args, script=alone, piped=piped, answer="y\n", CLAVAIN_DIR=str(tmp_path / "setting"))
    assert code == 0, out
    assert "WRONG" not in box.calls()
    after = box.files()
    assert {path: after.get(path) for path in before} == before
    if args != []:
        assert "git clone" not in box.calls() and "go build" not in box.calls()
    else:
        assert f"go build -C {own(box)}/intercore " in box.calls()


@pytest.mark.parametrize("kind", ["folder", "empty folder", "checkout", "file", "link", "dangling link"])
@pytest.mark.parametrize("args", [[], ["--dry-run"]])
def test_folder_that_it_did_not_make_stops_the_install(box, tmp_path, kind, args):
    everything(box)
    folder = own(box)
    folder.parent.mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    if kind == "file":
        folder.write_text("mine")
    elif "link" in kind:
        folder.symlink_to(elsewhere)
        if kind == "link":
            elsewhere.mkdir()
    else:
        folder.mkdir()
        if kind != "empty folder":
            (folder / "intercore").mkdir()
            (folder / "intercore/mine").write_text("mine")
        if kind == "checkout":
            subprocess.run(["git", "init", "-q", str(folder)], check=True)
    before = box.files()
    code, out = box.run(*args)
    assert code == 1, out
    assert f"{folder} is already there, but this installer didn't make it" in out
    assert box.files() == before and box.calls() == "" and not (elsewhere / "bin").exists()


@pytest.mark.parametrize("problem", ["file", "locked"])
def test_folder_that_cannot_be_made_stops_the_install(box, problem):
    local = box.home / ".local"
    if problem == "file":
        local.touch()
    else:
        local.mkdir(mode=0o500)
    code, out = box.run()
    assert code == 1, out
    assert "Could not make the folder" in out
    assert box.calls() == ""


def taken(path, kind, tmp_path):
    """Something else that has the name of a program of ours. Returns how to see it unchanged."""
    path.parent.mkdir(parents=True, exist_ok=True)
    theirs = tmp_path / "clavain-cli-wrapper"
    theirs.write_text("#!/bin/sh\n# starts github.com/mistakeknot/intercore/cmd/ic\nexit 0\n")
    theirs.chmod(0o755)
    if kind == "program":
        shutil.copy(theirs, path)
    elif kind == "folder":
        path.mkdir()
    else:
        path.symlink_to(theirs if kind == "link" else "/gone/bin/" + path.name)
    return lambda: (path.is_symlink() and os.readlink(path), path.is_file() and path.read_bytes(), path.is_dir() and list(path.iterdir()), theirs.read_bytes())


KINDS = ["program", "link", "dangling link", "folder"]


@pytest.mark.parametrize("kind", KINDS)
def test_name_that_is_taken_stays_and_the_way_on_is_named(box, tmp_path, kind):
    everything(box)
    path = box.home / ".local/bin/ic"
    look = taken(path, kind, tmp_path)
    before = look()
    code, out = box.run()
    assert code == 1, out
    assert look() == before
    assert "Kernel (ic): failed, it was built, but ~/.local/bin/ic is another file, or an older version" in out
    assert "only partly installed" in out
    command = f"mv -i {path} {path}.old"
    assert command in out
    assert "ic init" not in box.calls()  # the other program may use that database
    subprocess.run(["bash", "-c", command], check=True)
    code, out = box.run()
    assert code == 0, out
    assert path.resolve().parent == own(box) / "bin"


def test_git_hook_does_not_change_which_repository_is_used(box):
    assert box.run(GIT_DIR="/somewhere/.git", GIT_WORK_TREE="/somewhere")[0] == 0
    assert "GIT_DIR" not in box.calls()


def test_git_is_needed(box):
    (box.bin / "git").unlink()
    only = box.bin.parent / "only"
    only.mkdir()
    for folder in ("/bin", "/usr/bin", "/usr/local/bin"):
        for path in Path(folder).iterdir():
            if path.name not in ("git", *(name.name for name in only.iterdir())):
                (only / path.name).symlink_to(path)
    before = box.files()
    code, out = box.run(PATH=f"{box.bin}:{only}")
    assert code == 1, out
    assert "git is required" in out and box.files() == before and box.calls() == ""


@pytest.mark.parametrize("update", [False, True])
def test_failed_download_is_reported_and_the_old_copy_is_not_run(box, update):
    everything(box)
    if update:
        assert box.run()[0] == 0
        box.log.write_text("")
    code, out = box.run(GIT_FAILS="1")
    assert code == 1, out
    for name in ("Kernel (ic)", "Gemini skills"):
        assert f"{name}: failed" in out
    assert "Clavain plugin: installed" in out
    assert "ran " not in box.calls() and "go build" not in box.calls()
    assert ("If this keeps failing, delete that folder" in out) == update


@pytest.mark.parametrize("name", ["intercore", "sylveste"])
@pytest.mark.parametrize("git", ["none", "unfinished"])
def test_broken_download_never_updates_a_repository_further_up(box, tmp_path, name, git):
    """A home folder can be a repository itself. Git uses that one when ours has no working .git."""
    everything(box)
    box.real("git")
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", **{f"GIT_{who}_{what}": "a" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}}

    def run_git(folder, *args):
        subprocess.run(["git", "-C", str(folder), *args], env=env, check=True, capture_output=True)

    theirs = tmp_path / "theirs"
    theirs.mkdir()
    run_git(theirs, "init", "-q", "-b", "main")
    (theirs / "dot").write_text("1")
    run_git(theirs, "add", ".")
    run_git(theirs, "commit", "-qm", "1")
    box.home.rmdir()
    run_git(tmp_path, "clone", "-q", str(theirs), str(box.home))
    (theirs / "dot").write_text("2")
    run_git(theirs, "commit", "-qam", "2")
    folder = own(box) / name
    folder.mkdir(parents=True)
    (own(box) / "made-by-sylveste-install.sh").touch()
    if git == "unfinished":
        (folder / ".git/objects").mkdir(parents=True)
    code, out = box.run()
    assert code == 1, out
    assert (box.home / "dot").read_text() == "1"
    part = {"intercore": "Kernel (ic)", "sylveste": "Gemini skills"}[name]
    assert f"{part}: failed" in out and f"Updating {folder}" in out


# --- Codex: its own plugin commands ---


CLAVAIN = f"clavain@{OURS}"


def test_codex_gets_clavain_and_nothing_else(box):
    has_codex(box)
    code, out = box.run()
    assert code == 0, out
    assert "Clavain plugin for Codex: installed\n" in out and "whether you trust Clavain's hooks" in out
    assert [line for line in box.calls().splitlines() if line.startswith("codex ") and " list " not in line] == [
        f"codex plugin marketplace add mistakeknot/{OURS}", f"codex plugin marketplace upgrade {OURS}", f"codex plugin add {CLAVAIN}"]
    assert {path.name for path in box.state.iterdir()} == {"market", CLAVAIN}
    assert "WRONG" not in box.calls() and "Clavain.git" not in box.calls()


def test_codex_alone_is_enough(box):
    has_codex(box)
    (box.bin / "claude").unlink()
    code, out = box.run()
    assert code == 0, out
    assert "✓ Sylveste is installed." in out
    code, out = box.run(GIT_FAILS="1")
    assert code == 1, out
    assert "Clavain plugin for Codex: already there" in out and "only partly installed" in out


def test_codex_never_reads_what_somebody_types(box):
    has_codex(box)
    (box.bin / "claude").unlink()
    box.stand_in("codex", CODEX.replace("cat > /dev/null", 'cat >> "$LOG"'))
    assert box.run(piped=False, answer="y\ntyped\n")[0] == 0
    assert box.run("--uninstall", piped=False, answer="y\ntyped\n")[0] == 0
    assert "codex plugin remove" in box.calls() and "typed" not in box.calls()


def test_plugin_that_is_turned_off_in_codex_stays_off(box):
    has_codex(box)
    companions(box, {"failed": []})
    (box.state / "market").touch()
    (box.state / CLAVAIN).write_text("false\n")
    (box.state / f"interdoc@{OURS}").write_text("true\n")
    code, out = box.run()
    assert code == 0, out
    assert (box.state / CLAVAIN).read_text() == "false\n"
    assert "Clavain plugin for Codex: already there, but it is turned off" in out
    assert f"codex plugin add {CLAVAIN}" in out and "except for the parts marked above" in out


OLDER = (".agents/skills/clavain", ".codex/skills/clavain")


@pytest.mark.parametrize("where", OLDER)
@pytest.mark.parametrize("link", [True, False])
def test_older_codex_setup_stays_and_gets_no_second_copy(box, where, link):
    has_codex(box)
    path = box.home / where
    skills = box.home / "code/x/skills" if link else path
    (skills / "sprint").mkdir(parents=True)
    (skills / "sprint/SKILL.md").touch()
    if link:
        path.parent.mkdir(parents=True)
        path.symlink_to(skills)
    for args in ([], ["--dry-run"]):
        code, out = box.run(*args)
        assert code == 0, out
        assert "codex plugin" not in box.calls() and f"from an older version, in {path}, which stays as it is" in out


@pytest.mark.parametrize("where", OLDER)
@pytest.mark.parametrize("kind", ["empty", "missing", "dangling skill", "directory", "unreadable"])
def test_older_codex_setup_without_skills_is_not_called_installed(box, where, kind):
    """A working link to the skills folder doesn't guarantee a readable skill."""
    has_codex(box)
    (box.bin / "claude").unlink()
    path = box.home / where
    path.parent.mkdir(parents=True)
    skills = box.home / "old/skills"
    if kind == "empty":
        path.mkdir()
    else:
        path.symlink_to(skills)
    skill = skills / "sprint/SKILL.md"
    if kind in ("dangling skill", "directory", "unreadable"):
        skill.parent.mkdir(parents=True)
        if kind == "dangling skill":
            skill.symlink_to(skills / "gone.md")
        elif kind == "directory":
            skill.mkdir()
        else:
            skill.touch(mode=0o000)
    code, out = box.run()
    assert code == 1, out
    assert f"Clavain plugin for Codex: failed, there are no skills in {path}" in out
    assert "already there" not in out and "Sylveste is installed" not in out
    code, out = box.run("--dry-run")
    assert f"there are no skills in {path}" in out
    assert "codex plugin" not in box.calls()
    assert path.is_dir() if kind == "empty" else path.readlink() == skills
    if kind == "dangling skill":
        assert skill.readlink() == skills / "gone.md"


@pytest.mark.parametrize(
    "fails, why",
    [
        ("marketplace", "our plugin marketplace could not be added. An older Codex has no plugins"),
        ("add", "'codex plugin add' failed"),
        ("list", "'codex plugin list' failed, so we can't tell whether it is there"),
        (None, "it is missing from 'codex plugin list'"),
    ],
)
def test_codex_that_fails_is_reported(box, fails, why):
    has_codex(box)
    code, out = box.run(**({"CODEX_FAILS": fails} if fails else {"CODEX_LOSES": "1"}))
    assert code == 1, out
    assert f"Clavain plugin for Codex: failed, {why}" in out
    assert "Clavain plugin: installed" in out and "only partly installed" in out


def test_marketplace_that_cannot_be_updated_in_codex_is_named(box):
    has_codex(box)
    code, out = box.run(CODEX_FAILS="marketplace-upgrade")
    assert code == 0, out
    assert "Could not update our marketplace in Codex" in out and "Clavain plugin for Codex: installed\n" in out


@pytest.mark.parametrize("piped", [True, False])
def test_dry_run_changes_nothing_and_claims_nothing(box, piped):
    everything(box)
    before = box.files()
    code, out = box.run("--dry-run", piped=piped)
    assert code == 0, out
    assert box.files() == before
    assert box.calls() == ""
    assert OFFICIAL in out
    assert "turn off" in out and "official plugins" in out
    assert "https://github.com/mistakeknot/Clavain/blob/main/agent-rig.json" in out
    assert "This was a preview. Nothing was changed." in out
    assert "installed" not in out.lower()
    assert "Next steps" not in out


def test_kimi_is_not_promised(box):
    box.stand_in("kimi", "exit 0\n")
    code, out = box.run()
    assert code == 0, out
    assert "Kimi isn't set up by this installer" in out and "guide-kimi-host.md" in out
    assert "Sylveste.git" not in box.calls()


# --- Uninstall: our plugins go, everything else is only listed ---


def uninstall(box, *args, **settings):
    return box.run("--uninstall", *args, piped=False, answer="y\n", **settings)


def test_uninstall_removes_our_plugins_and_nothing_else(box):
    everything(box)
    assert box.run()[0] == 0
    before = box.files()
    box.log.write_text("")
    code, out = uninstall(box)
    assert code == 0, out
    assert "None of our plugins are left in Claude Code" in out and "None of our plugins are left in Codex" in out
    calls = [line for line in box.calls().splitlines() if " list" not in line]
    assert calls == [
        f"claude plugin uninstall clavain@{OURS}", f"claude plugin uninstall interflux@{OURS}", f"claude plugin marketplace remove {OURS}",
        f"codex plugin remove {CLAVAIN}", f"codex plugin marketplace remove {OURS}",
    ]
    assert list(box.state.iterdir()) == [] and "WRONG" not in box.calls()
    after = {path: data for path, data in box.files().items() if "/.gone-" not in path}
    assert after == before


@pytest.mark.parametrize("present", [True, False])
def test_uninstall_official_retention_notice_in_claude_section_only(box, present):
    if not present:
        (box.bin / "claude").unlink()
    code, out = box.run("--uninstall", "--dry-run")
    assert code == 0, out
    section = out.split("Claude Code plugins\n")[1].split("\n\n")[0]
    assert ("We leave claude-plugins-official" in section) == present
    assert out.count("claude-plugins-official") == int(present)


def test_uninstall_can_keep_the_marketplace(box):
    has_codex(box)
    (box.state / "market").touch()
    code, out = uninstall(box, "--keep-marketplace")
    assert code == 0, out
    assert "marketplace remove" not in box.calls()
    assert "Our marketplace stays" in out


@pytest.mark.parametrize("kind", KINDS)
def test_uninstall_leaves_and_names_what_has_our_names(box, tmp_path, kind):
    """None of these is ours. A command for each is all that anybody gets."""
    looks = [taken(box.home / ".local/bin" / name, kind, tmp_path) for name in ("ic", "clavain-cli", "zaka", "alwe")]
    before = [look() for look in looks]
    code, out = uninstall(box)
    assert code == 0, out
    assert [look() for look in looks] == before
    for name in ("ic", "clavain-cli", "zaka", "alwe"):
        assert f"      rm {'-rf ' if kind == 'folder' else ''}{box.home}/.local/bin/{name}\n" in out


def test_folder_with_our_name_and_without_our_mark_is_not_called_ours(box):
    script = own(box) / "sylveste" / GEMINI
    script.parent.mkdir(parents=True)
    script.write_text("mine")
    code, out = uninstall(box)
    assert code == 0, out
    assert "sylveste-installer" not in out and "We found nothing else in the places where we look." in out


PROMPTS = {"clavain-plan": "Codex prompt wrapper generated from Clavain", "interflux:x": "Interverse prompt wrapper generated from companion"}


def test_commands_that_uninstall_prints_remove_all_of_ours_and_nothing_else(box):
    """Run them from top to bottom, as the text says. The names have a space and special characters in them."""
    everything(box)
    home = box.home = box.home.parent / "my \"home\" #1's $(x) *"
    home.mkdir()
    assert box.run()[0] == 0
    ours = "[remote \"origin\"]\n\turl = https://github.com/mistakeknot/x.git\n"
    old = {f".codex/{name}/.git/config": ours for name in ("clavain", "interflux", "tldr-swinton", "pollard")}
    old |= {f".codex/prompts/{name}.md": f"# x\n\n{line} command source.\n\nmore\n" for name, line in PROMPTS.items()}
    old |= dict.fromkeys([".local/share/Sylveste/x", ".local/share/Demarch/x", ".clavain/intercore.db", ".clavain/intercore.db-wal", ".codex/.clavain-backups/x", ".local/bin/zaka"], "x")
    kept = {
        ".codex/other/x": "x", ".clavain/notes": "x", ".gemini/generated-skills/x": "x",  # no version of ours made the last one
        # These have names like ours. The first two were deleted by the commands of an earlier draft.
        ".codex/prompts/clavain-mine.md": "mine", ".codex/prompts/clavain:mine.md": f"like > {PROMPTS['clavain-plan']} command source.\n",
        ".codex/interests/.git/config": ours.replace("mistakeknot", "me"), ".codex/interviews/x": "mine",
        ".codex/prompts/sub/clavain-plan.md": f"{PROMPTS['clavain-plan']} command source.\n",
    }
    for name, text in {**old, **kept}.items():
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (home / name).write_text(text)
    links = home / ".agents/skills"
    links.mkdir(parents=True)
    for name, target in (("clavain", "clavain/skills"), ("quality", "interflux/skills/quality"), ("interdoc", "other/interdoc"), ("tool-time", "clavain-mine/x")):
        (links / name).symlink_to(home / ".codex" / target)
    code, out = uninstall(box)
    assert code == 0, out
    commands = [line.strip() for line in out.splitlines() if line.startswith("      ")]
    box.log.write_text("")
    subprocess.run(["bash", "-ec", "\n".join(commands)], env={"HOME": str(home), "PATH": "/usr/bin:/bin", "LOG": str(box.log)}, check=True)
    assert box.calls().splitlines() == [f"ran {own(box)}/sylveste/{GEMINI} uninstall in {Path.cwd()}"]
    left = {str(path.relative_to(home)) for path in home.rglob("*") if not path.is_dir() and not path.name.startswith(".gone-")}
    left |= {str(path.relative_to(home)) for path in links.iterdir()}
    assert left == {*kept, ".agents/skills/interdoc", ".agents/skills/tool-time"}
    assert all((home / name).read_text() == text for name, text in kept.items())


@pytest.mark.parametrize("name, hook", [("os/Clavain", "old-hook.sh"), ("code/cl", "codex-session-refresh.sh")])
def test_older_codex_setup_from_an_own_checkout_is_named(box, name, hook):
    """Earlier versions could use any copy of our repository. The copy itself isn't named."""
    repo = box.home / name
    (repo / ".git").mkdir(parents=True)
    (repo / ".git/config").write_text('[remote "origin"]\n\turl = git@github.com:mistakeknot/Clavain.git\n')
    (repo / "skills/x").mkdir(parents=True)
    skills = box.home / ".agents/skills"
    skills.mkdir(parents=True)
    (box.home / ".codex/skills").mkdir(parents=True)
    for path, target in (("clavain", repo / "skills"), ("x", f"../../{name}/skills/x"), ("mine", box.home), ("gone", "/gone/x")):
        (skills / path).symlink_to(target)
    (box.home / ".codex/skills/clavain").symlink_to("/gone/skills")
    (box.home / ".codex/hooks.json").write_text(f'{{"command": "bash {repo}/scripts/{hook}"}}')
    code, out = uninstall(box)
    assert code == 0, out
    removed = [line.strip() for line in out.splitlines() if line.startswith("      rm")]
    assert removed == [f"rm {box.home}/.codex/skills/clavain", f"rm {skills}/clavain", f"rm {skills}/x"]
    assert f": {box.home}/.codex/hooks.json\n" in out and "nothing else" not in out
    assert repo.is_dir() and (skills / "clavain").is_symlink()


def test_uninstall_preview_relative_dangling_link(box):
    link = box.work / ".codex/skills/clavain"
    link.parent.mkdir(parents=True)
    link.symlink_to("../gone")
    code, out = box.run("--uninstall", "--dry-run", CODEX_HOME=".codex")
    assert code == 0 and ".codex/skills/clavain" in out, out
    assert os.readlink(link) == "../gone"


@pytest.mark.parametrize("suffix", ["", "/", "/.", "//skills"])
def test_uninstall_preview_direct_checkout_link(box, suffix):
    repo = box.home / ".codex/clavain"
    (repo / ".git").mkdir(parents=True)
    (repo / ".git/config").write_text("url = https://github.com/mistakeknot/Clavain.git\n")
    link = box.home / ".agents/skills/clavain"
    link.parent.mkdir(parents=True)
    target = str(repo) + suffix
    link.symlink_to(target)
    code, out = box.run("--uninstall", "--dry-run")
    assert code == 0 and os.readlink(link) == target and repo.is_dir(), out
    assert f"rm {link}\n" in out, out
    commands = [line.strip() for line in out.splitlines() if line.startswith("      ")]
    subprocess.run(["bash", "-ec", "\n".join(commands)], cwd=box.work, check=True)
    assert not link.is_symlink() and not repo.exists()


@pytest.mark.parametrize("codex", ["own", ".codex"])
def test_uninstall_names_backups_in_both_places_once(box, codex):
    places = {box.home / ".codex", box.home / codex}
    for folder in places:
        (folder / ".clavain-backups").mkdir(parents=True)
    _, out = uninstall(box, CODEX_HOME=str(box.home / codex))
    for folder in places:
        assert out.count(f": {folder}/.clavain-backups\n") == 1, out


def test_uninstall_names_settings_that_mention_us(box):
    for name in (".codex/config.toml", ".codex/AGENTS.md", ".kimi-code/config.toml", ".kimi-code/AGENTS.md"):
        path = box.home / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("mine\n# BEGIN CLAVAIN MCP SERVERS\n")
    (box.home / ".codex/hooks.json").write_text('{"command": "/x/clavain/hooks/y.sh"}')
    with (box.home / ".codex/config.toml").open("a") as file:
        file.write(f'[hooks.state."{CLAVAIN}:hooks/x"]\n')
    before = box.files()
    code, out = uninstall(box)
    assert code == 0, out
    assert f"Which of our hooks you approved, in the parts [hooks.state…] with @{OURS}" in out
    for name in (".codex/config.toml", ".codex/AGENTS.md", ".codex/hooks.json", ".kimi-code/config.toml", ".kimi-code/AGENTS.md"):
        assert f": {box.home}/{name}\n" in out
    assert not [line for line in out.splitlines() if line.strip().startswith("rm ")]
    assert all(box.files()[path] == data for path, data in before.items())


def test_uninstall_with_nothing_left_says_so(box):
    code, out = uninstall(box)
    assert code == 0, out
    assert "We found nothing else in the places where we look." in out


@pytest.mark.parametrize("piped", [True, False])
def test_uninstall_with_nothing_left_says_so_in_a_terminal(box, piped):
    """In a terminal, bash itself sets LINES to the height of the window after each command."""
    ours, theirs = os.openpty()
    fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 120, 0, 0))
    script = INSTALLER.read_text()
    done = subprocess.run(
        ["bash", *(["-s", "--"] if piped else [str(INSTALLER)]), "--uninstall", "--dry-run"],
        **({"input": script} if piped else {"stdin": theirs}),
        cwd=box.work,
        env={"HOME": str(box.home), "PATH": f"{box.bin}:/usr/bin:/bin", "LOG": str(box.log)},
        text=True,
        stdout=theirs,
        stderr=theirs,
        start_new_session=True,
        timeout=60,
    )
    os.close(theirs)
    out = ""
    try:
        while part := os.read(ours, 65536):
            out += part.decode()
    except OSError:  # how Linux says that the terminal is closed
        pass
    os.close(ours)
    assert done.returncode == 0, out
    assert "What may be left" in out
    assert "We found nothing else in the places where we look." in out


def test_script_uses_no_name_that_bash_sets_itself():
    """Bash changes these while a script runs, or ignores what a script puts in them."""
    names = {
        "BASHPID", "COLUMNS", "DIRSTACK", "EPOCHREALTIME", "EPOCHSECONDS", "EUID", "FUNCNAME", "GROUPS", "HISTCMD", "HOSTNAME",
        "HOSTTYPE", "LINENO", "LINES", "MACHTYPE", "MAPFILE", "OLDPWD", "OPTARG", "OPTIND", "OSTYPE", "PIPESTATUS", "PPID",
        "PWD", "RANDOM", "REPLY", "SECONDS", "SHELLOPTS", "SHLVL", "SRANDOM", "UID",
    }
    for name in ("install.sh", "uninstall.sh", "scripts/install-gemini-interverse.sh"):
        used = set(re.findall(r"\b([A-Z_][A-Z0-9_]*)(?:\[[^]]*\])?\+?=", (ROOT / name).read_text()))
        assert not used & names, name


@pytest.mark.parametrize("settings", [{"CLAUDE_STUCK": "1"}, {"NO_LIST": "1"}])
def test_uninstall_claims_nothing_that_it_cannot_see(box, settings):
    code, out = uninstall(box, **settings)
    assert code == 1, out
    assert "None of our plugins" not in out and "✓ Our plugins are removed" not in out
    if "CLAUDE_STUCK" in settings:
        assert f"Still in Claude Code: clavain@{OURS} interflux@{OURS} the marketplace {OURS}" in out
        assert "EACCES: permission denied" in out


@pytest.mark.parametrize("text, code", [(f'"clavain@{OURS}"', 1), ('"other@somewhere"', 0), (None, 0)])
def test_uninstall_without_claude_code_names_plugins_that_stay(box, text, code):
    (box.bin / "claude").unlink()
    if text:
        path = box.home / ".claude/plugins/installed_plugins.json"
        path.parent.mkdir(parents=True)
        path.write_text(text)
    got, out = uninstall(box)
    assert got == code, out
    assert ("Our plugins stay" in out) == bool(code)


@pytest.mark.parametrize(
    "fails, expected",
    [
        ("remove", f"Still in Codex: {CLAVAIN}\n      codex: no remove {CLAVAIN}\n"),
        ("marketplace-remove", f"Still in Codex: the marketplace {OURS}\n"),
        ("list", "'codex plugin list' failed, so we can't tell which plugins you have"),
        ("marketplace-list", "Still in Codex: ('codex plugin marketplace list' failed)"),
    ],
)
def test_uninstall_claims_nothing_about_codex_that_it_cannot_see(box, fails, expected):
    has_codex(box)
    assert box.run()[0] == 0
    (box.home / ".codex").mkdir()
    (box.home / ".codex/config.toml").write_text(f'[plugins."{CLAVAIN}"]\nenabled = true\n[marketplaces.{OURS}]\n')
    code, out = uninstall(box, CODEX_FAILS=fails)
    assert code == 1, out
    assert "None of our plugins are left in Codex" not in out and "✓ Our plugins are removed" not in out
    assert expected in out


def test_uninstall_ignores_a_plugin_in_a_trailing_comment(box):
    has_codex(box)
    path = box.home / ".codex/config.toml"
    path.parent.mkdir()
    path.write_text(f'[plugins."{CLAVAIN}"] # "other@{OURS}"\n')
    code, out = uninstall(box)
    assert code == 0, out
    assert f"codex plugin remove {CLAVAIN}\n" in box.calls()
    assert "codex plugin remove other@" not in box.calls()


def test_uninstall_finds_a_plugin_whose_marketplace_is_gone_from_codex(box):
    """Then Codex's own list is empty, but its settings still name the plugin."""
    has_codex(box)
    path = box.home / ".codex/config.toml"
    path.parent.mkdir()
    path.write_text(f'[plugins."interflux@{OURS}"]\nenabled = true\n[plugins."x@theirs"]\n[hooks.state."clavain@{OURS}:x"]\n')
    code, out = uninstall(box)
    assert code == 0, out
    assert f"codex plugin remove interflux@{OURS}\n" in box.calls() and "remove clavain" not in box.calls()
    assert "None of our plugins are left in Codex" in out


@pytest.mark.parametrize(
    "text",
    [
        f'  [plugins."{CLAVAIN}"]\n  enabled = true\n',
        f'[ plugins . "{CLAVAIN}" ]\nenabled = true\n',
        f"[plugins.'{CLAVAIN}']\nenabled = true\n",
        f'[plugins]\n"{CLAVAIN}" = {{ enabled = true }}\n',
        f'plugins."{CLAVAIN}".enabled = true\n',
        f'plugins = {{ "{CLAVAIN}" = {{ enabled = true }} }}\n',
    ],
)
def test_uninstall_finds_a_plugin_however_the_settings_are_written(box, text):
    has_codex(box)
    path = box.home / ".codex/config.toml"
    path.parent.mkdir()
    path.write_text(text + f'# "interflux@{OURS}"\n')
    code, out = uninstall(box)
    # The stand-in for Codex doesn't remove all of these, and then we must say so.
    assert f"codex plugin remove {CLAVAIN}\n" in box.calls() and "codex plugin remove interflux" not in box.calls()
    assert (code == 1 and f"Still in Codex: {CLAVAIN}\n" in out) if CLAVAIN in path.read_text() else "None of our plugins" in out
    path.write_text(text)
    (box.bin / "codex").unlink()
    code, out = uninstall(box)
    assert code == 1 and "Our plugins stay: the codex command that removes them wasn't found" in out, out


@pytest.mark.parametrize("old", [True, False])
@pytest.mark.parametrize("text, code", [(f'[plugins."{CLAVAIN}"]\n', 1), (f'[plugins."x@y"]\n[hooks.state."{CLAVAIN}:x"]\n', 0), (None, 0)])
def test_uninstall_with_a_codex_that_has_no_plugin_commands_or_is_gone(box, text, code, old):
    if old:
        box.stand_in("codex", "exit 2\n")
    if text:
        (box.home / ".codex").mkdir()
        (box.home / ".codex/config.toml").write_text(text)
    got, out = uninstall(box)
    assert ("✓ Our plugins are removed" in out) != bool(code), out
    assert got == code, out
    if code:
        assert ("'codex plugin list' failed" if old else "the codex command that removes them wasn't found") in out


def test_uninstall_without_codex_says_when_it_cannot_read_the_settings(box):
    path = box.home / ".codex/config.toml"
    path.parent.mkdir()
    path.touch(mode=0o000)
    code, out = uninstall(box)
    path.chmod(0o600)
    assert code == 1, out
    assert "Our plugins stay: the codex command that removes them wasn't found" in out


def test_uninstall_preview(box):
    everything(box)
    assert box.run()[0] == 0
    before = box.files()
    box.log.write_text("")
    code, out = box.run("--uninstall", "--dry-run")
    assert code == 0, out
    assert box.files() == before and box.calls() == ""
    assert "This was a preview. Nothing was changed." in out
    assert "✓" not in out


@pytest.mark.parametrize("piped, answer", [(True, ""), (False, ""), (False, "n\n")])
def test_uninstall_without_a_yes_changes_nothing(box, piped, answer):
    before = box.files()
    code, out = box.run("--uninstall", piped=piped, answer=answer)
    assert code == 0, out
    assert "Nothing was changed." in out
    assert box.files() == before and box.calls() == ""


def test_the_other_uninstaller_does_the_same(box):
    code, out = box.run("--keep-marketplace", script=ROOT / "uninstall.sh", piped=False, answer="y\n")
    assert code == 0, out
    assert f"claude plugin uninstall clavain@{OURS}" in box.calls() and "marketplace remove" not in box.calls()


def test_the_other_uninstaller_never_runs_a_script_from_the_current_folder(box):
    (box.work / "install.sh").write_text('echo "ran the wrong one" >> "$LOG"\n')
    code, out = box.run("--uninstall", script=ROOT / "uninstall.sh")
    assert code == 1 and "bash -s -- --uninstall" in out
    assert box.calls() == ""


# --- Gemini, with the real script and the files that this repository ships ---


@pytest.fixture
def gemini(box):
    """Two of the skills and commands in a checkout, and how to run its script."""
    checkout = box.repos / "Sylveste"
    for name in (GEMINI, ".gemini/generated-skills/interdoc", ".gemini/generated-skills/interflux", ".gemini/commands/clavain", ".gemini/commands/interflux"):
        to = checkout / name
        to.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copy if (ROOT / name).is_file() else shutil.copytree)(ROOT / name, to)
    box.stand_in("gemini", 'echo "gemini $*" >> "$LOG"\n')
    return checkout


def gemini_links(box):
    return {f"{path.parent.name}/{path.name}": os.readlink(path) for path in (box.home / ".gemini").glob("*/*") if path.is_symlink()}


def test_gemini_links_what_ships_and_removes_only_its_links(box, tmp_path, gemini):
    code, out = box.run()
    assert code == 0, out
    assert "Gemini skills: installed\n" in out
    root = own(box) / "sylveste/.gemini"
    links = gemini_links(box)
    assert links == {
        f"{kind}/{name}": f"{root}/{'generated-skills' if kind == 'skills' else kind}/{name}"
        for kind, name in (("skills", "interdoc"), ("skills", "interflux"), ("commands", "clavain"), ("commands", "interflux"))
    }
    assert "gemini " not in box.calls()  # its own "link" would delete a skill of the same name
    theirs = box.home / ".gemini/skills/theirs"
    theirs.symlink_to(tmp_path / "elsewhere/.gemini/generated-skills/theirs")
    script = own(box) / "sylveste" / GEMINI
    env = {"HOME": str(box.home), "PATH": "/usr/bin:/bin"}
    subprocess.run(["bash", str(script), "uninstall"], env=env, check=True, capture_output=True)
    assert gemini_links(box) == {"skills/theirs": str(tmp_path / "elsewhere/.gemini/generated-skills/theirs")}


@pytest.mark.parametrize("kind", KINDS)
def test_gemini_keeps_and_names_what_has_the_same_name(box, tmp_path, gemini, kind):
    paths = [box.home / ".gemini/skills/interflux", box.home / ".gemini/commands/clavain"]
    looks = [taken(path, kind, tmp_path) for path in paths]
    skill = box.home / ".agents/skills/interflux/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("mine")
    before = [look() for look in looks]
    code, out = box.run()
    assert code == 0, out
    assert "Gemini skills: installed, but without those whose name is already in use" in out
    assert all(f"Kept {path}" in out for path in paths)
    assert [look() for look in looks] == before
    assert skill.read_text() == "mine"
    assert {"skills/interdoc", "commands/interflux"} <= set(gemini_links(box))


def test_gemini_script_writes_nothing_in_a_checkout_with_modules(box, gemini):
    """The generators overwrite files there, so an install must not start them."""
    module = gemini / "interverse/interflux"
    (module / "commands").mkdir(parents=True)
    (module / "AGENTS.md").write_text("rules\n")
    (module / "commands/run.md").write_text("---\ndescription: x\n---\nrun it\n")
    (gemini / "os/Clavain").mkdir(parents=True)
    for name in ("skills", "commands"):
        shutil.copy(ROOT / f"scripts/gen-gemini-{name}.sh", gemini / "scripts")
    (gemini / ".gemini/generated-skills/interflux/SKILL.md").write_text("mine")
    before = {path: path.read_bytes() for path in gemini.rglob("*") if path.is_file()}
    env = {"HOME": str(box.home), "PATH": f"{box.bin}:/usr/bin:/bin", "LOG": str(box.log)}
    subprocess.run(["bash", str(gemini / GEMINI), "install"], cwd=box.work, env=env, check=True, capture_output=True)
    assert {path: path.read_bytes() for path in gemini.rglob("*") if path.is_file()} == before
    assert list(box.work.iterdir()) == []


@pytest.mark.parametrize("folder", ["Sylveste", "Demarch"])
def test_links_of_an_older_version_get_one_command(box, tmp_path, gemini, folder):
    """The public version linked skills with "gemini skills link", and commands itself."""
    home = box.home = box.home.parent / "my \"home\" #1's $(x) *"
    old = home / ".local/share" / folder / ".gemini"
    shutil.copytree(gemini / ".gemini", old)
    real = tmp_path / "dotfiles/skills"  # the folder with the links may be a link too
    real.mkdir(parents=True)
    (home / ".gemini/commands").mkdir(parents=True)
    (home / ".gemini/skills").symlink_to(real)
    for link, to in (("skills/interdoc", "generated-skills/interdoc"), ("skills/gone", "generated-skills/gone"), ("commands/clavain", "commands/clavain")):
        (home / ".gemini" / link).symlink_to(old / to)
    mine = home / ".gemini/skills/interflux"
    mine.symlink_to(tmp_path / "my/.gemini/generated-skills/interflux")
    code, out = box.run()
    assert code == 0, out
    assert [line.split(",")[0].strip() for line in out.splitlines() if "Kept " in line] == [f"Kept {mine}"]
    command = [line.strip() for line in out.splitlines() if line.startswith("      find ")]
    listed = [line.strip() for line in uninstall(box)[1].splitlines() if line.startswith("      find ")]
    assert len(command) == 1 and listed == command
    subprocess.run(["bash", "-ec", command[0]], env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, check=True)
    left = {path.name for kind in ("skills", "commands") for path in (home / ".gemini" / kind).iterdir()}
    assert left == {"interflux"}  # the person's own skill. Ours come with the next install
    assert (old / "generated-skills/interdoc").is_dir()
    for path in home.glob(".gone-*"):  # so that the stand-in for claude has our plugins again
        path.unlink()
    code, out = box.run()
    assert code == 0 and "      find " not in out
    assert os.readlink(home / ".gemini/skills/interdoc") == f"{own(box)}/sylveste/.gemini/generated-skills/interdoc"

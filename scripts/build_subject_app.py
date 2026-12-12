"""Build a reproducible, single-file subject CLI from a trusted starter.

Usage: python3 -I -S build_subject_app.py KIT NEW_FILE.pyz

Use a private, stationary source and an output directory supporting hard
links. This builder uses only the five pinned files below. Check the full
kit separately.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import zipfile

# Sylveste 265cf285 and Clavain 68d90539. Entries use fixed import names.
INPUTS = {
    "LICENSES/Clavain": ("LICENSES/Clavain",
                         "3f0867e66c31c8e7e1ac7c2c81fbb7c70f9ed8eed8ee26b724ee577578ac01d5"),
    "LICENSES/Sylveste": ("LICENSES/Sylveste",
                          "3f0867e66c31c8e7e1ac7c2c81fbb7c70f9ed8eed8ee26b724ee577578ac01d5"),
    "_style.py": ("check-subject/scripts/check-subject.py",
                  "ee4d775c44467f2a8ffb5f6360c6522ebacdb15464dd39ab9d4a5a9daf06b47b"),
    "SKILL.md": ("check-subject/skills/check-subject/SKILL.md",
                 "6ceadea880fcab7c2a394e713d67cf4e4564c4fc344ed0753596cd38d821aa22"),
    "_draft.py": ("commit-subject/scripts/commit-subject.py",
                  "33ecf2f2b540b54fd17a3cec13bb0d88b107fc96731d7b03460d234976ea6b83"),
}

LAUNCHER = r'''"""Draft and verify a Git subject with your own local generator.

python3 -I -S subject.pyz --list
python3 -I -S subject.pyz --skill
python3 -I -S subject.pyz diagnose
python3 -I -S subject.pyz run --help
python3 -I -S subject.pyz verify --help
python3 -I -S subject.pyz check [--batch] < input.txt

Use a trusted archive and verify its SHA-256 before launch.
A matching draft grants no approval to resume or commit.
"""
import hashlib
import importlib.util
import json
import os
import sys
import zipfile

EXPECTED = @HASHES@


def fail(code, error):
    print(json.dumps(dict(error=error, acceptance=False)))
    return code


def inspect_archive():
    import zipimport
    if not isinstance(__loader__, zipimport.zipimporter):
        raise ValueError
    # Keep the loader's spelling, including any literal ./ or ../ components.
    path = __loader__.archive
    if sys.path[0] != path or not os.path.samefile(path, sys.argv[0]):
        raise ValueError
    # Detect packaging errors. Trust in the launcher requires the external pin.
    with zipfile.ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(["__main__.py", *EXPECTED]):
            raise ValueError
        for member, expected in EXPECTED.items():
            info = archive.getinfo(member)
            if info.compress_type != zipfile.ZIP_STORED or info.file_size > 262144:
                raise ValueError
            if hashlib.sha256(archive.read(info)).hexdigest() != expected:
                raise ValueError
        skill = archive.read("SKILL.md")
    for name in ("_draft", "_style"):
        spec = importlib.util.find_spec(name)
        if (spec is None or not isinstance(spec.loader, zipimport.zipimporter)
                or spec.loader.archive != path
                or spec.origin != os.path.join(path, name + ".py")):
            raise ValueError
    return skill


def main():
    if not sys.flags.isolated or not sys.flags.no_site:
        return fail(2, "use-python-isolated-no-site")
    try:
        skill = inspect_archive()
    except (OSError, ValueError, ImportError, KeyError, zipfile.BadZipFile):
        return fail(3, "invalid-archive")
    args = sys.argv[1:]
    if args in ([], ["--help"], ["-h"]):
        print(__doc__)
        return 0
    if args == ["--list"]:
        print(json.dumps(dict(schema="subject-app/v1", acceptance=False,
                              commands=["diagnose", "run", "verify", "check"],
                              packages={"commit-subject": "1.0.0", "check-subject": "1.1.0"},
                              skill="check-subject", skill_sha256=EXPECTED["SKILL.md"],
                              generator="explicit", batch=["check", "--batch"]), sort_keys=True))
        return 0
    if args == ["--skill"]:
        sys.stdout.buffer.write(skill)
        return 0
    if args[0] == "check":
        import _style
        del sys.argv[1]
        return _style.main()
    if args[0] in ("diagnose", "run", "verify"):
        import _draft
        return _draft.main()
    return fail(2, "usage")


if __name__ == "__main__":
    sys.exit(main())
'''


def pinned(root, source, expected):
    path = root
    for part in source.split("/"):
        path = path / part
        if path.is_symlink():
            raise ValueError
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 262144:
        raise ValueError
    with path.open("rb") as stream:
        data = stream.read(262145)
    if len(data) != info.st_size or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError
    return data


def build(root, target):
    if root.is_symlink() or not root.is_dir():
        raise ValueError
    parent = target.parent.resolve(strict=True)
    if root.resolve(strict=True) in (parent, *parent.parents):
        raise ValueError
    files = {name: pinned(root, *pair) for name, pair in INPUTS.items()}
    hashes = {name: pair[1] for name, pair in INPUTS.items()}
    files["__main__.py"] = LAUNCHER.replace("@HASHES@", json.dumps(hashes, sort_keys=True)).encode()
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in sorted(files):
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, files[name])
    data = stream.getvalue()
    # Link after close so an interrupted write cannot leave a partial app at
    # the requested path. Unlike replace(), link() refuses occupied names.
    pending = tempfile.NamedTemporaryFile(dir=parent, delete=False)
    try:
        with pending:
            pending.write(data)
        os.link(pending.name, target)
    finally:
        os.unlink(pending.name)
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), acceptance=False)


def main():
    if os.name != "posix" or sys.version_info < (3, 9) or len(sys.argv) != 3:
        print(json.dumps(dict(error="usage-or-platform", acceptance=False,
                              usage="python3 -I -S build_subject_app.py KIT NEW_FILE.pyz")))
        return 2
    try:
        result = build(Path(sys.argv[1]), Path(sys.argv[2]))
    except (ValueError, RuntimeError, OSError):
        print(json.dumps(dict(error="failed-to-build", acceptance=False)))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

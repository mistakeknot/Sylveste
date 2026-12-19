"""Build and launch the one-file subject example without installing a plugin."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'scripts/build_subject_app.py'
START = ROOT / 'scripts/interverse_starter.py'
EXAMPLES = ROOT / 'examples/interverse-package'
DRAFT = 'commit-subject/scripts/commit-subject.py'
SKILL = 'check-subject/skills/check-subject/SKILL.md'
PYTHON = [sys.executable, '-I', '-S', '-B']
ARCHIVE = 'a0b98c2acb5e17d35a93f9f953514c80a08b3ea292cf095dc524c4bb954814f9'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def call(args, cwd, *, data=b'', status=0):
    env = dict(HOME=str(cwd), PATH=os.defpath, GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_NOSYSTEM='1', GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    p = subprocess.run(args, cwd=cwd, env=env, input=data, timeout=15, capture_output=True)
    assert p.returncode == status and not p.stderr, (p.returncode, p.stdout, p.stderr)
    return p.stdout


@pytest.fixture
def sample(tmp_path):
    # Only the external draft command is substituted. No runtime override exists.
    spec = importlib.util.spec_from_file_location('builder', BUILD)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    template = json.loads((EXAMPLES / 'commit-subject.template.json').read_bytes())
    assert builder.INPUTS['_draft.py'] == (DRAFT, template['operations'][0]['sha256'])
    kit = tmp_path / 'kit'
    shutil.copytree(EXAMPLES / 'check-subject', kit / 'check-subject')
    (kit / 'LICENSES').mkdir()
    for name in ('Sylveste', 'Clavain'):
        shutil.copyfile(ROOT / 'LICENSE', kit / 'LICENSES' / name)
    stub = b'import json, sys\ndef main(): print(json.dumps(sys.argv[1:])); return 4\n'
    (kit / DRAFT).parent.mkdir(parents=True)
    (kit / DRAFT).write_bytes(stub)
    builder.INPUTS['_draft.py'] = DRAFT, digest(stub)
    return builder, kit, tmp_path / 'subject app.pyz'


def test_repeatable_build_and_dispatch(sample, tmp_path):
    builder, kit, app = sample
    result = builder.build(kit, app)
    assert result['sha256'] == digest(app.read_bytes()) and result['acceptance'] is False
    another = tmp_path / 'second.pyz'
    builder.build(kit, another)
    assert another.read_bytes() == app.read_bytes()
    with zipfile.ZipFile(app) as z:
        assert z.namelist() == sorted(['__main__.py', *builder.INPUTS])
        for entry in z.infolist():
            assert entry.compress_type == zipfile.ZIP_STORED
            assert entry.create_system == 3 and entry.external_attr >> 16 == 0o100644
            assert entry.date_time == (1980, 1, 1, 0, 0, 0)
        for name, (source, _) in builder.INPUTS.items():
            assert z.read(name) == (kit / source).read_bytes()
    (tmp_path / '_style.py').write_text('raise AssertionError\n')
    skill = (kit / SKILL).read_bytes()
    for prefix in ('./', 'kit/../'):
        info = json.loads(call([*PYTHON, prefix + app.name, '--list'], tmp_path))
        assert info['commands'] == ['diagnose', 'run', 'verify', 'check']
        assert info['skill_sha256'] == digest(skill) and not info['acceptance']
    assert call([*PYTHON, app, '--skill'], tmp_path) == skill
    for action in ('diagnose', 'run', 'verify'):
        args = [action, '--', 'two words', '--gate']
        assert json.loads(call([*PYTHON, app, *args], tmp_path, status=4)) == args
    assert json.loads(call([*PYTHON, app, 'check'], tmp_path, data=b'Add test')) == {'valid': True}
    out = call([*PYTHON, app, 'check', '--batch'], tmp_path, data=b'["Good","Bad."]', status=1)
    assert json.loads(out) == {'VERDICT': [True, False], 'failures': {'2': 'final_period'}}
    call([*PYTHON, app, 'other'], tmp_path, status=2)
    call([sys.executable, '-I', app, '--list'], tmp_path, status=2)
    with zipfile.ZipFile(app, 'a') as z:
        z.writestr('extra', b'changed')
    call([*PYTHON, app, '--list'], tmp_path, status=3)


@pytest.mark.parametrize('fault', ['changed', 'large', 'missing', 'link', 'inside', 'occupied', 'dangling'])
def test_build_refusals(sample, tmp_path, fault):
    builder, kit, app = sample
    source = kit / SKILL
    if fault == 'changed':
        source.write_bytes(source.read_bytes() + b'\n')
    elif fault == 'large':
        source.write_bytes(b'x' * 262145)
    elif fault == 'missing':
        source.unlink()
    elif fault == 'link':
        source.parent.rename(tmp_path / 'real')
        source.parent.symlink_to(tmp_path / 'real')
    elif fault == 'inside':
        app = kit / 'out.pyz'
    elif fault == 'occupied':
        app.write_bytes(b'keep')
    elif fault == 'dangling':
        app.symlink_to(tmp_path / 'missing')
    with pytest.raises((OSError, ValueError)):
        builder.build(kit, app)
    if fault == 'occupied':
        assert app.read_bytes() == b'keep'
    else:
        assert not app.exists()
    assert app.is_symlink() == (fault == 'dangling')


def test_failed_write_leaves_destination_available(sample, tmp_path):
    builder, kit, app = sample
    # Fail after the first bytes reach disk. Run in a child to isolate the limit.
    setup = """
import importlib.util, resource, signal, sys
spec = importlib.util.spec_from_file_location('builder', sys.argv[1])
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
b.INPUTS['_draft.py'] = (b.INPUTS['_draft.py'][0], sys.argv[2])
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (1024, 1024))
del sys.argv[1:3]
sys.exit(b.main())
"""
    before = set(tmp_path.iterdir())
    args = [*PYTHON, '-c', setup, BUILD, builder.INPUTS['_draft.py'][1], kit, app]
    assert json.loads(call(args, tmp_path, status=1))['error']
    assert set(tmp_path.iterdir()) == before
    builder.build(kit, app)


def test_check_before_launch(sample, tmp_path):
    builder, kit, app = sample
    builder.build(kit, app)
    pin = digest(app.read_bytes())
    command = """
"$1" -I -S -c '
import hashlib, sys
from pathlib import Path
sys.exit(hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest() != sys.argv[2])
' "$2" "$3" && "$1" -I -S -B "$2" --list
"""
    args = ['/bin/sh', '-c', command, 'check', sys.executable, app, pin]
    assert json.loads(call(args, tmp_path))['schema'] == 'subject-app/v1'
    with zipfile.ZipFile(app) as z:
        entries = [(i, z.read(i)) for i in z.infolist()]
    with zipfile.ZipFile(app, 'w') as z:
        for entry, data in entries:
            if entry.filename == '__main__.py':
                data = b'open("marker", "x").close()\n'
            z.writestr(entry, data)
    assert not call(args, tmp_path, status=1)
    assert not (tmp_path / 'marker').exists()


def test_invalid_usage(tmp_path):
    out = call([*PYTHON, BUILD], tmp_path, status=2)
    assert json.loads(out)['error'] == 'usage-or-platform'
    assert not list(tmp_path.iterdir())


def test_pinned_app(tmp_path):
    if 'SYLVESTE_TEST_CLAVAIN' not in os.environ:
        pytest.skip('set SYLVESTE_TEST_CLAVAIN to a trusted clone for the real archive check')
    repo = os.environ['SYLVESTE_TEST_CLAVAIN']
    rev = '68d905395e741e0552b1409c271fac8bd75bf736'
    source, kit, app = (tmp_path / name for name in ('source', 'kit', 'app.pyz'))
    (source / 'scripts').mkdir(parents=True)
    for name in ('scripts/commit-subject.py', 'LICENSE'):
        (source / name).write_bytes(call(
            ['git', '-C', repo, '--no-replace-objects', 'show', f'{rev}:{name}'], tmp_path))
    stage = json.loads(call([*PYTHON, START, '--clavain', source, '--out', kit], tmp_path))
    check = [*PYTHON, START, '--check', kit, '--expect-sha256', stage['kit_sha256']]
    assert json.loads(call(check, tmp_path))['status'] == 'matched'
    command = [*PYTHON, BUILD, kit, app]
    report = json.loads(call(command, tmp_path))
    assert digest(app.read_bytes()) == report['sha256'] == ARCHIVE
    assert ARCHIVE in (ROOT / 'docs/interverse-package.md').read_text()
    assert not report['acceptance']
    assert b'--relocated' in call([*PYTHON, app, 'verify', '--help'], tmp_path)
    assert json.loads(call(command, tmp_path, status=1))['error']
    assert digest(app.read_bytes()) == ARCHIVE

"""Run the offline starter from a clean copy of the allowed inputs."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
START = 'scripts/interverse_starter.py'
EXAMPLES = Path('examples/interverse-package')
TEMPLATE = EXAMPLES / 'commit-subject.template.json'
VERIFIER = Path('scripts/commit-subject.py')
CHECKER = Path('check-subject/scripts/check-subject.py')
SKILL = Path('check-subject/skills/check-subject/SKILL.md')


def stage(sylveste, clavain, out, rc=0, *, bootstrap=()):
    cmd = [sys.executable, '-I', *bootstrap, sylveste / START, '--clavain', clavain, '--out', out]
    p = subprocess.run(cmd, cwd=sylveste, timeout=10, capture_output=True,
                       env={'HOME': str(sylveste.parent / 'home'), 'PATH': ''})
    assert p.returncode == rc, (p.stdout, p.stderr)
    assert not p.stderr and os.fsencode(sylveste.parent) not in p.stdout
    report = json.loads(p.stdout)
    assert report['schema'] == 'interverse.starter/v1'
    assert report['accepted'] is False and report['permission'] is False
    return report


@pytest.fixture
def sources(tmp_path):
    s, c = tmp_path / 'Sylveste', tmp_path / 'Clavain'
    (tmp_path / 'home').mkdir()
    (s / 'scripts').mkdir(parents=True)
    (c / 'scripts').mkdir(parents=True)
    for path in (START, 'scripts/interverse_package.py', 'LICENSE'):
        shutil.copyfile(ROOT / path, s / path)
    shutil.copytree(ROOT / EXAMPLES, s / EXAMPLES)
    (c / 'LICENSE').write_text('Fixture notice\n')
    # No separate repository or runnable verifier is required for the fixture.
    body = b'raise AssertionError("must not execute")\n'
    (c / VERIFIER).write_bytes(body)
    template = json.loads((s / TEMPLATE).read_bytes())
    template['operations'][0]['sha256'] = hashlib.sha256(body).hexdigest()
    (s / TEMPLATE).write_text(json.dumps(template))
    return s, c


def test_stage_and_inspect_both_packages(sources, tmp_path):
    s, c = sources
    out = tmp_path / 'Local kit Ω'
    (s / EXAMPLES / 'check-subject/extra').touch()
    report = stage(s, c, out)
    expected = {
        'LICENSES/Sylveste': s / 'LICENSE', 'LICENSES/Clavain': c / 'LICENSE',
        'interverse_package.py': s / 'scripts/interverse_package.py',
        'commit-subject/interverse.json': s / TEMPLATE,
        'commit-subject/scripts/commit-subject.py': c / VERIFIER,
        'check-subject/interverse.json': s / EXAMPLES / 'check-subject/interverse.json',
        str(CHECKER): s / EXAMPLES / CHECKER, str(SKILL): s / EXAMPLES / SKILL,
    }
    assert {str(p.relative_to(out)) for p in out.rglob('*') if p.is_file()} == set(expected)
    assert set(report['files']) == set(expected)
    assert out.stat().st_mode & 0o077 == 0
    for rel, path in expected.items():
        assert (out / rel).read_bytes() == path.read_bytes()
        assert report['files'][rel] == {'source': str(path.relative_to(tmp_path)),
                                        'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    assert not list((tmp_path / 'home').iterdir())
    assert not (s / 'scripts/__pycache__').exists()

    def inspect(name):
        args = [sys.executable, '-I', out / 'interverse_package.py', '--root', out / name]
        for item in ('git', 'python3', 'posix-checkout', 'read-files'):
            args.extend(['--capability', item])
        return json.loads(subprocess.check_output(args, timeout=10))['operations']

    command, = inspect('commit-subject')
    assert [a['status'] for a in command['actions']] == ['matched', 'matched', 'missing']
    assert {op['kind']: op['status'] for op in inspect('check-subject')} == {
        'skill': 'matched', 'cli': 'matched'}
    p = subprocess.run([sys.executable, '-I', out / CHECKER], input=b'Check the new package\n',
                       capture_output=True, check=True, timeout=10)
    assert json.loads(p.stdout) == {'valid': True}
    (out / 'user-file').touch()
    assert stage(s, c, tmp_path / 'second') == report
    assert (out / 'user-file').is_file()


@pytest.mark.parametrize('case', ['digest', 'missing', 'empty', 'oversize', 'script-link',
                                   'dir-link', 'root-link', 'skill-link', 'template-path'])
def test_bad_input_writes_nothing(sources, tmp_path, case):
    s, c = sources
    out = tmp_path / 'unused'
    if case == 'digest':
        (c / VERIFIER).write_bytes(b'changed')
    elif case == 'missing':
        (c / 'LICENSE').unlink()
    elif case == 'empty':
        (s / 'LICENSE').write_bytes(b'')
    elif case == 'oversize':
        (c / 'LICENSE').write_bytes(b'x' * 65537)
    elif case == 'template-path':
        template = json.loads((s / TEMPLATE).read_bytes())
        template['operations'][0]['path'] = 'scripts/other.py'
        (s / TEMPLATE).write_text(json.dumps(template))
    else:
        target = {'script-link': c / VERIFIER, 'dir-link': c / 'scripts', 'root-link': c,
                  'skill-link': s / EXAMPLES / SKILL}[case]
        target.rename(tmp_path / 'real')
        target.symlink_to(tmp_path / 'real')
    report = stage(s, c, out, 1)
    assert report['error'] and 'files' not in report
    assert not out.exists()
    if case == 'digest':
        assert report['error'] == 'digest-mismatch'


def test_interrupted_copy_has_no_success_receipt(sources, tmp_path):
    # Limit only this subprocess's regular-file writes. The JSON pipe still works.
    bootstrap = """\
import resource, runpy, signal, sys
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
"""
    out = tmp_path / 'partial'
    report = stage(*sources, out, 1, bootstrap=('-c', bootstrap))
    assert out.is_dir() and any(out.iterdir())
    assert report['error'] == 'filesystem-error' and 'files' not in report
    assert stage(*sources, out, 1)['error'] == 'destination-exists'


def test_protect_existing_files_and_both_sources(sources, tmp_path):
    s, c = sources
    out = tmp_path / 'exists'
    out.mkdir()
    (out / 'user-file').write_bytes(b'keep')
    dangling = tmp_path / 'dangling'
    dangling.symlink_to(tmp_path / 'absent')
    for path in (out, out / 'user-file', dangling, tmp_path / 'missing/child'):
        assert stage(s, c, path, 1)['error']
    for root in (s, c):
        link = tmp_path / (root.name + '-alias')
        link.symlink_to(root)
        for path in (root, link):
            assert stage(s, c, path / 'scripts/inside', 1)['error']
        assert not (root / 'scripts/inside').exists()
    assert list(out.iterdir()) == [out / 'user-file']
    assert (out / 'user-file').read_bytes() == b'keep'
    assert dangling.is_symlink() and not dangling.exists()
    assert not (tmp_path / 'missing').exists()

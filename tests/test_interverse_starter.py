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
    batch = subprocess.run([sys.executable, '-I', out / CHECKER, '--batch'],
                           input=b'["Check the new package","Fix."]', capture_output=True, timeout=10)
    assert batch.returncode == 1 and not batch.stderr
    assert batch.stdout == b'{"VERDICT": [true, false], "failures": {"2": "final_period"}}\n'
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


def check(script, kit, pin, rc=0, extra=()):
    args = [sys.executable, '-I', script, '--check', kit, '--expect-sha256', pin, *extra]
    p = subprocess.run(args, cwd=kit.parent, env={'PATH': '', 'HOME': str(kit.parent / 'home')},
                       capture_output=True, timeout=10)
    assert p.returncode == rc, (p.stdout, p.stderr)
    assert os.fsencode(kit.parent) not in p.stdout + p.stderr
    if rc == 2:
        assert not p.stdout and p.stderr
        return
    assert not p.stderr
    report = json.loads(p.stdout)
    assert report['schema'] == 'interverse.starter-check/v1'
    assert report['accepted'] is False and report['permission'] is False
    if rc:
        assert 'kit_sha256' not in report and 'files' not in report
        assert report['error'] and report['status'] in ('invalid', 'mismatch')
    else:
        assert report['status'] == 'matched' and report['kit_sha256'] == pin
    return report


def test_check_old_copy_and_switch_back(sources, tmp_path):
    s, c = sources
    original, candidate = tmp_path / 'original', tmp_path / 'candidate'
    before = stage(s, c, original)
    files = {dest: row['sha256'] for dest, row in before['files'].items()}
    canonical = json.dumps(files, separators=(',', ':'), sort_keys=True).encode('ascii')
    old_pin = hashlib.sha256(b'interverse.starter.kit/v1\n' + canonical).hexdigest()
    (c / 'LICENSE').write_bytes(b'New notice\n')
    after = stage(s, c, candidate)
    script = tmp_path / 'trusted.py'
    shutil.copyfile(s / START, script)
    old_copy = tmp_path / 'Old copy Ω'
    shutil.copytree(original, old_copy)
    for src in (s, c, original):
        src.rename(tmp_path / (src.name + '.away'))

    def snapshot():
        return {p.relative_to(tmp_path): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for folder in (candidate, old_copy) for p in folder.rglob('*')}

    saved = snapshot()
    check(script, old_copy, old_pin)
    assert before['kit_sha256'] == old_pin != after['kit_sha256']
    check(script, candidate, after['kit_sha256'])
    assert check(script, candidate, old_pin, 1)['status'] == 'mismatch'
    check(script, old_copy, old_pin)
    assert snapshot() == saved and not list((tmp_path / 'home').iterdir())


def test_check_fixed_digest(sources, tmp_path):
    s, c = sources
    kit = tmp_path / 'kit'
    inventory = stage(s, c, kit)['files']
    for name in inventory:
        (kit / name).write_bytes((name + '\n').encode('ascii'))
    # Independently encoded known answer for these eight path-named byte strings.
    check(s / START, kit, '89025028f23edd1b20c7ebfd8bbdf47ee2c3f5b07d54bbe3f4c04081f3f01f4f')


@pytest.mark.parametrize('item', [
    'LICENSES/Sylveste', 'LICENSES/Clavain', 'interverse_package.py',
    'check-subject/interverse.json', str(CHECKER), str(SKILL),
    'commit-subject/interverse.json', 'commit-subject/scripts/commit-subject.py',
])
def test_check_covers_each_file(sources, tmp_path, item):
    s, c = sources
    kit = tmp_path / 'kit'
    pin = stage(s, c, kit)['kit_sha256']
    file = kit / item
    data = file.read_bytes()
    file.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    result = check(s / START, kit, pin, 1)
    assert result['status'] == 'mismatch' and result['error'] == 'digest-mismatch'


@pytest.mark.parametrize('case', [
    'file-link', 'dir-link', 'root-link', 'case-only', 'extra-file', 'extra-dir', 'missing',
    'empty', 'oversize', 'fifo', 'wrong-kind', 'absent-root',
])
def test_check_refuses_unexpected_layout(sources, tmp_path, case):
    s, c = sources
    kit = tmp_path / 'kit'
    pin = stage(s, c, kit)['kit_sha256']
    file = kit / 'LICENSES/Sylveste'
    if case.endswith('-link'):
        target = {'file-link': file, 'dir-link': file.parent, 'root-link': kit}[case]
        target.rename(tmp_path / 'moved')
        target.symlink_to(tmp_path / 'moved')
    elif case == 'case-only':
        file.parent.rename(kit / 'temp')
        (kit / 'temp').rename(kit / 'licenses')
    elif case == 'extra-file':
        (kit / 'private-extra').touch()
    elif case == 'extra-dir':
        (kit / CHECKER.parent / 'extra').mkdir()
    elif case == 'missing':
        file.unlink()
    elif case == 'empty':
        file.write_bytes(b'')
    elif case == 'oversize':
        file.write_bytes(b'x' * 65537)
    elif case == 'fifo':
        file.unlink()
        os.mkfifo(file)
    elif case == 'wrong-kind':
        file.unlink()
        file.mkdir()
    elif case == 'absent-root':
        kit.rename(tmp_path / 'old')
    assert check(s / START, kit, pin, 1)['status'] == 'invalid'


def test_check_rejects_bad_arguments_without_writes(sources, tmp_path):
    s, c = sources
    kit, out = tmp_path / 'kit', tmp_path / 'new'
    pin = stage(s, c, kit)['kit_sha256']
    for invalid in ('', 'a' * 63, 'a' * 65, 'G' * 64, 'A' * 64, '0' * 64 + '\n'):
        check(s / START, kit, invalid, 2)
    for extra in [('--clavain', c), ('--out', out), ('--clavain', c, '--out', out),
                  ('--bad-flag', tmp_path), ('--check', out)]:
        check(s / START, kit, pin, 2, extra)
        assert not out.exists()


def test_staging_rejects_stray_expected_digest_before_writing(sources, tmp_path):
    s, c = sources
    out = tmp_path / 'new'
    p = subprocess.run([sys.executable, '-I', s / START, '--clavain', c, '--out', out,
                        '--expect-sha256', '0' * 64],
                       cwd=s, env={'PATH': '', 'HOME': str(tmp_path / 'home')},
                       capture_output=True, timeout=10)
    assert p.returncode == 2 and not p.stdout and p.stderr
    assert os.fsencode(tmp_path) not in p.stdout + p.stderr
    assert not out.exists()

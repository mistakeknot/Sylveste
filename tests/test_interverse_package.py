"""Exercise the standalone package inspector through its public process boundary."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
INSPECT = ROOT / 'scripts/interverse_package.py'
EXAMPLE = ROOT / 'examples/interverse-package/check-subject'


def inspect(root, *args, rc=0):
    p = subprocess.run([sys.executable, '-I', INSPECT, '--json', '--root', root, *args],
                       capture_output=True, cwd=root.parent, timeout=5)
    assert p.returncode == rc, (p.stdout, p.stderr)
    assert str(root).encode() not in p.stdout and not p.stderr
    report = json.loads(p.stdout)
    assert report['permission'] is False and report['accepted'] is False
    return report


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding='utf-8')


@pytest.fixture
def package(tmp_path):
    root = tmp_path / 'interverse' / 'sample'
    (root / 'scripts').mkdir(parents=True)
    (root / 'scripts/draft.py').write_text('raise RuntimeError("never run me")\n')
    (root / 'skills/draft').mkdir(parents=True)
    (root / 'skills/draft/SKILL.md').write_text('---\ndescription: example\n---\n')
    manifest = dict(schema='interverse.package/v1', id='sample', version='1.0.0', operations=[
        dict(kind='cli', slug='draft', path='scripts/draft.py', requires=['git']),
        dict(kind='skill', slug='draft', path='skills/draft/SKILL.md'),
    ])
    write(root / 'interverse.json', manifest)
    return root


def native(root, **fields):
    doc = dict(name='sample', version='1.0.0', skills=['./skills/draft'])
    write(root / '.claude-plugin/plugin.json', {**doc, **fields})


def test_unknown_empty_partial_and_matching_requirements(package):
    for args, status in [((), 'unknown'), (('--no-capabilities',), 'missing'),
                          (('--capability', 'read-files'), 'missing'),
                          (('--capability', 'git'), 'matched')]:
        result = inspect(package, *args)
        assert result['source'] == 'neutral'
        cli, skill = result['operations']
        assert cli['status'] == status
        assert cli['missing'] == (['git'] if status == 'missing' else [])
        assert cli['matched'] == (['git'] if status == 'matched' else [])
        assert skill['status'] == 'unknown' and skill['requires'] is None
        assert cli['sha256'] == hashlib.sha256((package / cli['path']).read_bytes()).hexdigest()


def test_native_candidates_and_legacy_ledger_unchanged(package):
    manifest = (package / 'interverse.json').read_bytes()
    (package / 'interverse.json').unlink()
    native(package)
    cmd = [sys.executable, '-I', ROOT / 'scripts/interverse_inventory.py',
           '--root', package.parents[1], '--json']
    before = subprocess.check_output(cmd)
    assert [p['name'] for p in json.loads(before)['plugins']] == ['sample']
    result = inspect(package, '--capability', 'git')
    assert result['source'] == 'native-fallback'
    assert len(result['operations']) == 1
    skill, = result['operations']
    assert skill['path'] == 'skills/draft/SKILL.md'
    assert skill['status'] == 'not-assessed' and skill['requires'] is None
    (package / 'interverse.json').write_bytes(manifest)
    assert inspect(package)['source'] == 'neutral'
    assert subprocess.check_output(cmd) == before


@pytest.mark.parametrize('fault', ['name', 'version', 'invalid', 'duplicate-key', 'traversal',
                                  'absolute', 'different-slug', 'missing', 'unknown-field',
                                  'duplicate-op', 'duplicate-requirement', 'manifest-size',
                                  'operation-size', 'fifo', 'link', 'parent-link', 'directory'])
def test_bad_inputs_fail_without_native_fallback(package, fault):
    native(package)
    path = package / 'interverse.json'
    entry = package / 'scripts/draft.py'
    data = json.loads(path.read_bytes())
    if fault in ('name', 'version'):
        native(package, **{fault: 'different'})
    elif fault == 'invalid':
        path.write_text('{')
    elif fault == 'duplicate-key':
        path.write_text('{"id":"sample",' + path.read_text()[1:])
    elif fault == 'manifest-size':
        path.write_text(path.read_text() + ' ' * 65536)
    elif fault == 'operation-size':
        entry.write_bytes(b'x' * 262145)
    elif fault == 'parent-link':
        entry.parent.rename(package / 'moved')
        entry.parent.symlink_to(package / 'moved')
    elif fault in ('fifo', 'link', 'directory', 'missing'):
        entry.unlink()
        if fault == 'fifo':
            os.mkfifo(entry)
        elif fault == 'link':
            entry.symlink_to(path)
        elif fault == 'directory':
            entry.mkdir()
    else:
        op = data['operations'][0]
        if fault == 'duplicate-op':
            data['operations'].append(op)
        elif fault == 'unknown-field':
            op['permission'] = True
        elif fault == 'duplicate-requirement':
            op['requires'].append('git')
        else:
            op['path'] = {'absolute': str(entry), 'traversal': '../draft.py',
                          'different-slug': 'scripts/else.py'}[fault]
        write(path, data)
    expected = {
        'invalid': 'invalid-json', 'duplicate-key': 'invalid-json',
        'traversal': 'invalid-operation-path', 'absolute': 'invalid-operation-path',
        'different-slug': 'invalid-operation-path', 'missing': 'missing-operation',
        'duplicate-op': 'duplicate-operation', 'duplicate-requirement': 'duplicate-capability',
        'name': 'identity-conflict', 'version': 'identity-conflict',
        'link': 'unreadable-file', 'parent-link': 'unreadable-file', 'directory': 'unreadable-file',
        'manifest-size': 'invalid-file', 'operation-size': 'invalid-file', 'fifo': 'invalid-file',
        'unknown-field': 'invalid-manifest',
    }
    assert inspect(package, rc=1)['error'] == expected[fault]


def test_caller_input_error_is_distinct_from_invalid_package(package):
    assert inspect(package, '--capability', 'two words', rc=2)['error'] == 'invalid-capability'


def test_directory_declaration_never_auto_enrolls_skills(package):
    (package / 'interverse.json').unlink()
    native(package, skills='./skills')
    assert inspect(package)['operations'] == []
    native(package, skills='./skills/draft')
    assert inspect(package)['operations'][0]['status'] == 'not-assessed'


@pytest.mark.parametrize('relative', ['os/Clavain', 'interverse/intertest'])
def test_native_checkout(relative):
    root = Path(os.environ.get('SYLVESTE_TEST_ROOT', ROOT)) / relative
    path = root / '.claude-plugin/plugin.json'
    if not path.exists() and 'SYLVESTE_TEST_ROOT' not in os.environ:
        pytest.skip('nested checkout absent')
    manifest = json.loads(path.read_bytes())
    assert manifest['skills']
    result = inspect(root)
    assert result['package'] == dict(id=manifest['name'], version=manifest['version'])
    assert result['source'] == 'native-fallback'
    assert [op['path'] for op in result['operations']] == [
        entry.removeprefix('./').rstrip('/') + '/SKILL.md' for entry in manifest['skills']]
    assert all(op['status'] == 'not-assessed' for op in result['operations'])


def test_example_as_a_standalone_copy(tmp_path):
    root = tmp_path / 'standalone'
    shutil.copytree(EXAMPLE, root)
    report = inspect(root, '--capability', 'python3')
    for op in report['operations']:
        assert op['sha256'] == hashlib.sha256((root / op['path']).read_bytes()).hexdigest()
    cli = next(op for op in report['operations'] if op['kind'] == 'cli')
    assert cli['status'] == 'matched'
    for subject, expected in [(b'Document setup\n', True), (b'Bad.\n', False),
                              (b'', False), (b'x' * 73, False), (b'multiple\nlines\n', False)]:
        p = subprocess.run([sys.executable, '-I', root / cli['path']], input=subject,
                           capture_output=True, timeout=5)
        assert p.returncode == (0 if expected else 1)
        assert json.loads(p.stdout)['valid'] == expected

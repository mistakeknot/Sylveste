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
    if root.is_symlink():
        assert inspect(root, rc=2)['error'] == 'root-unavailable'
    path = root / '.claude-plugin/plugin.json'
    if not path.exists() and 'SYLVESTE_TEST_ROOT' not in os.environ:
        pytest.skip('nested checkout absent')
    manifest = json.loads(path.read_bytes())
    assert manifest['skills']
    # Exercise the trusted development checkout separately from its alias.
    result = inspect(root.resolve(strict=True))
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


def test_v1_and_native_report_bytes_are_unchanged(package):
    cmd = [sys.executable, '-I', INSPECT, '--root', package]
    original = subprocess.check_output([*cmd, '--capability', 'git'])
    assert hashlib.sha256(original).hexdigest() == '2334f22530590567e924ef26b6587401779f487f87582c62f071fe230dc54da7'
    (package / 'interverse.json').unlink()
    native(package)
    fallback = subprocess.check_output(cmd)
    assert hashlib.sha256(fallback).hexdigest() == '5ab5d38622c882c340d2f3af05614318aeb2e7bcf9943d8f195fba378715a1e8'


@pytest.fixture
def actions(package):
    data = json.loads((package / 'interverse.json').read_bytes())
    data['schema'] = 'interverse.package/v2'
    cli = data['operations'][0]
    script = package / cli['path']
    script.write_text('from pathlib import Path\nPath(__file__).with_suffix(".ran").touch()\n')
    del cli['requires']
    cli['sha256'] = hashlib.sha256(script.read_bytes()).hexdigest()
    cli['actions'] = [
        dict(name='run', requires=['model', 'git']),
        dict(name='verify', requires=['git']),
        dict(name='info', requires=[]),
    ]
    return data


def test_action_matching_never_promotes_the_whole_cli(package, actions):
    write(package / 'interverse.json', actions)
    for args, statuses in [
        ([], ['unknown'] * 3),
        (['--no-capabilities'], ['missing', 'missing', 'matched']),
        (['--capability', 'git'], ['missing', 'matched', 'matched']),
        (['--capability', 'git', '--capability', 'model'], ['matched'] * 3),
    ]:
        result = inspect(package, *args)
        assert result['schema'] == 'interverse.inspection/v2'
        cli, skill = result['operations']
        assert skill['status'] == 'unknown' and 'actions' not in skill
        assert cli['status'] == 'not-assessed' and cli['requires'] is None
        assert cli['matched'] == cli['missing'] == []
        assert cli['sha256'] == actions['operations'][0]['sha256']
        assert [a['name'] for a in cli['actions']] == ['run', 'verify', 'info']
        assert [a['status'] for a in cli['actions']] == statuses
    assert cli['actions'][0]['matched'] == ['git', 'model']
    assert not (package / 'scripts/draft.ran').exists()


@pytest.mark.parametrize('rows, error', [
    ([], 'invalid-manifest'), ({}, 'invalid-manifest'), ([None], 'invalid-manifest'),
    ([dict(name=f'a{i}', requires=[]) for i in range(17)], 'invalid-manifest'),
    ([dict(name='run', requires=['git']), dict(name='run', requires=[])], 'duplicate-action'),
    ([dict(name='run', requires=[], argv=['launch'])], 'invalid-manifest'),
    ([dict(name='--execute', requires=[])], 'invalid-slug'),
    ([dict(name='run')], 'invalid-manifest'),
    ([dict(name='run', requires=['git', 'git'])], 'duplicate-capability'),
    ([dict(name='run', requires=[False])], 'invalid-slug'),
    ([dict(name='run', requires=[f'a{i}' for i in range(65)])], 'invalid-manifest'),
])
def test_invalid_actions_cannot_fall_back_to_native(package, actions, rows, error):
    native(package)
    actions['operations'][0]['actions'] = rows
    write(package / 'interverse.json', actions)
    result = inspect(package, rc=1)
    assert 'operations' not in result and result['error'] == error


@pytest.mark.parametrize('fault', [
    'v1', 'skill', 'requires', 'missing-pin', 'uppercase', 'stale', 'wrong-type', 'orphan-pin',
])
def test_action_shape_and_pin_are_strict(package, actions, fault):
    native(package)
    cli, skill = actions['operations']
    if fault == 'v1':
        actions['schema'] = 'interverse.package/v1'
    elif fault == 'skill':
        skill.update(actions=cli['actions'], sha256=hashlib.sha256((package / skill['path']).read_bytes()).hexdigest())
    elif fault == 'requires':
        cli['requires'] = []
    elif fault == 'missing-pin':
        del cli['sha256']
    elif fault == 'uppercase':
        cli['sha256'] = cli['sha256'].upper()
    elif fault == 'stale':
        (package / cli['path']).write_text('print("replacement")')
    elif fault == 'wrong-type':
        cli['sha256'] = 1
    elif fault == 'orphan-pin':
        del cli['actions']
    write(package / 'interverse.json', actions)
    result = inspect(package, rc=1)
    assert 'operations' not in result
    assert result['error'] == ('digest-mismatch' if fault == 'stale' else 'invalid-manifest')


def test_sylveste_checkout_stays_clean_after_clavain_observation(tmp_path):
    env = dict(PATH=os.environ['PATH'], HOME=str(tmp_path),
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=tmp_path, env=env,
                                       text=True, timeout=10)

    git('init', '-q')
    decisions = tmp_path / '.clavain/decisions'
    decisions.mkdir(parents=True)
    tracked = decisions / 'tracked'
    tracked.write_text('existing\n')
    git('add', '.clavain/decisions/tracked')
    shutil.copyfile(ROOT / '.gitignore', tmp_path / '.gitignore')
    git('add', '.gitignore')
    git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
        'commit', '-qm', 'Start clean')
    # The Clavain observer deliberately makes its own ignore file visible.
    (decisions / '.gitignore').write_text('*\n!.gitignore\n')
    (decisions / '2026-01-01.jsonl').write_text('{}\n')
    assert not git('status', '--porcelain', '--untracked-files=all')

    tracked.write_text('edited\n')
    (tmp_path / '.clavain/note').touch()
    nested = tmp_path / 'sample/.clavain/decisions'
    nested.mkdir(parents=True)
    (nested / 'note').touch()
    assert set(git('status', '--porcelain', '--untracked-files=all').splitlines()) == {
        ' M .clavain/decisions/tracked', '?? .clavain/note', '?? sample/.clavain/decisions/note'}


def test_pinned_clavain_package(tmp_path):
    repo = os.environ.get('SYLVESTE_TEST_CLAVAIN')
    if not repo:
        pytest.skip('set SYLVESTE_TEST_CLAVAIN to a trusted repository containing the pinned commit')
    commit = 'f3be8809cd3c398fe43a7e4bf6212da7cf8bc0c2'
    root = tmp_path / 'pkg'
    script = root / 'scripts/commit-subject.py'
    script.parent.mkdir(parents=True)
    env = dict(PATH=os.environ['PATH'], HOME=str(tmp_path), GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0', GIT_NO_LAZY_FETCH='1')
    code = subprocess.check_output(['git', '-C', repo, '--no-replace-objects', 'show',
                                    f'{commit}:scripts/commit-subject.py'], env=env, timeout=10)
    assert hashlib.sha256(code).hexdigest() == '33ecf2f2b540b54fd17a3cec13bb0d88b107fc96731d7b03460d234976ea6b83'
    script.write_bytes(code)
    shutil.copyfile(EXAMPLE.parent / 'commit-subject.template.json', root / 'interverse.json')
    cli, = inspect(root, '--capability', 'git', '--capability', 'python3',
                   '--capability', 'posix-checkout')['operations']
    by_name = {a['name']: a for a in cli['actions']}
    assert by_name['diagnose']['status'] == by_name['verify']['status'] == 'matched'
    assert by_name['run']['status'] == 'missing'
    assert by_name['run']['missing'] == ['explicit-generator', 'writable-output']

    project = tmp_path / 'project'
    subprocess.run(['git', 'init', '-q', project], env=env, check=True)
    (project / 'example').write_text('sample\n')
    subprocess.run(['git', 'add', 'example'], env=env, cwd=project, check=True)
    subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                    'commit', '-qm', 'Add example'], env=env, cwd=project, check=True)

    def invoke(*args, rc=0):
        p = subprocess.run([sys.executable, '-I', script, *args], cwd=project, env=env,
                           capture_output=True, timeout=10)
        assert p.returncode == rc, (p.stdout, p.stderr)
        result = json.loads(p.stdout)
        assert result['acceptance'] is False
        return result

    assert invoke('diagnose')['generator'] == 'unknown'
    bundle = tmp_path / 'bundle'
    draft = ['run', '--project', 'sample', '--out', bundle]
    assert invoke(*draft, rc=1)['status'] == 'unverified'
    generator = tmp_path / 'generator'
    generator.write_text('#!/bin/sh\necho Add example\n')
    generator.chmod(0o700)
    receipt = invoke(*draft, '--', generator)
    assert invoke(*draft, '--', generator, rc=1)['reason'] == 'output-unavailable'
    generator.unlink()
    verify = ['verify', '--project', 'sample', '--bundle', bundle]
    run_id, pin = receipt['run_id'], receipt['pin']
    proof = invoke(*verify, '--run', run_id, '--pin', pin)
    assert proof['status'] == 'verified' and proof['open_gates'] == receipt['open_gates']
    # Change a hex digit while preserving UUID version and digest shape.
    wrong_id = ('1' if run_id[0] == '0' else '0') + run_id[1:]
    wrong_pin = ('1' if pin[0] == '0' else '0') + pin[1:]
    for identity, digest in [(wrong_id, pin), (run_id, wrong_pin)]:
        rejected = invoke(*verify, '--run', identity, '--pin', digest, rc=1)
        assert rejected['status'] == 'unverified' and rejected['reason'] == 'invalid-evidence'

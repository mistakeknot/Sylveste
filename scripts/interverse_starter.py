#!/usr/bin/env python3
"""Stage the two fixed subject examples in a new private directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

EXAMPLES = 'examples/interverse-package/'
VERIFIER = 'scripts/commit-subject.py'
TEMPLATE = 'commit-subject/interverse.json'
CHECK = 'check-subject/'
# Destinations and input paths are fixed here, never supplied by a manifest.
FILES = (
    ('Sylveste', 'scripts/interverse_package.py', 'interverse_package.py', 262144),
    ('Sylveste', 'LICENSE', 'LICENSES/Sylveste', 65536),
    ('Sylveste', EXAMPLES + CHECK + 'interverse.json', CHECK + 'interverse.json', 65536),
    ('Sylveste', EXAMPLES + CHECK + 'scripts/check-subject.py', CHECK + 'scripts/check-subject.py', 262144),
    ('Sylveste', EXAMPLES + CHECK + 'skills/check-subject/SKILL.md', CHECK + 'skills/check-subject/SKILL.md', 262144),
    ('Sylveste', EXAMPLES + 'commit-subject.template.json', TEMPLATE, 65536),
    ('Clavain', 'LICENSE', 'LICENSES/Clavain', 65536),
    ('Clavain', VERIFIER, 'commit-subject/' + VERIFIER, 262144),
)


class Invalid(ValueError):
    pass


def read(root, relative, limit):
    path = root
    for part in relative.split('/'):
        path = path / part
        if path.is_symlink():
            raise Invalid('linked-input')
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
        raise Invalid('invalid-file')
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) != info.st_size:
        raise Invalid('changed-file')
    return data


def preflight(roots):
    contents, files = {}, {}
    for name, source, dest, limit in FILES:
        data = read(roots[name], source, limit)
        contents[dest] = data
        files[dest] = dict(source=name + '/' + source, sha256=hashlib.sha256(data).hexdigest())

    template = json.loads(contents[TEMPLATE].decode('utf-8'))
    op, = template['operations']
    if (template['schema'] != 'interverse.package/v2' or op['kind'] != 'cli'
            or op['path'] != VERIFIER or op['slug'] != 'commit-subject'):
        raise Invalid('unexpected-template')
    if op['sha256'] != files['commit-subject/' + VERIFIER]['sha256']:
        raise Invalid('digest-mismatch')
    return contents, files


def stage(clavain, out):
    roots = {'Clavain': clavain, 'Sylveste': Path(__file__).absolute().parents[1]}
    if any(root.is_symlink() or not root.is_dir() for root in roots.values()):
        raise Invalid('invalid-source')
    parent = out.parent.resolve(strict=True)
    if any(root.samefile(p) for root in roots.values() for p in (parent, *parent.parents)):
        raise Invalid('inside-source')
    contents, files = preflight(roots)
    # The parent and sources must be trusted and stationary during staging.
    # Never overwrite or recursively clean up a caller-selected path.
    out = parent / out.name
    out.mkdir(mode=0o700)
    for dest, data in contents.items():
        path = out / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(data)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clavain', type=Path, required=True, help='trusted Clavain source directory')
    parser.add_argument('--out', type=Path, required=True, help='new directory outside both sources')
    args = parser.parse_args()
    report = dict(schema='interverse.starter/v1', permission=False, accepted=False)
    if os.name != 'posix':
        print(json.dumps(dict(report, error='unsupported-platform')))
        return 2
    try:
        report['files'] = stage(args.clavain, args.out)
    except Invalid as exc:
        report['error'] = str(exc)
    except (KeyError, ValueError, TypeError, RecursionError):
        report['error'] = 'invalid-template'
    except FileExistsError:
        report['error'] = 'destination-exists'
    except (OSError, RuntimeError):
        report['error'] = 'filesystem-error'
    print(json.dumps(report, sort_keys=True))
    return int('error' in report)


if __name__ == '__main__':
    sys.exit(main())

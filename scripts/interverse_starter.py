#!/usr/bin/env python3
"""Stage the subject examples or check a copy against an independent digest."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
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


def kit_digest(digests):
    encoded = json.dumps(digests, sort_keys=True, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(b'interverse.starter.kit/v1\n' + encoded).hexdigest()


def inspect_copy(root):
    if root.is_symlink() or not root.is_dir():
        raise Invalid('invalid-root')
    # Compare the actual directory entries, even on case-insensitive volumes.
    # Each branch is bounded by FILES. Never walk an unknown directory.
    layout = {}
    for _, _, dest, limit in FILES:
        branch = layout
        *parents, name = dest.split('/')
        for parent in parents:
            branch = branch.setdefault(parent, {})
        branch[name] = limit

    digests = {}

    def visit(directory, expected):
        with os.scandir(directory) as entries:
            for entry in entries:
                spec = expected.pop(entry.name, None)
                if spec is None:
                    raise Invalid('unexpected-entry')
                if isinstance(spec, dict):
                    if not entry.is_dir(follow_symlinks=False):
                        raise Invalid('invalid-directory')
                    visit(Path(entry.path), spec)
                else:
                    if not entry.is_file(follow_symlinks=False):
                        raise Invalid('invalid-file')
                    dest = Path(entry.path).relative_to(root).as_posix()
                    digests[dest] = hashlib.sha256(read(root, dest, spec)).hexdigest()
        if expected:
            raise Invalid('missing-entry')

    visit(root, layout)
    return kit_digest(digests)


def check(root, expected):
    report = dict(schema='interverse.starter-check/v1', permission=False, accepted=False,
                  status='invalid')
    if os.name != 'posix':
        print(json.dumps(dict(report, error='unsupported-platform')))
        return 2
    try:
        actual = inspect_copy(root)
    except Invalid as exc:
        report['error'] = str(exc)
    except (OSError, ValueError, RuntimeError):
        report['error'] = 'filesystem-error'
    else:
        if actual == expected:
            report.update(status='matched', kit_sha256=actual)
        else:
            report.update(status='mismatch', error='digest-mismatch')
    print(json.dumps(report, sort_keys=True))
    return int('error' in report)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Do not echo arbitrary arguments or private filesystem paths.
        self.exit(2, 'Use --clavain DIR --out NEW or --check DIR --expect-sha256 HEX.\n')


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--clavain', type=Path, help='trusted Clavain source directory')
    mode.add_argument('--check', action='append', metavar='DIR', help='read-only comparison of a staged copy')
    parser.add_argument('--out', type=Path, help='new directory outside both sources')
    parser.add_argument('--expect-sha256', action='append', metavar='HEX', help='trusted kit digest')
    args = parser.parse_args()
    if args.check:
        if (len(args.check) != 1 or not args.check[0] or args.out is not None
                or len(args.expect_sha256 or []) != 1
                or not re.fullmatch('[0-9a-f]{64}', args.expect_sha256[0])):
            parser.error('invalid check arguments')
        return check(Path(args.check[0]), args.expect_sha256[0])
    if args.out is None or args.expect_sha256 is not None:
        parser.error('invalid staging arguments')
    report = dict(schema='interverse.starter/v1', permission=False, accepted=False)
    if os.name != 'posix':
        print(json.dumps(dict(report, error='unsupported-platform')))
        return 2
    try:
        report['files'] = stage(args.clavain, args.out)
        report['kit_sha256'] = kit_digest({name: row['sha256'] for name, row in report['files'].items()})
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

#!/usr/bin/env python3
"""Inspect one local Interverse package. Never import or launch package code."""
import argparse
import hashlib
import json
import os
import re
import stat
import sys

SCHEMA = 'interverse.package/v1'
SLUG = re.compile(r'[a-z][a-z0-9_-]{0,62}')
VERSION = re.compile(r'[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}')
DENIED = dict(permission=False, accepted=False)


class Invalid(ValueError):
    pass


def require(ok, code='invalid-manifest'):
    if not ok:
        raise Invalid(code)


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items), 'duplicate-key')
    return obj


def read(root, path, limit, optional=False):
    """Descend only through canonical, validated components under an open directory."""
    parent = os.dup(root)
    try:
        parts = path.split('/')
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(parts[-1], flags, dir_fd=parent), 'rb') as stream:
            info = os.fstat(stream.fileno())
            require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, 'invalid-file')
            data = stream.read(limit + 1)
            require(len(data) == info.st_size, 'changed-file')
            return data
    except FileNotFoundError:
        if optional:
            return None
        raise Invalid('missing-operation') from None
    except OSError:
        raise Invalid('unreadable-file') from None
    finally:
        os.close(parent)


def manifest(root, path):
    raw = read(root, path, 65536, optional=True)
    if raw is None:
        return None
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise Invalid('invalid-json') from None
    require(isinstance(doc, dict))
    return doc


def slug(value):
    require(isinstance(value, str) and SLUG.fullmatch(value), 'invalid-slug')
    return value


def identity(doc, key):
    name = slug(doc.get(key))
    version = doc.get('version')
    require(isinstance(version, str) and VERSION.fullmatch(version), 'invalid-version')
    return dict(id=name, version=version)


def native_candidates(doc):
    skills = doc.get('skills', [])
    if isinstance(skills, str):
        skills = [skills]
    require(isinstance(skills, list) and len(skills) <= 128, 'invalid-skills')
    result = []
    for entry in skills:
        require(isinstance(entry, str))
        parts = entry.removeprefix('./').rstrip('/').split('/')
        if parts == ['skills']:
            continue  # No explicit candidate. Do not enumerate the directory.
        require(len(parts) == 2 and parts[0] == 'skills', 'invalid-skill-path')
        name = slug(parts[1])
        result.append(dict(kind='skill', slug=name, path=f'skills/{name}/SKILL.md'))
    return result


def operation(root, entry, offered, native):
    required = {'kind', 'slug', 'path'}
    require(isinstance(entry, dict) and required <= entry.keys() <= required | {'requires'})
    name = slug(entry['slug'])
    kind, path = entry['kind'], entry['path']
    require(kind in ('skill', 'cli'))
    allowed = ([f'skills/{name}/SKILL.md'] if kind == 'skill'
               else [f'scripts/{name}.py', f'scripts/{name}.sh'])
    require(path in allowed, 'invalid-operation-path')
    needs = None
    if 'requires' in entry:
        values = entry['requires']
        require(isinstance(values, list) and len(values) <= 64)
        needs = sorted({slug(value) for value in values})
        require(len(needs) == len(values), 'duplicate-capability')
    matched, missing = [], []
    status = 'not-assessed' if native else 'unknown'
    if needs is not None and offered is not None:
        matched = [value for value in needs if value in offered]
        missing = [value for value in needs if value not in offered]
        status = 'missing' if missing else 'matched'
    content = read(root, path, 262144)
    return dict(kind=kind, slug=name, path=path, sha256=hashlib.sha256(content).hexdigest(),
                requires=needs, status=status, matched=matched, missing=missing)


def inspect(root, offered):
    neutral = manifest(root, 'interverse.json')
    native = manifest(root, '.claude-plugin/plugin.json')
    require(neutral is not None or native is not None, 'no-manifest')
    if neutral is not None:
        require(set(neutral) == {'schema', 'id', 'version', 'operations'} and neutral['schema'] == SCHEMA)
        package = identity(neutral, 'id')
        if native is not None:
            require(identity(native, 'name') == package, 'identity-conflict')
        entries = neutral['operations']
        require(isinstance(entries, list) and 1 <= len(entries) <= 128)
    else:
        package = identity(native, 'name')
        entries = native_candidates(native)
    operations = [operation(root, entry, offered, neutral is None) for entry in entries]
    require(len({(op['kind'], op['slug']) for op in operations}) == len(entries), 'duplicate-operation')
    return dict(**DENIED, schema='interverse.inspection/v1', package=package, operations=operations,
                source='native-fallback' if neutral is None else 'neutral')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, help='one unpacked local package directory')
    parser.add_argument('--json', action='store_true', help='emit JSON (the default)')
    capabilities = parser.add_mutually_exclusive_group()
    capabilities.add_argument('--capability', action='append', help='one available capability, repeatable')
    capabilities.add_argument('--no-capabilities', action='store_true', help='explicitly supply an empty set')
    args = parser.parse_args()
    if not all(hasattr(os, name) for name in ('O_NOFOLLOW', 'O_NONBLOCK', 'O_DIRECTORY')) or os.open not in os.supports_dir_fd:
        print(json.dumps(dict(**DENIED, error='unsupported-platform')))
        return 2
    if args.capability and not all(SLUG.fullmatch(item) for item in args.capability):
        print(json.dumps(dict(**DENIED, error='invalid-capability')))
        return 2
    try:
        offered = set() if args.no_capabilities else None
        if args.capability:
            offered = set(args.capability)
        root = os.open(os.path.normpath(args.root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            result = inspect(root, offered)
        finally:
            os.close(root)
    except Invalid as exc:
        print(json.dumps(dict(**DENIED, error=str(exc))))
        return 1
    except OSError:
        print(json.dumps(dict(**DENIED, error='root-unavailable')))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())

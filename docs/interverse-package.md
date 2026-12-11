# Inspect a portable Interverse package

A package can describe a skill, a command or both in a single
`interverse.json`. It needs no host manifest, model account or broker.
Inspection reads local files and prints JSON. It never installs, imports or
runs an operation.

## Try the example

From a Sylveste checkout, use Python 3.9 or newer on macOS or Linux.

```sh
pkg=examples/interverse-package/check-subject
python3 -I scripts/interverse_package.py --root "$pkg" --capability read-files
```

The [sample manifest](../examples/interverse-package/check-subject/interverse.json)
declares two ways to check a draft. An agent that can read files can follow
the skill. The CLI also needs Python on the target host. If you trust the
example, run it yourself with a draft on standard input.

```sh
printf '%s\n' 'Document the local workflow' | python3 -I "$pkg/scripts/check-subject.py"
```

## Declare an operation

Use `schema` equal to `interverse.package/v1`, a package `id`, a nonempty
`version` and an `operations` array with 1 to 128 entries. Each entry names
a `kind`, a `slug` and a `path`. The pair of kind and slug must be unique.
Paths are relative to the package root.

| Kind | Accepted path |
| --- | --- |
| `skill` | `skills/<slug>/SKILL.md` |
| `cli` | `scripts/<slug>.py` or `scripts/<slug>.sh` |

An operation may declare up to 64 distinct capability names in `requires`.
Package IDs, slugs and capabilities start with a lowercase ASCII letter.
Use lowercase letters, digits, underscores or hyphens for the rest, up to
63 characters total. Keep the manifest within 64 KiB and each operation
file within 256 KiB. Use regular files in a stationary, trusted checkout.
The inspector rejects symbolic links within the package, duplicate keys
and unknown neutral fields.

## Read the result

Supply each available capability with `--capability`. Use
`--no-capabilities` for a host known to have none. Missing information is
different from an explicit empty list.

| Operation status | Meaning |
| --- | --- |
| `matched` | The supplied set contains every declared requirement. |
| `missing` | The `missing` list identifies unmet requirements. |
| `unknown` | The package omitted requirements or the caller supplied no set. |
| `not-assessed` | A native manifest lists this skill without portable requirements. |

A match compares declarations. Each operation includes a SHA-256 digest of
the entry file only. Neither the digest nor the status establishes trust.
`permission` and `accepted` are always false. The host and its policy retain
control of execution, model eligibility and review.

An inspection exits 0 on a valid report even with missing capabilities.
Exit 1 means package validation failed. Exit 2 means a usage error, an
unavailable root or missing platform support.

## Existing native packages

When the neutral file is absent, the inspector reads the name, version and
explicit skill directories in `.claude-plugin/plugin.json`. A declaration
of the whole skills folder yields no individual candidates. It makes no
inference from hooks or commands. If both manifests exist, name and version
must agree. A bad neutral manifest blocks fallback. Native installation,
inventory and [marketplace publication](canon/plugin-standard.md) keep their
existing requirements.

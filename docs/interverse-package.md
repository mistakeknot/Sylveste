# Inspect a portable Interverse package

A package can describe a skill, a command or both in a single
`interverse.json`. It needs no host manifest, model account or broker.
Inspection reads local files and prints JSON. It never installs, imports or
runs an operation.

## Stage the offline starter

Use Python 3.9 or newer on macOS or Linux. Start in a trusted Sylveste
checkout. Set `CLAVAIN` to a trusted local copy of
[Clavain at this revision](https://github.com/mistakeknot/Clavain/tree/68d905395e741e0552b1409c271fac8bd75bf736).
Keep both sources and the output parent stationary during the copy.
Choose a new directory outside both source trees and your project.

```sh
kit="$(mktemp -d)/starter"
python3 -I scripts/interverse_starter.py --clavain "${CLAVAIN:?}" --out "$kit"
```

The command copies eight files, including the inspector, two example packages
and both licenses. It checks the Clavain command against the template digest
before writing. It prints relative source names and SHA-256 digests as JSON.
It never downloads files, starts a model or activates a skill. A successful
copy grants no permission to run code. Review the sources first.

An existing destination is always refused. If a write fails, leave the partial
directory unused. To retry or upgrade, choose a fresh destination. Keep the
previous directory until the replacement works. The staged copy needs neither
source checkout. You can move it to another machine and compare its bytes
against the original inventory.

Inspect both packages. These commands describe the capabilities you offer.
With the three listed for `commit-subject`, you can diagnose and verify.
Drafting also needs an explicit generator and a writable output directory.

```sh
python3 -I "$kit/interverse_package.py" --root "$kit/commit-subject" \
  --capability git --capability python3 --capability posix-checkout
python3 -I "$kit/interverse_package.py" --root "$kit/check-subject" \
  --capability python3 --capability read-files
```

In the same shell, change to the root of the clean Git project you want to
describe. Use a nonempty commit with its parents available. Set `GENERATOR`
to an absolute path to a trusted local executable that reads a prompt on
stdin and writes the full draft to stdout. Add any required arguments after
the executable. The generator sees changed paths and runs with your permissions.
Apply any network restrictions separately.

```sh
tool="$kit/commit-subject/scripts/commit-subject.py"
python3 -I "$tool" diagnose
bundle="$(mktemp -d)/draft"
python3 -I "$tool" run --project example --out "$bundle" \
  --gate independent-ci --gate maintainer --gate host-acceptance --gate signing --gate release \
  -- "${GENERATOR:?}"
```

Save the returned `run_id` and `pin` independently of the private bundle.
Set `RUN_ID` and `PIN` from those saved values. Keep the same project name.

```sh
python3 -I "$tool" verify --project example --bundle "$bundle" \
  --run "${RUN_ID:?}" --pin "${PIN:?}"
python3 -I "$kit/check-subject/scripts/check-subject.py" < "$bundle/subject.txt"
```

For a second host, transfer the bundle privately. Use the same clean revision,
set the paths for that host and append `--relocated` to the verify command.
The result `verified-copy` preserves the source identity and open gates. It
cannot resume a run. The separate style check exits 1 for an invalid subject.
An agent with file access can also read
`check-subject/skills/check-subject/SKILL.md` under the staged directory.
See the [standalone guide](https://github.com/mistakeknot/Clavain/blob/68d905395e741e0552b1409c271fac8bd75bf736/docs/standalone.md)
for local model examples and the limits of verification.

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
If the package directory is a symlink, check its target independently
and pass the trusted directory itself as `--root`.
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

## Check individual CLI actions

To assemble just the command package manually, follow the steps below.
You can verify a Clavain draft with Git and Python on a clean checkout.
Only drafting needs a generator. To compare the requirements, start in
the Sylveste root. Set `CLAVAIN` to a trusted Git repository containing
[this Clavain revision](https://github.com/mistakeknot/Clavain/tree/f3be8809cd3c398fe43a7e4bf6212da7cf8bc0c2).
The [template](../examples/interverse-package/commit-subject.template.json)
pins the script from that revision.

```sh
set -eu
rev=f3be8809cd3c398fe43a7e4bf6212da7cf8bc0c2
pkg="$(mktemp -d)/pkg"
mkdir -p "$pkg/scripts"
git -C "${CLAVAIN:?}" --no-replace-objects show "$rev:scripts/commit-subject.py" > "$pkg/scripts/commit-subject.py"
cp examples/interverse-package/commit-subject.template.json "$pkg/interverse.json"
python3 -I scripts/interverse_package.py --root "$pkg" \
  --capability git --capability python3 --capability posix-checkout
```

Read `operations[0].actions` in the JSON. The `diagnose` and `verify`
actions match. The `run` action lacks `explicit-generator` and
`writable-output`. The inspector takes the offered capabilities on trust.
The command above only reads the package.

Here `python3` means Python 3.9 or newer. The example assumes a trusted,
clean POSIX checkout with stable directory identifiers and a nonempty
change. To check those conditions, review the script and run
`python3 -I "$pkg/scripts/commit-subject.py" diagnose` from the project.
Verification still needs the private bundle, project name, original run ID
and independently supplied pin. Drafting needs an explicitly chosen local
generator and a new output directory outside the checkout. See the
[workflow guide](https://github.com/mistakeknot/Clavain/blob/f3be8809cd3c398fe43a7e4bf6212da7cf8bc0c2/docs/standalone.md)
for both commands. No broker is required. Verification checks the evidence.
To check writing style, run the separate `check-subject` example on the draft.
A draft with multiple lines can pass verification and fail the style check.

Sylveste reserves the root `.clavain/decisions/` directory for local Clavain
records. Git ignores new files there, including the observer's own ignore
file, so recording a decision leaves a clean checkout ready for the next
verification. Keep source files out of this directory. Staging a new file
there requires `git add -f`. Save any records you need outside the checkout
before a cleanup that removes ignored files (`git clean -X`).

### Action declarations

`interverse.package/v2` produces `interverse.inspection/v2`. It accepts
ordinary v1 operations. A CLI may replace its `requires` field with **both**
of the following fields.

- `sha256` is the entry file digest as 64 lowercase hexadecimal digits.
  A different file fails inspection with `digest-mismatch`.
- `actions` contains 1 to 16 objects. Each has exactly a unique `name`
  following the slug rules and a `requires` array following the capability
  rules. An empty array declares no requirements. Names are labels only.
  The format has no arguments, shell commands or environment settings.

The CLI itself reports `not-assessed`. Each action reports its own
`requires`, `matched`, `missing` and `status`. Omitted host capabilities
leave even an action with no requirements `unknown`. A supplied empty
set matches only actions with no requirements. V1 and native reports
keep the original schema. A digest match alone establishes neither
publisher identity nor permission to execute.

## Existing native packages

When the neutral file is absent, the inspector reads the name, version and
explicit skill directories in `.claude-plugin/plugin.json`. A declaration
of the whole skills folder yields no individual candidates. It makes no
inference from hooks or commands. If both manifests exist, name and version
must agree. A bad neutral manifest blocks fallback. Native installation,
inventory and [marketplace publication](canon/plugin-standard.md) keep their
existing requirements.

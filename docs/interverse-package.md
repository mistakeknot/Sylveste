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
parent=$(mktemp -d) || exit 1
kit="$parent/starter"
python3 -I scripts/interverse_starter.py --clavain "${CLAVAIN:?}" --out "$kit"
```

The command copies eight files, including the inspector, two example packages
and both licenses. It checks the Clavain command against the template digest
before writing. It prints relative source names, individual SHA-256 digests
and one `kit_sha256` value as JSON. Keep that value separately from the kit.
It never downloads files, starts a model or activates a skill. A successful
copy grants no permission to run code. Review the sources first.

An existing destination is always refused. If a write fails, leave the partial
directory unused. To retry, choose a fresh destination. The staged copy needs
neither source checkout.

### Check a copy or an upgrade

Use a trusted copy of `scripts/interverse_starter.py` obtained independently
of the kit. The script works on its own. On the receiving host set `kit`
to the directory you received, `CHECKER` to the trusted script and
`KIT_SHA256` to the 64 lowercase hexadecimal characters from the original
staging receipt. Keep the kit in a private directory. Stop all changes to
it and its ancestors during the check, including writes through hard links.

```sh
python3 -I "${CHECKER:?}" --check "${kit:?}" --expect-sha256 "${KIT_SHA256:?}"
```

Require exit zero and `status` equal to `matched` before using the copy.
The check reads exactly the eight expected files, including the two licenses.
It refuses extra entries such as a README inside the kit, missing entries,
wrong case, symlinks at the root or below it, and special files. It never
imports or executes the checked code. A byte mismatch returns `mismatch`
and an unreadable or unexpected layout returns `invalid`. Both exit 1.
Bad arguments exit 2. A match covers the file names and bytes only.
It cannot establish origin, permissions, model identity or approval.

For an upgrade, stage a new sibling directory and check it against its own
independently saved digest. Try the checks below there before switching your
`kit` variable. Keep the old directory and its digest. To roll back, check
the old directory against its old digest and select that path again.
Neither operation edits a profile or activates a skill.

For an earlier trusted staging receipt, map each key in `files` to the
corresponding `sha256` string. Encode that object as compact JSON with
sorted keys and no whitespace. Hash the ASCII bytes of
`interverse.starter.kit/v1`, one LF byte and the JSON, with no final LF,
using SHA-256. The kit digest and the draft bundle pin serve different checks.

### Build a single file for another host

After checking the starter, you can carry both commands in one Python
archive. Use a new output path outside the kit and the project. The build
directory must support hard links. From the trusted Sylveste checkout, run

```sh
app="${parent:?}/subject.pyz"
python3 -I -S scripts/build_subject_app.py "${kit:?}" "$app"
```

The builder checks the hashes of the two commands, the skill and both
licenses. It packages those five files with a fixed launcher. It never
executes kit code or overwrites an existing output. The archive needs no
extraction, model weights or host configuration. Keep the original kit if
you want to inspect its package manifests.

Compare the printed `sha256` with the expected archive digest. For this
revision the digest is
`a0b98c2acb5e17d35a93f9f953514c80a08b3ea292cf095dc524c4bb954814f9`.
On each host, set `app` to the archive's absolute path and `expected` to the
digest from a trusted source independent of the transfer. Check the whole
file before running it. Keep it and its parent directory unchanged during use.

```sh
python3 -I -S -c '
import hashlib, sys
from pathlib import Path
sys.exit(hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest() != sys.argv[2])
' "${app:?}" "${expected:?}" && python3 -I -S -B "$app" --list
```

Stop on failure. Expect `diagnose`, `run`, `verify` and `check`. The first
three accept the same arguments as the draft command below. Use `--skill`
to read the instructions or `check --batch` to check an array of drafts.
Only `run` needs a generator. Try these commands in a clean checkout.

```sh
python3 -I -S -B "$app" diagnose
printf '%s\n' 'Document the handoff' | python3 -I -S -B "$app" check
```

To verify a private draft on another host, use the same clean revision
and project name. Obtain the original run ID and packet pin independently
of the bundle. The archive digest and packet pin cover different files.

```sh
python3 -I -S -B "$app" verify --project example --bundle "${bundle:?}" \
  --run "${RUN_ID:?}" --pin "${PIN:?}" --relocated
```

Expect `verified-copy`, `acceptance` false and the original open gates.
This checks the evidence. Review the draft against the change before use.
A passing style check cannot establish accuracy or approve a commit.

### Inspect and use the kit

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

With no arguments the checker reads one draft and returns `{"valid": true}`
or `{"valid": false}` with exit 0 or 1 respectively. Starting in version
`1.1.0`, the only other supported invocation takes a single `--batch`
flag. Unexpected arguments return `{"error": "usage"}` and exit 2.

### Check several subjects in one call

Use the trusted `check-subject` package at version `1.1.0`. Check the
version in the inspector's `package` field and the kit digest first.
Version `1.0.0` ignores flags and can report success for an entire JSON
array read as a single line. Always check the response shape and exit code.
The manifest schema stays at `interverse.package/v1`.

From the staged kit set `pkg="$kit/check-subject"`. With the example
checkout, keep the `pkg` setting above. Supply a UTF-8 JSON array of
1 to 1,024 strings on standard input, up to 65,536 bytes including whitespace.

```sh
printf '%s\n' '["Document setup", "Fix."]' | python3 -I "$pkg/scripts/check-subject.py" --batch
```

This example exits 1 and prints the following object.

```json
{"VERDICT": [true, false], "failures": {"2": "final_period"}}
```

Each boolean corresponds to one input string in order. Failure keys are
one-based positions as strings. Exit 0 means all passed. Exit 1 means at
least one failed. Both return the complete result, including an empty
`failures` object when all pass. Exit 2 returns only an `error` code for
invalid arguments or input. Keep that separate from a failed style check.
The checker reports `invalid_json` for a leading byte order mark or
nesting beyond 16 containers, even
on Python versions that can parse deeper input. Brackets inside a draft
do not count. Use the command output directly for repeatable decisions.
A style result grants no approval to commit.

Both modes use Python's `splitlines()`. A single trailing line break is
allowed. An empty string or more than one line gives `not_one_line`.
After stripping surrounding whitespace, a blank line gives `empty`.
More than 72 Unicode code points gives `over_72` and a final period gives
`final_period`. If both apply, the reason is `over_72, final_period`.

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

# harness-tools

Small Rust tools for the harness repo. One binary, `harness-tools`.

## audit (the leak fence)

```
harness-tools audit [PATH] [--rev REV] [--root DIR] [--denylist FILE]
                    [--no-denylist] [--require-denylist] [--skip-file FILE] [--no-skip-file]
```

| Scope | How |
|---|---|
| default | the files `git ls-files` lists in `--root` (default `.`) |
| `PATH` | that file, or every file under that directory |
| `--rev REV` | the committed tree of `REV`: what a push sends (used by `.githooks/pre-push`) |

Exit code: 0 clean, 1 findings, 2 setup error. Output is one `file:line: rule` per finding.
The matched text is never printed, because it may be a live secret. Line 0 means the file
path itself is the problem.

### Generic rules (compiled in)

`email` (not a placeholder), `phone`, `whatsapp-jid`, `slack-token`, `slack-id`,
`github-token`, `atlassian-token`, `google-api-key`, `google-access-token`,
`google-oauth-secret`, `api-key-sk`, `aws-key`, `private-key`, `secret-json-field`,
`drive-id`, `home-path` (absolute home directory of a real user), and three path rules:
`blocked-filename` (credential, backup and log names), `excluded-path` (known runtime
state locations) and `runtime-state-name` (`state.json`, `filter.json`, `teams.json`,
env files and similar, anywhere in the tree).

### Private denylist (names, never committed)

Names of people, employers, clients and channels cannot live in a public repo, so they sit
in a file outside it. Default location: `~/.config/harness-audit/denylist.txt`
(`XDG_CONFIG_HOME` is honoured). One term per line, `#` for comments:

| Line | Meaning |
|---|---|
| `Term` | case-insensitive whole word (`\b`), content and path |
| `cs:Term` | same, case-sensitive |
| `sub:term` | case-insensitive substring |
| `path:term` | substring, on file paths only |
| `re:pattern` | raw Rust regex |

A denylist hit prints `denylist term=N`, where N counts the term lines from 1. Look the
term up in your own file. CI can use the same list through the repo secret
`HARNESS_AUDIT_DENYLIST`; without the secret it runs the generic rules only.

### Requiring the denylist on push (opt-in)

By default `.githooks/pre-push` runs the generic rules when no private denylist file
exists. To make a machine refuse such a push, set in that clone:

```
git config harness.requireDenylist true
```

With the setting on and the denylist file missing, the hook stops the push with a
message to push from the machine that holds the denylist. Clones without the setting
behave as before.

### Skip list

`.harness-audit-skip` (repo root) lists path prefixes that are not scanned: legal files
and test fixtures for leak detectors. Keep it short and put no names in it.

A line is `PATH` (skip the path entirely) or `PATH RULE` (skip only that one rule on that
path, for example `.agent/scripts/harness_secrets.py blocked-filename`). The rule is the id
a finding prints. Content and denylist checks still run on a path with a rule-scoped line.

## pull (bring harness files into a consumer checkout)

```
harness-tools pull --source <harness checkout> --target <consumer checkout> \
                   [--manifest FILE] [--psb-owned FILE] [--apply] [--verbose]
```

The manifest (`harness-manifest.toml` at the repo root, the default) lists glob entries
(`path`, optional `dest`) and `exclude` globs. Only files git tracks in the source travel.
`*` stays inside one path segment, `**` crosses segments. `dest` replaces the literal
directory prefix of a glob (or is the destination file for an exact path); without it the
path is the same in the target.

The consumer keeps a list of paths it does not take: one glob per line, `#` comments,
default `TARGET/.harness/psb-owned.txt`. The tool fails if the list is missing. A path that
matches is skipped, whether the file exists in the target or not.

Per file that is not skipped (S = source hash, T = target hash, L = hash in the lock file
`TARGET/.harness/harness.lock.json` from the last pull):

| state | result |
|---|---|
| target missing | add |
| T equals S | unchanged (the lock records S) |
| T differs, L equals T | update (nobody edited the target since the last pull) |
| T differs, L differs or missing | conflict: not overwritten, move the edit to the harness repo |

Default is a dry run: nothing is written, not even the lock. `--apply` copies (through a
temp file and a rename) and writes the lock only when it changed, so a second run is a
no-op. Target files are never deleted. Exit 0 ok, 1 conflicts, 2 error. Output is counts and
paths, never file contents.

To hand a consumer file to the harness: copy the harness version over the consumer file by
hand, then drop its line from the psb-owned list. The next pull records the baseline.

## Build and test

```
cargo test  --manifest-path tools/harness-tools/Cargo.toml
cargo build --release --manifest-path tools/harness-tools/Cargo.toml
```

Do not set a `target-dir`. Where the machine has a shared one, it comes from the user's
cargo config.

## check (structure of the tracked tree)

```
harness-tools check [--root DIR] [--no-syntax]
```

Runs on the files `git ls-files` lists in `--root`. Output is one `file:line: message` per
finding; exit 0 clean, 1 findings, 2 setup error. Checks:

| Check | Rule |
|---|---|
| required files | README, LICENSE, AGENTS.md, CONTRIBUTING, CHANGELOG, CLAUDE.md.template, install.sh, the manifest, the audit skip list, `.claude/settings.json` |
| manifest | `harness-manifest.toml` parses and every `[[entry]]` has a `path` |
| frontmatter | `.agent/skills/*/SKILL.md` and `.claude/agents/*.md` need `name` and `description`; `.claude/commands/*.md` need `description`. Keys must start the line and carry a value |
| JSON | every tracked `.json` file parses |
| syntax | every `.sh` file passes `bash -n`; every `.py` file parses (needs `python3`, skipped with a notice if missing; `--no-syntax` skips both) |

Personal data is not checked here: `audit` does that.

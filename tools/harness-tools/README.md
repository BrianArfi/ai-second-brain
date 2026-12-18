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

### Skip list

`.harness-audit-skip` (repo root) lists path prefixes that are not scanned: legal files
and test fixtures for leak detectors. Keep it short and put no names in it.

## Build and test

```
cargo test  --manifest-path tools/harness-tools/Cargo.toml
cargo build --release --manifest-path tools/harness-tools/Cargo.toml
```

Do not set a `target-dir`. Where the machine has a shared one, it comes from the user's
cargo config.

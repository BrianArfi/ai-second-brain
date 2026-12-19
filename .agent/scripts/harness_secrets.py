#!/usr/bin/env python3
"""One place the whole harness looks for a credential.

Before this existed every skill invented its own rule: the meeting recorder
borrowed a key from the gemini-image skill's token.env, agy-bridge read only its
own folder, and a user who put GEMINI_API_KEY in .env for one of them found the
other still could not see it. Three skills, three locations, no way to guess
which.

Order, first hit wins:

  1. the process environment
  2. <workspace>/.env
  3. <workspace>/secrets.env
  4. any extra file the caller names (a skill's own token.env, kept last so an
     existing install carries on working)

Format is one KEY=value per line. `export KEY=value` is accepted, so a file that
is also sourced by a shell works unchanged. Quotes are stripped. Lines starting
with # are ignored.

Never raises and never exits. A missing credential means "this backend is
unavailable, try the next one", which is a decision for the caller to make, not
for a credential lookup to make by killing the process.
"""
import os

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         "..", ".."))

# Workspace-wide files, in order. Skill-local files are passed in by the caller.
WORKSPACE_FILES = [
    os.path.join(REPO_ROOT, ".env"),
    os.path.join(REPO_ROOT, "secrets.env"),
]


def _read_key(path, name):
    prefix = name + "="
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[7:].lstrip()
                if line.startswith(prefix):
                    return line.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return None


def search_files(extra_files=None, extra_first=None):
    """The full ordered file list, for error messages and setup output.

    `extra_first` goes ahead of the workspace files (the meeting recorder's own
    .env, which is closest to the thing being configured). `extra_files` goes
    last (legacy skill token.env files).
    """
    return list(extra_first or []) + WORKSPACE_FILES + list(extra_files or [])


def load_secret(name, default=None, extra_files=None, extra_first=None):
    val = os.environ.get(name, "").strip()
    if val:
        return val
    for path in search_files(extra_files, extra_first):
        if os.path.exists(path):
            found = _read_key(path, name)
            if found:
                return found
    return default


def where_found(name, extra_files=None, extra_first=None):
    """Which source supplied this credential, for --doctor / --setup output."""
    if os.environ.get(name, "").strip():
        return "environment"
    for path in search_files(extra_files, extra_first):
        if os.path.exists(path) and _read_key(path, name):
            return path
    return None

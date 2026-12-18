#!/usr/bin/env python3
"""SessionStart hook: bring this checkout level with origin/main.

The catching up is done by ledger_sync.rebase_onto_origin() (psb-sync under the
ledger locks): no stash, no rebase, no conflict markers. A failure is shown to
the person in plain words, because a silent one froze a checkout for a week.

Contract: always exits 0 and emits hook JSON; never blocks the session.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

GIT_TIMEOUT = 15

def repo_dir():
    # Matches session_git_sync.sh: REPO_DIR is derived from the script's own
    # location (two levels up from .claude/hooks/), NOT from CLAUDE_PROJECT_DIR
    # -- the bash version never reads that env var.
    return Path(__file__).resolve().parent.parent.parent

def run_git(args, cwd, timeout=GIT_TIMEOUT):
    """Run git with an arg list. Returns (returncode, stdout, stderr).
    On FileNotFoundError/timeout, returns (None, "", "")."""
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None, "", ""

def emit(ctx, sysmsg=None):
    payload = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": f"=== Git sync (origin/main) ===\n{ctx}",
        }
    }
    if sysmsg:
        payload["systemMessage"] = sysmsg
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    sys.exit(0)

def main():
    repo = repo_dir()
    sys.path.insert(0, str(repo / ".agent" / "scripts"))
    import ledger_sync as LS

    if not LS.on_main():
        emit("Not on main (or no git) - auto-sync skipped.")
    LS.recover_stuck_rebase()
    if not LS.psb_sync_bin():
        emit("psb-sync is not installed, so nothing was pulled. Install: "
             "cargo install --path .agent/tools/psb-sync --root ~/.local",
             "Folder kerja belum bisa sinkron otomatis di komputer ini.")
    ok, msg = LS.rebase_onto_origin()
    if not ok:
        emit(f"Sync failed: {msg}\nFix this before trusting any local file or ledger.",
             "Folder kerja gagal sinkron dengan GitHub. Minta gw beresin sebelum lanjut kerja.")
    warn = "Ada editan lokal yang kalah dari GitHub; salinannya disimpan." if "origin won" in msg else None
    emit(msg, warn)

if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)

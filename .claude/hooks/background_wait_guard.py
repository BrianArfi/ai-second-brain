#!/usr/bin/env python3
"""Stop hook: never end a turn to "wait" for a background command.

Why (30 Nov 2026): the morning update started the harvest runner with
run_in_background, said "I'll continue when it finishes" and ended the turn.
The app showed the session as idle, the Claude process exited, and the
completion notice never came back, although the runner finished fine.

Rule: while a background Bash command started in this session has no
completion notice (task-notification) and was not stopped, the turn may not
end. The model waits in the foreground instead (poll the output file in a
foreground Bash loop, max ~9.5 min per call), so the session stays "running"
and the result is read in the same turn.

Opt out for a deliberately detached job (dev server, watcher): put the
marker `# detach` in the command. Blocks once per stop attempt chain
(stop_hook_active lets the second attempt through, so a hung job never
traps the session).
"""
import json
import re
import sys
import time

MAX_AGE_S = 3 * 3600  # ignore launches older than 3 hours

def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if data.get("stop_hook_active"):
        return 0
    path = data.get("transcript_path")
    if not path:
        return 0
    launched = {}  # tool_use_id -> (description, ts)
    task_of = {}   # task id -> description
    done = set()
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.readlines()
    except Exception:
        return 0
    for raw in lines:
        try:
            ev = json.loads(raw)
        except Exception:
            continue
        msg = ev.get("message") or {}
        content = msg.get("content")
        if isinstance(content, str):
            for tid in re.findall(r"<task-id>([^<]+)</task-id>", content):
                done.add(tid.strip())
            continue
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            kind = part.get("type")
            if kind == "tool_use":
                inp = part.get("input") or {}
                if part.get("name") in ("Bash", "PowerShell") and inp.get("run_in_background"):
                    cmd = str(inp.get("command", ""))
                    if "# detach" in cmd:
                        continue
                    launched[part.get("id")] = (inp.get("description") or cmd[:60], ev.get("timestamp"))
                if part.get("name") == "TaskStop":
                    tid = (inp.get("task_id") or inp.get("shell_id") or "")
                    if tid:
                        done.add(str(tid))
            elif kind == "tool_result":
                text = part.get("content")
                if isinstance(text, list):
                    text = " ".join(str(t.get("text", "")) for t in text if isinstance(t, dict))
                text = str(text or "")
                m = re.search(r"running in background with ID: (\w+)", text)
                if m and part.get("tool_use_id") in launched:
                    task_of[m.group(1)] = launched[part.get("tool_use_id")]
            elif kind == "text":
                for tid in re.findall(r"<task-id>([^<]+)</task-id>", str(part.get("text", ""))):
                    done.add(tid.strip())

    now = time.time()
    pending = []
    for tid, (desc, ts) in task_of.items():
        if tid in done:
            continue
        if ts:
            try:
                from datetime import datetime
                age = now - datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
                if age > MAX_AGE_S:
                    continue
            except Exception:
                pass
        pending.append(f"{tid} ({desc})")
    if not pending:
        return 0
    reason = (
        "Background command still running with no completion notice: "
        + ", ".join(pending)
        + ". Do not end the turn to wait for it: the app shows the session as idle and the "
        "process can exit before the result comes back. Wait in the foreground instead: run a "
        "foreground Bash loop that polls its output or log file until it shows it finished "
        "(timeout up to 590000 ms per call, repeat if needed), then continue the task in this turn. "
        "If the result is truly no longer needed, stop it with TaskStop and say so."
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""the owner's sent Work Slack messages, 30-day rolling log (journal/state/sent_log.jsonl).

Why: on 30 Nov 2026 weekly planning called three delivered items open. The
commitment sweep fetched the owner's sent messages but kept only new-promise
candidates, so nothing could match a delivery to an open commitment. This log
keeps every sent message (Work workspace only, text truncated, 30 days) so the
delivery matcher (`commitment_ledger.py deliveries`) and
`status_claim_check.py` can look for proof.

Writers: `commitment_ledger.py sweep` (every message it fetches) and
`slack_client.py --action post` (every send as the owner). Readers: anything.

Row schema (one JSON object per line):
  ts            str   Slack message ts ("1795965811.837969")
  channel       str   channel id
  channel_name  str   channel name, or "" for DMs
  thread_ts     str|None  parent ts when the message is a thread reply
  permalink     str
  text          str   truncated to TEXT_MAX chars
  mentions      list[str]  user ids tagged with <@U...>
  source        str   "sweep" | "slack_client"
  logged_at     float epoch

API:
  append(rows)              dedupes on (channel, ts); never raises
  load(days=30, since=None) list of rows, newest last
  prune(days=30)            rewrite file keeping the last `days`
"""
import json
import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LOG_PATH = REPO / 'journal' / 'state' / 'sent_log.jsonl'
TEXT_MAX = 2000
RETENTION_DAYS = 30
MENTION_RE = re.compile(r'<@([UW][A-Z0-9]+)(?:\|[^>]*)?>')

try:
    sys.path.insert(0, str(REPO / '.agent' / 'scripts'))
    from ledger_lock import ledger_lock  # type: ignore  (scoped, raises TimeoutError)
except Exception:  # pragma: no cover - lock is best effort for an append-only log
    ledger_lock = None

def _norm(row):
    text = (row.get('text') or '')[:TEXT_MAX]
    ts = str(row.get('ts') or '')
    return {
        'ts': ts,
        'channel': row.get('channel') or '',
        'channel_name': row.get('channel_name') or '',
        'thread_ts': row.get('thread_ts') or None,
        'permalink': row.get('permalink') or '',
        'text': text,
        'mentions': sorted(set(row.get('mentions') or MENTION_RE.findall(text))),
        'source': row.get('source') or 'unknown',
        'logged_at': row.get('logged_at') or time.time(),
    }

def _read_raw():
    if not LOG_PATH.exists():
        return []
    out = []
    with LOG_PATH.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out

def _keys():
    return {(r.get('channel'), str(r.get('ts'))) for r in _read_raw()}

def _do_append(rows):
    have = _keys()
    new = []
    for r in rows:
        n = _norm(r)
        if not n['ts'] or (n['channel'], n['ts']) in have:
            continue
        have.add((n['channel'], n['ts']))
        new.append(n)
    if new:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open('a', encoding='utf-8') as fh:
            for n in new:
                fh.write(json.dumps(n, ensure_ascii=False) + '\n')
    return len(new)

def append(rows):
    """Append rows (dicts). Returns count written. Never raises: a logging
    failure must not break a send or a sweep, but it is printed to stderr."""
    try:
        if ledger_lock:
            with ledger_lock('sent_log', timeout=15):
                return _do_append(rows)
        return _do_append(rows)
    except Exception as exc:  # noqa: BLE001
        print(f'  ! sent_log append failed: {exc}', file=sys.stderr)
        return 0

def load(days=RETENTION_DAYS, since=None):
    cutoff = since if since is not None else time.time() - days * 86400
    rows = [r for r in _read_raw() if _f(r.get('ts')) >= cutoff]
    rows.sort(key=lambda r: _f(r.get('ts')))
    return rows

def _do_prune(days):
    cutoff = time.time() - days * 86400
    rows = [r for r in _read_raw() if _f(r.get('ts')) >= cutoff]
    tmp = LOG_PATH.with_suffix(f'.jsonl.{os.getpid()}.tmp')
    with tmp.open('w', encoding='utf-8') as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    os.replace(tmp, LOG_PATH)
    return len(rows)

def prune(days=RETENTION_DAYS):
    """Rewrite the log under the same lock append uses, so a concurrent append
    cannot be lost between the read and the replace."""
    if ledger_lock:
        with ledger_lock('sent_log', timeout=15):
            return _do_prune(days)
    return _do_prune(days)

def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cmd', choices=['stats', 'prune', 'tail'])
    ap.add_argument('--n', type=int, default=5)
    a = ap.parse_args()
    if a.cmd == 'prune':
        print(f'kept {prune()} rows')
    elif a.cmd == 'stats':
        rows = load()
        print(f'{len(rows)} rows in last {RETENTION_DAYS} days -> {LOG_PATH}')
    else:
        for r in load()[-a.n:]:
            print(r['ts'], r['channel_name'] or r['channel'], r['text'][:100].replace('\n', ' '))

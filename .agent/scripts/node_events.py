#!/usr/bin/env python3
"""Append-only work-tree history (journal/state/node_events.jsonl).

Why: a work-tree node only held one overwritten progress/next text, so nobody
could see what happened under a node this week (30 Nov 2026 diagnosis, R4).
Every ledger add/close/drop and every matched sent message appends one event
here, keyed by node. Only CLIs and the delivery matcher write it; never LLM
prose. `work_tree.py history <node> --days 7` reads it.

Row schema:
  at       str   ISO time WIB ("2026-11-30T14:40:00+07:00")
  node     str   work-tree node id ("" or "unfiled" allowed)
  kind     str   add | close | drop | decide | delivered | delivery_candidate | touch | merge
  id       str   record id (COM-1761, WAIT-1299, DEC-0655, ...)
  summary  str   one line, <= 200 chars
  link     str   permalink / URL / ""
  actor    str   script name that wrote it

API: append(node, kind, rec_id, summary='', link='', actor=''), load(node=None, days=None)
Never raises from append: history must not break a ledger write.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EVENTS_PATH = REPO / 'journal' / 'state' / 'node_events.jsonl'
WIB = timezone(timedelta(hours=7))

def append(node, kind, rec_id, summary='', link='', actor=''):
    try:
        row = {
            'at': datetime.now(WIB).isoformat(timespec='seconds'),
            'node': node or 'unfiled',
            'kind': kind,
            'id': rec_id or '',
            'summary': (summary or '').replace('\n', ' ')[:200],
            'link': link or '',
            'actor': actor or Path(sys.argv[0]).name,
        }
        EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with EVENTS_PATH.open('a', encoding='utf-8') as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
        return True
    except Exception as exc:  # noqa: BLE001
        print(f'  ! node_events append failed: {exc}', file=sys.stderr)
        return False

def load(node=None, days=None, nodes=None):
    """Rows filtered by node (or a set of node ids) and age in days, oldest first."""
    if not EVENTS_PATH.exists():
        return []
    want = set(nodes or ([] if node is None else [node]))
    cutoff = datetime.now(WIB) - timedelta(days=days) if days else None
    out = []
    with EVENTS_PATH.open(encoding='utf-8') as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if want and r.get('node') not in want:
                continue
            if cutoff:
                try:
                    if datetime.fromisoformat(r['at']) < cutoff:
                        continue
                except (KeyError, ValueError):
                    continue
            out.append(r)
    return out

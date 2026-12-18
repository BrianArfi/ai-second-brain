#!/usr/bin/env python3
"""status_claim_check.py - verify a "pending" claim before anyone writes it.

Usage: python3 .agent/scripts/status_claim_check.py COM-1758 WAIT-1299 DEC-0655 [--json]

Why: on 30 Nov 2026 weekly planning called three delivered or answered items
open. A pending claim must cite a record id and today's probe verdict. No
probe means UNVERIFIED, never OPEN. A draft file under journal/drafts/ is
never a status source; this script reads only the ledgers, journal/state/
sent_log.jsonl and Slack thread replies.

Verdicts (deterministic, no LLM, always exit 0):
  CLOSED       record is closed; prints the close note and permalink
  LIKELY_DONE  a the owner message sent after the record was created matches it
               (recipient tagged, same thread, or strong word overlap; a channel
               alone is not a link)
  CANDIDATE    needs the owner to confirm: a commitment with only delivery_candidate
               set, or the owner replied in the promise thread
  ANSWERED     WAIT records only: someone else replied in the ask thread after
               the ask; lists repliers, time, first line
  OPEN         the probe ran and found nothing; prints dated evidence
  UNVERIFIED   the probe could not run (no token, API error, no thread and an
               empty sent_log); never printed as OPEN
One Slack call per thread at most.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STATE = REPO / 'journal' / 'state'
TOKEN_ENV = REPO / '.agent' / 'skills' / 'slack-connector' / 'token.env'
WIB = timezone(timedelta(hours=7))
BRIAN_ID = os.environ.get('OWNER_SLACK_ID', '<SLACK_ID>')
sys.path.insert(0, str(REPO / '.agent' / 'scripts'))

STOP = set(('the a an and or of to for in on at by with from is are be this that it as we you i will send sent '
            'please today tomorrow sunday monday week their his her our your them then also have has had '
            'not no do did does can could should would up out about into over after before just more').split())
URL_RE = re.compile(r'https?://\S+')
PERMA_RE = re.compile(r'archives/([A-Z0-9]+)/p(\d{10})(\d{6})')
WORD_RE = re.compile(r'[a-z0-9][a-z0-9\-]{2,}')

# ----------------------------------------------------------------- helpers --
def _load_json(name):
    try:
        return json.loads((STATE / name).read_text(encoding='utf-8'))
    except Exception:  # noqa: BLE001
        return {}

def _archive_rows():
    p = STATE / 'commitments_archive.jsonl'
    out = {}
    if p.exists():
        for line in p.read_text(encoding='utf-8').splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get('id'):
                out[r['id']] = r
    return out

def find_record(rid):
    kind = rid.split('-')[0].upper()
    if kind == 'COM':
        it = (_load_json('commitments.json').get('items') or {}).get(rid)
        if it:
            return 'COM', it
        return 'COM', _archive_rows().get(rid)
    if kind == 'WAIT':
        return 'WAIT', (_load_json('waiting_on.json').get('items') or {}).get(rid)
    if kind == 'DEC':
        return 'DEC', (_load_json('decisions.json').get('items') or {}).get(rid)
    return kind, None

def wib(ts):
    try:
        return datetime.fromtimestamp(float(ts), WIB).strftime('%Y-%m-%d %H:%M WIB')
    except Exception:  # noqa: BLE001
        return '?'

def words(text):
    text = URL_RE.sub(' ', (text or '').lower())
    return {w for w in WORD_RE.findall(text) if w not in STOP}

def perma_parts(url):
    """(channel, ts, thread_ts) from a Slack permalink, or (None, None, None)."""
    m = PERMA_RE.search(url or '')
    if not m:
        return None, None, None
    th = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('thread_ts', [None])[0]
    return m.group(1), f'{m.group(2)}.{m.group(3)}', th

def load_token():
    tok = os.environ.get('SLACK_USER_TOKEN')
    if not tok and TOKEN_ENV.exists():
        for line in TOKEN_ENV.read_text(encoding='utf-8').splitlines():
            if line.strip().startswith('SLACK_USER_TOKEN='):
                tok = line.split('=', 1)[1].strip().strip('"').strip("'")
    return tok

def slack_get(method, token, params):
    url = f'https://slack.com/api/{method}?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'Authorization': f'Bearer {token}'})
    try:
        return json.load(urllib.request.urlopen(req, timeout=20))
    except Exception as exc:  # noqa: BLE001
        return {'ok': False, 'error': f'request_failed: {exc}'}

_PEOPLE = None

def people():
    global _PEOPLE
    if _PEOPLE is None:
        _PEOPLE = (_load_json('people.json').get('people') or {})
    return _PEOPLE

def person_ids(name):
    """Slack ids of people whose name or alias equals the recipient, or whose
    full name starts with it (first-name recipients such as 'Teammate')."""
    n = (name or '').strip().lower()
    if not n:
        return set()
    out = set()
    for p in people().values():
        full = p.get('name', '').lower()
        names = {full} | {a.lower() for a in p.get('aliases', [])}
        if n in names or full.startswith(n + ' ') or n.startswith(full + ' '):
            if p.get('slack_id'):
                out.add(p['slack_id'])
    return out

_NAMES = {}

def id_name(uid, token=None):
    if uid in _NAMES:
        return _NAMES[uid]
    for p in people().values():
        if p.get('slack_id') == uid:
            _NAMES[uid] = p.get('name', uid)
            return _NAMES[uid]
    nm = (_load_json('commitments.json').get('user_names') or {}).get(uid)
    if not nm and token:
        u = slack_get('users.info', token, {'user': uid})
        if u.get('ok'):
            prof = u['user'].get('profile', {})
            nm = prof.get('real_name') or u['user'].get('real_name') or u['user'].get('name')
    _NAMES[uid] = nm or uid
    return _NAMES[uid]

def norm_record(kind, rid, it):
    """Common view: text, recipient, created ts, thread info, closed state."""
    if kind == 'COM':
        src = it.get('source') or {}
        ref = src.get('ref', '') if isinstance(src, dict) else ''
        ask_link = it.get('permalink') or (ref if 'slack.com' in str(ref) else '')
        text, who = it.get('text', ''), it.get('to', '')
        created = it.get('first_seen')
        closed = it.get('status') in ('done', 'dropped', 'closed', 'merged') or bool(it.get('closed_at'))
        notes = it.get('notes')
        note = ' | '.join(notes) if isinstance(notes, list) else (notes or '')
    elif kind == 'WAIT':
        src = it.get('source') or {}
        ask_link = src.get('permalink', '') if isinstance(src, dict) else ''
        text, who = it.get('what', ''), it.get('owner', '')
        created = it.get('first_seen') or it.get('since')
        closed = it.get('status') in ('answered', 'dropped', 'closed') or bool(it.get('closed_at'))
        note = it.get('close_note') or it.get('notes') or ''
    else:
        text, who = it.get('title', ''), ''
        created = it.get('created_at')
        closed = it.get('status') in ('decided', 'superseded')
        note = it.get('decision') or it.get('notes') or ''
        s0 = (it.get('sources') or [{}])[0]
        ask_link = s0.get('url', '')
    ch, ts, th = perma_parts(ask_link)
    if kind == 'COM' and it.get('channel') and it.get('thread_ts'):
        ch, th = it['channel'], it['thread_ts']
    return {'id': rid, 'kind': kind, 'text': text, 'who': who, 'created': created, 'closed': closed,
            'note': note, 'ask_link': ask_link, 'channel': ch, 'ask_ts': ts, 'thread_ts': th or None,
            'status': it.get('status'), 'closed_at': it.get('closed_at'),
            'last_nudge_at': it.get('last_nudge_at'), 'delivery_candidate': it.get('delivery_candidate'),
            'rec_channel': it.get('channel')}

# ----------------------------------------------------------------- probes ---
def match_sent(rec, rows):
    """Best the owner message sent after creation that matches the record, or None."""
    created = float(rec['created'] or 0)
    rw = words(rec['text'])
    rids = person_ids(rec['who'])
    best, best_score = None, 0.0
    for r in rows:
        if r.get('bot_id') or r.get('subtype'):
            continue
        try:
            if float(r.get('ts') or 0) <= created:
                continue
        except ValueError:
            continue
        hit = rw & words(r.get('text', ''))
        overlap = len(hit) / max(1, len(rw))
        mention = bool(rids & set(r.get('mentions') or []))
        same = False
        pt = rec['thread_ts']
        if rec['channel'] and r.get('channel') == rec['channel'] and pt:
            same = r.get('thread_ts') == pt or r.get('ts') == pt
        elif (rec['channel'] and r.get('channel') == rec['channel']) or (
                rec['rec_channel'] and r.get('channel') == rec['rec_channel']):
            # channel but no thread: the channel alone is not a link
            same = mention or overlap >= 0.4
        strong = (len(hit) >= 3 and overlap >= 0.4) or ((mention or same) and len(hit) >= 2 and overlap >= 0.2)
        if not strong:
            continue
        score = overlap + (0.3 if mention else 0) + (0.3 if same else 0)
        if score > best_score:
            best, best_score = (r, sorted(hit)), score
    return best

def probe_replies(rec, token):
    """(status, after, before, brian_after). One conversations.replies call.
    after/before are OTHER people's replies; brian_after is the owner's own messages
    after the ask. Bot messages and subtyped messages (joins, edits) are skipped."""
    parent = rec['thread_ts'] or rec['ask_ts']
    resp = slack_get('conversations.replies', token,
                     {'channel': rec['channel'], 'ts': parent, 'limit': 200})
    if not resp.get('ok'):
        return f"error:{resp.get('error')}", [], [], []
    ask_ts = float(rec['ask_ts'] or rec['created'] or 0)
    after, before, brian_after = [], [], []
    for m in resp.get('messages', []):
        if m.get('bot_id') or m.get('subtype'):
            continue
        if m.get('ts') in (rec['ask_ts'], parent):
            continue
        if m.get('user') == BRIAN_ID:
            if float(m['ts']) > ask_ts:
                brian_after.append(m)
            continue
        (after if float(m['ts']) > ask_ts else before).append(m)
    return 'ok', after, before, brian_after

def first_line(text):
    t = (text or '').strip().splitlines()
    return (t[0] if t else '')[:140]

# ----------------------------------------------------------------- verdict --
def check(rid, rows, token):
    kind, it = find_record(rid)
    if it is None:
        return {'id': rid, 'verdict': 'UNVERIFIED', 'evidence': [f'{rid} not found in ledgers or archive'], 'links': []}
    rec = norm_record(kind, rid, it)
    out = {'id': rid, 'verdict': None, 'evidence': [], 'links': []}
    ev = out['evidence']
    if rec['closed']:
        out['verdict'] = 'CLOSED'
        ev.append(f"status {rec['status']}, closed {wib(rec['closed_at'])}" if rec['closed_at'] else f"status {rec['status']}")
        if rec['note']:
            ev.append(f"note: {str(rec['note'])[:300]}")
        out['links'] = URL_RE.findall(str(rec['note']))
        return out
    if kind == 'COM':
        dc = rec['delivery_candidate']
        if dc:
            out['verdict'] = 'CANDIDATE'
            ev.append('delivery_candidate set by the matcher: needs the owner to confirm it is the delivery')
            ev.append(json.dumps(dc, ensure_ascii=False)[:300])
            if isinstance(dc, dict) and dc.get('permalink'):
                out['links'].append(dc['permalink'])
            return out
        m = match_sent(rec, rows)
        if m:
            r, hit = m
            out['verdict'] = 'LIKELY_DONE'
            ev.append(f"the owner sent {wib(r['ts'])} in {r.get('channel_name') or r.get('channel')}: "
                      f"\"{first_line(r.get('text'))}\" (matched words: {', '.join(hit[:8])})")
            out['links'].append(r.get('permalink', ''))
            return out
    probe_ran, err = False, None
    if kind in ('WAIT', 'COM') and rec['channel'] and (rec['ask_ts'] or rec['thread_ts']):
        if not token:
            err = 'no Slack token'
        else:
            status, after, before, brian_after = probe_replies(rec, token)
            if status != 'ok':
                err = status
            else:
                probe_ran = True
                if kind == 'COM':
                    # a promise is delivered by the owner, not answered by others: his own
                    # messages after the promise are the evidence, never other people's.
                    if brian_after:
                        out['verdict'] = 'CANDIDATE'
                        for m in brian_after[:3]:
                            ev.append(f"the owner replied in the thread {wib(m['ts'])}: \"{first_line(m.get('text'))}\" "
                                      "(needs the owner to confirm it delivers the promise)")
                        out['links'].append(rec['ask_link'])
                        return out
                    if after:
                        ev.append(f"{len(after)} reply(ies) from others after the promise; not delivery evidence for a COM")
                elif after:
                    out['verdict'] = 'ANSWERED'
                    for m in after:
                        ev.append(f"{id_name(m.get('user'), token)} replied {wib(m['ts'])}: \"{first_line(m.get('text'))}\"")
                    ev.append(f"(ask at {wib(rec['ask_ts'])}; {len(after)} replies after it)")
                    for m in before[-3:]:
                        ev.append(f"  earlier, before the ask, not counted: {id_name(m.get('user'), token)} "
                                  f"{wib(m['ts'])}: \"{first_line(m.get('text'))}\"")
                    if it.get('done_when'):
                        ev.append(f"done_when: {it['done_when']} (judge whether the reply meets it)")
                    out['links'].append(rec['ask_link'])
                    return out
                if before:
                    ev.append(f"{len(before)} reply(ies) exist, all BEFORE the ask ({wib(rec['ask_ts'])}); they do not answer it:")
                    for m in before[-3:]:
                        ev.append(f"  {id_name(m.get('user'), token)} {wib(m['ts'])}: \"{first_line(m.get('text'))}\"")
    if err or not (probe_ran or rows):
        out['verdict'] = 'UNVERIFIED'
        ev.append(f"probe could not run: {err or 'no thread to read and sent_log is empty'}")
        return out
    out['verdict'] = 'OPEN'
    ev.append(f"record created {wib(rec['created'])}"
              + (f", last nudge {wib(rec['last_nudge_at'])}" if rec['last_nudge_at'] else ''))
    if probe_ran:
        ev.append(f"thread read today: no reply after the ask ({wib(rec['ask_ts'])})")
    if kind == 'COM':
        ev.append(f'no matching the owner message in {len(rows)} sent_log rows (30 days)')
    out['links'].append(rec['ask_link'])
    return out

def main(argv):
    ids = [a for a in argv if not a.startswith('--')]
    if not ids:
        print(__doc__)
        return 0
    try:
        import sent_log
        rows = sent_log.load(30)
    except Exception:  # noqa: BLE001
        rows = []
    token = load_token()
    results = [check(i.upper(), rows, token) for i in ids]
    if '--json' in argv:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    for r in results:
        print(f"{r['id']}: {r['verdict']}")
        for e in r['evidence']:
            print(f'  {e}')
        for link in r.get('links', []):
            if link:
                print(f'  link: {link}')
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

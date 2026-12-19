#!/usr/bin/env python3
"""
waiting_watchdog.py - SLA watchdog for things the owner is waiting on from other people.

Design (per plan bangun-aja-semuanya-barengan-wiggly-noodle.md, Component 3):
  sweep (cron, hourly, pure local, zero-network): age-vs-SLA check only.
    since + sla_hours elapsed and status still open -> status=breached, breached_at set.
  sweep --check-slack: for items with a Slack source, checks conversations.replies
    in the source thread for an owner reply posted after `since` -> status=answered.
    Hourly on the cron host since 14 Oct 2026 (was SOP-only before).
  sweep --check-probes: for items with a `done_probe`, checks the probe
    (today: `github-repo:<org>/<name>` exists, through `gh`) -> status=answered.
  notify: one Slack DM from the bot to the owner listing every record with
    notify=true that moved (answered by any path, including autoclose_check and
    a manual close) since the last notify. the work Slack only, never Telegram.
  moved [--hours N]: what closed or was answered in the last N hours, for the
    morning update's "Moved since yesterday" block.

Subcommands:
  add     --owner --what --sla-hours [--escalate-to] [--escalation-path] [--source]
          [--since] [--initiative <portfolio initiative id>] [--done-probe P] [--no-notify]
  sweep   [--check-slack] [--check-probes]
  notify  [--dry-run]
  moved   [--hours 24]
  watch   <id> --on|--off   (notify flag)
  report  [--all]
  link    <id> --initiative <portfolio initiative id> | --none
  close   <id>
  drop    <id>
  touch   <id>     (nudge: reset since=now, stamp last_nudge_at)

State: journal/state/waiting_on.json
Schema per item WAIT-NNNN: {id, owner, owner_slug, what, since, sla_hours, escalate_to,
  escalation_path, source{type, permalink}, status: open|breached|answered|dropped,
  breached_at, last_nudge_at, first_seen, closed_at, notes, needs_escalation}

Clones conventions from .agent/skills/slack-tracker/scripts/mention_ledger.py:
BASE_DIR from __file__, load_state/save_state atomic .tmp+os.replace, argparse
subcommands, API_PAUSE between Slack calls, briefing-ready markdown from report.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
STATE_PATH = os.path.join(BASE_DIR, 'journal', 'state', 'waiting_on.json')
TOKEN_ENV = os.path.join(BASE_DIR, '.agent', 'skills', 'slack-connector', 'token.env')
HEARTBEAT = os.path.join(BASE_DIR, '.agent', 'scripts', 'heartbeat.py')
PEOPLE_PATH = os.path.join(BASE_DIR, 'journal', 'state', 'people.json')
LOCAL_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'local.json')


def owner_slack_id():
    """The owner's Slack member id: OWNER_SLACK_ID, else `owner_slack_id` in local.json
    (this workspace's own value, optional), else ''."""
    env = os.environ.get('OWNER_SLACK_ID')
    if env:
        return env
    try:
        with open(LOCAL_CONFIG_PATH, encoding='utf-8') as fh:
            return str(json.load(fh).get('owner_slack_id') or '')
    except (OSError, ValueError, AttributeError):
        return ''

# Every record carries a work-tree node (CLAUDE.md, "Every Ticket Belongs To A
# Work-Tree Node"). This is separate from --initiative, which stays pointed at
# portfolio.json's own id space and is joined to the tree by work_tree_alias.json.
sys.path.insert(0, os.path.join(BASE_DIR, '.agent', 'scripts'))
from work_tree import UNFILED, UnknownNode, resolve_or_die  # noqa: E402

def _event(kind, it, summary=''):
    """Append one work-tree history row (node_events.py). Never raises."""
    try:
        import node_events
        link = (it.get('source') or {}).get('permalink', '') if isinstance(it.get('source'), dict) else ''
        node_events.append(it.get('node') or UNFILED, kind, it.get('id', ''),
                           summary or f"{it.get('owner', '')}: {it.get('what', '')}", link,
                           'waiting_watchdog.py')
    except Exception:  # noqa: BLE001
        pass

DROPPED_RETENTION_DAYS = 14      # prune answered/dropped after this
API_PAUSE = 0.15

# ------------------------------------------------------------------- utils --

def slugify(name):
    s = (name or '').strip().lower()
    s = re.sub(r'[^a-z0-9]+', '-', s)
    return s.strip('-')

_PERSON_LOOKUP = None   # cache: {lowercase name/alias/first-name -> canonical slug}

def _load_person_lookup():
    """journal/state/people.json is the canonical roster (owned by the
    stakeholders component). Build a case-insensitive lookup of full name,
    every alias, and unambiguous first names (first token of `name`, only
    when it maps to exactly one roster slug). Cached per process; graceful
    (empty lookup) if people.json is missing or unparseable."""
    global _PERSON_LOOKUP
    if _PERSON_LOOKUP is not None:
        return _PERSON_LOOKUP
    lookup = {}
    people = {}
    if os.path.exists(PEOPLE_PATH):
        try:
            with open(PEOPLE_PATH, encoding='utf-8') as f:
                data = json.load(f)
            people = data.get('people', {}) if isinstance(data, dict) else {}
        except Exception:
            people = {}
    first_name_owners = {}
    for slug, person in people.items():
        name = (person.get('name') or '').strip()
        if name:
            lookup.setdefault(name.lower(), slug)
            first = name.split()[0].lower()
            first_name_owners.setdefault(first, set()).add(slug)
        for alias in person.get('aliases') or []:
            alias = (alias or '').strip()
            if alias:
                lookup.setdefault(alias.lower(), slug)
    for first, slugs in first_name_owners.items():
        if len(slugs) == 1:
            lookup.setdefault(first, next(iter(slugs)))
    _PERSON_LOOKUP = lookup
    return lookup

def resolve_person_slug(name):
    """Resolve a captured name against the people.json roster (full name /
    alias / unambiguous first name, case-insensitive) -> canonical slug.
    Falls back to bare slugify() on a miss or a missing roster."""
    n = (name or '').strip()
    if not n:
        return slugify(name)
    return _load_person_lookup().get(n.lower()) or slugify(name)

def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            return json.load(f)
    return {'items': {}, 'next_seq': 1, 'last_sweep': None}

def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(state, f, indent=1, ensure_ascii=False)
    os.replace(tmp, STATE_PATH)

def next_id(state):
    n = state.get('next_seq', 1)
    state['next_seq'] = n + 1
    return f'WAIT-{n:04d}'

def age_hours(ts):
    return (time.time() - float(ts)) / 3600

def age_str(hours):
    return f'{hours/24:.1f}d' if hours >= 24 else f'{hours:.0f}h'

# ---------------------------------------------------------------- Slack API --

def load_token():
    tok = os.environ.get('SLACK_USER_TOKEN')
    if not tok and os.path.exists(TOKEN_ENV):
        for line in open(TOKEN_ENV):
            line = line.strip()
            if line.startswith('SLACK_USER_TOKEN='):
                tok = line.split('=', 1)[1].strip().strip('"').strip("'")
    if not tok:
        sys.exit('FATAL: SLACK_USER_TOKEN not found (env or slack-connector/token.env)')
    return tok

def slack(method, token, params=None, retries=3):
    params = params or {}
    url = f'https://slack.com/api/{method}?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'Authorization': f'Bearer {token}'})
    for attempt in range(retries):
        try:
            resp = json.load(urllib.request.urlopen(req, timeout=30))
        except Exception as e:
            if attempt == retries - 1:
                return {'ok': False, 'error': f'request_failed: {e}'}
            time.sleep(2 * (attempt + 1))
            continue
        if resp.get('ok'):
            return resp
        if resp.get('error') == 'ratelimited':
            time.sleep(int(resp.get('retry_after', 10)) if isinstance(resp.get('retry_after'), (int, str)) else 10)
            continue
        return resp
    return {'ok': False, 'error': 'retries_exhausted'}

PERMALINK_RE = re.compile(r'archives/(C[A-Z0-9]+)/p(\d{16})(?:\?thread_ts=([\d.]+))?')

def parse_permalink(permalink):
    """Return (channel_id, ts, thread_ts_or_None) from a Slack permalink."""
    m = PERMALINK_RE.search(permalink or '')
    if not m:
        return None
    cid, raw_ts, thread_ts = m.group(1), m.group(2), m.group(3)
    ts = f'{raw_ts[:10]}.{raw_ts[10:]}'
    return cid, ts, thread_ts

def owner_slack_ids(owner_hint):
    """Slack U-ids for the owner name(s) on a record, from the person index.

    `owner_hint` may name several people ("Teammate A, Teammate B"). Returns an
    empty set when nobody resolves."""
    state_dir = os.path.dirname(STATE_PATH)
    users = {}
    try:
        with open(os.path.join(state_dir, 'slack_user_names.json'), encoding='utf-8') as fh:
            users = {uid: {'name': n} for uid, n in json.load(fh).items()}
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open(os.path.join(state_dir, 'slack_person_index.json'), encoding='utf-8') as fh:
            users.update(json.load(fh).get('users', {}))
    except (OSError, ValueError, AttributeError):
        pass
    wanted = [n.strip().lower() for n in re.split(r',| and |/|\+', owner_hint or '') if n.strip()]
    ids = set()
    for uid, u in users.items():
        names = {str(u.get(k) or '').strip().lower() for k in ('name', 'display_name', 'handle')}
        names.discard('')
        if any(w in names for w in wanted):
            ids.add(uid)
    return ids

def owner_replied_since(token, source, owner_hint, since_ts):
    """conversations.replies on the source thread: a message after since_ts from the
    record's owner. When the owner resolves to Slack ids, only their replies count
    (12 Oct 2026: Teammate's reply closed a record owned by Teammate). When nobody
    resolves, any non-owner reply counts, as before."""
    parsed = parse_permalink(source.get('permalink', ''))
    if not parsed:
        return False, None
    cid, ts, thread_ts = parsed
    anchor = thread_ts or ts
    resp = slack('conversations.replies', token, {'channel': cid, 'ts': anchor, 'limit': 200})
    time.sleep(API_PAUSE)
    if not resp.get('ok'):
        return False, None
    msgs = resp.get('messages', [])
    owner_id = owner_slack_id()
    owner_ids = owner_slack_ids(owner_hint)
    for m in msgs:
        mts = float(m.get('ts', 0))
        if mts <= float(since_ts):
            continue
        if owner_id and m.get('user') == owner_id:
            continue
        if owner_ids and m.get('user') not in owner_ids:
            continue
        return True, mts
    return False, None

# ------------------------------------------------------------------- sweep --

def valid_initiative_ids():
    """Ids from portfolio.json, or None when it can't be read (then skip validation)."""
    path = os.path.join(os.path.dirname(STATE_PATH), 'portfolio.json')
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return {i.get('id') for t in data.get('teams', []) for i in t.get('initiatives', [])}

def cmd_add(args):
    try:
        node = resolve_or_die(args.node, allow_unfiled=bool(args.node_why))
    except UnknownNode as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
    state = load_state()
    if args.initiative:
        known = valid_initiative_ids()
        if known is not None and args.initiative not in known:
            sys.exit(f"--initiative '{args.initiative}' is not a portfolio initiative id. "
                     f"Known: {', '.join(sorted(known))}")
    since = args.since if args.since else time.time()
    if args.since:
        # accept epoch seconds or ISO-ish; try float first
        try:
            since = float(args.since)
        except ValueError:
            sys.exit(f'--since must be an epoch timestamp, got: {args.since}')
    # Since 26 Sep 2026 a record says what "done" looks like and links the ask, so
    # autoclose_check.py can verify it without a human. See docs/ledger_hygiene.md.
    unattended = bool(args.node_why)
    if not (args.done_when or args.done_ticket) and not unattended:
        sys.exit('--done-when is required: what exactly counts as answered '
                 '(for example "Teammate posts the ABC-123 estimate"). '
                 'Add --done-ticket KEY when a ticket reaching Done is the answer.')
    if not args.source and not args.no_link_why and not unattended:
        sys.exit('--source is required: the Slack permalink (or ticket/doc link) of the ask. '
                 'If the ask was made in a meeting with no link, pass --no-link-why "<where>".')
    item_id = next_id(state)
    source = {}
    if args.source:
        source = {'type': 'slack' if 'slack.com' in args.source else 'manual',
                  'permalink': args.source}
    state['items'][item_id] = {
        'id': item_id,
        'owner': args.owner,
        'owner_slug': resolve_person_slug(args.owner),
        'what': args.what,
        # Links this item to a journal/state/portfolio.json initiative so
        # portfolio_sync.py can roll it up as a blocker. Unset = not rolled up.
        'initiative_id': args.initiative or None,
        'node': node,
        'node_why': args.node_why,
        'since': since,
        'sla_hours': args.sla_hours,
        'escalate_to': args.escalate_to or '',
        'escalation_path': args.escalation_path or '',
        'source': source,
        'status': 'open',
        'breached_at': None,
        'last_nudge_at': None,
        'first_seen': time.time(),
        'closed_at': None,
        'notes': '' if not args.no_link_why else f' | no link: {args.no_link_why}',
        'done_when': args.done_when or (f'{args.done_ticket} reaches Done' if args.done_ticket else None),
        'done_ticket': (args.done_ticket or '').upper() or None,
        'done_probe': args.done_probe or None,
        # New records ping the owner when they move. Records older than the notify
        # feature (14 Oct 2026) stay quiet unless `watch <id> --on`.
        'notify': not args.no_notify,
        'notified_at': None,
    }
    save_state(state)
    _event('add', state['items'][item_id])
    print(f'added: {item_id} - waiting on {args.owner} for "{args.what}" (SLA {args.sla_hours}h)')

def prune(state):
    cutoff = time.time() - DROPPED_RETENTION_DAYS * 86400
    dead = [iid for iid, it in state['items'].items()
            if it['status'] in ('answered', 'dropped')
            and (it.get('closed_at') or it['first_seen']) < cutoff]
    for iid in dead:
        del state['items'][iid]
    return len(dead)

def needs_escalation(it):
    """True when an item is breached and hasn't been nudged since the breach -
    i.e. it's sitting silently past SLA with no action taken. Cleared once
    last_nudge_at catches up to breached_at (touch), or the item leaves
    breached status (closed/dropped/reopened)."""
    if it['status'] != 'breached':
        return False
    breached_at = it.get('breached_at')
    nudge = it.get('last_nudge_at')
    if not breached_at:
        return True
    return not nudge or nudge < breached_at

def cmd_sweep(args):
    state = load_state()
    t0 = time.time()
    n_breached, n_answered = 0, 0
    token = None
    if args.check_slack:
        token = load_token()
    n_probed = 0

    for it in state['items'].values():
        if it['status'] not in ('open', 'breached'):
            it['needs_escalation'] = False
            continue
        if args.check_slack and it.get('source', {}).get('permalink'):
            replied, _ = owner_replied_since(token, it['source'], it['owner'], it['since'])
            if replied:
                it.update(status='answered', closed_at=time.time(), notes='auto: owner replied in thread')
                it['needs_escalation'] = False
                n_answered += 1
                continue
        if getattr(args, 'check_probes', False) and it.get('done_probe'):
            ok, evidence = run_probe(it['done_probe'])
            n_probed += 1
            if ok:
                it.update(status='answered', closed_at=time.time(), close_note=f'auto: {evidence}')
                it['needs_escalation'] = False
                n_answered += 1
                continue
        hours = age_hours(it['since'])
        if hours >= it['sla_hours'] and it['status'] == 'open':
            it['status'] = 'breached'
            it['breached_at'] = time.time()
            n_breached += 1
        it['needs_escalation'] = needs_escalation(it)

    n_pruned = prune(state)
    state['last_sweep'] = time.time()
    save_state(state)
    open_items = [i for i in state['items'].values() if i['status'] in ('open', 'breached')]
    breached_now = sum(1 for i in open_items if i['status'] == 'breached')
    escalations = [i for i in open_items if i.get('needs_escalation')]
    summary = (f'sweep done in {time.time()-t0:.0f}s: +{n_breached} newly breached, '
               f'{n_answered} auto-answered ({n_probed} probes), {n_pruned} pruned -> {len(open_items)} open '
               f'({breached_now} breached, {len(escalations)} need escalation)')
    print(summary)
    for it in sorted(escalations, key=lambda x: -age_hours(x['since'])):
        hours = age_hours(it['since'])
        esc = f' -> {it["escalate_to"]}' if it.get('escalate_to') else ''
        print(f'🚨 BREACH NEEDS ESCALATION: {it["id"]} - {it["owner"]} silent '
              f'{age_str(hours)} (SLA {it["sla_hours"]}h) on {it["what"]}{esc}')
    if os.path.exists(HEARTBEAT):
        os.system(f'{sys.executable} {HEARTBEAT} --job waiting-watchdog --status ok '
                  f'--summary "{summary[:200]}" >/dev/null 2>&1')

# ------------------------------------------------------------------ probes --

def run_probe(probe):
    """A done-check that is not a reply: (True, evidence) when the thing exists.

    github-repo:<org>/<name>   the repository exists (gh api, the cron host's login)
    Ticket keys are not probes: `done_ticket` is checked by autoclose_check.py."""
    kind, _, target = (probe or '').partition(':')
    if kind == 'github-repo' and re.fullmatch(r'[\w.-]+/[\w.-]+', target):
        import subprocess
        try:
            r = subprocess.run(['gh', 'api', f'repos/{target}', '--jq', '.html_url'],
                               capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, f'probe error: {e}'
        if r.returncode == 0 and r.stdout.strip():
            return True, f'repo exists: {r.stdout.strip()}'
        return False, 'repo not found yet'
    return False, f'unknown probe: {probe}'

# ------------------------------------------------------------------ notify --

def load_bot_token():
    tok = os.environ.get('SLACK_BOT_TOKEN')
    if not tok and os.path.exists(TOKEN_ENV):
        for line in open(TOKEN_ENV):
            line = line.strip()
            if line.startswith('SLACK_BOT_TOKEN='):
                tok = line.split('=', 1)[1].strip().strip('"').strip("'")
    return tok

def moved_items(state, since_ts, only_notify=False):
    out = []
    for it in state['items'].values():
        if it['status'] not in ('answered',):
            continue
        closed = it.get('closed_at') or 0
        if closed <= since_ts:
            continue
        if only_notify and (not it.get('notify') or it.get('notified_at')):
            continue
        out.append(it)
    return sorted(out, key=lambda x: x.get('closed_at') or 0)

def moved_line(it):
    how = it.get('close_note') or it.get('notes') or ''
    how = how.replace('auto: ', '').strip(' |') or 'closed'
    link = (it.get('source') or {}).get('permalink') or ''
    tail = f' <{link}|thread>' if link.startswith('http') else ''
    return f"• {it['id']} {it['owner']}: {it['what']} ({how}){tail}"

def cmd_notify(args):
    """One bot DM to the owner per run, listing every watched record that moved.

    The bot, not the owner's user token: a message the owner posts to himself does not
    notify him. The text names records from the owner's own ledger, sent only to
    the owner, so the outbound approval gate for messages to colleagues does not apply."""
    state = load_state()
    items = moved_items(state, 0, only_notify=True)
    if not items:
        print('notify: nothing moved')
        return
    lines = ['Moved, ready to continue:'] + [moved_line(i) for i in items]
    text = '\n'.join(lines)
    if args.dry_run:
        print(text)
        return
    token = load_bot_token()
    if not token:
        sys.exit('FATAL: SLACK_BOT_TOKEN not found (env or slack-connector/token.env)')
    owner = owner_slack_id()
    if not owner:
        sys.exit('FATAL: owner Slack id not set (OWNER_SLACK_ID env or owner_slack_id in local.json)')
    data = urllib.parse.urlencode({'channel': owner, 'text': text, 'unfurl_links': 'false'}).encode()
    req = urllib.request.Request('https://slack.com/api/chat.postMessage', data=data,
                                 headers={'Authorization': f'Bearer {token}'})
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e:
        sys.exit(f'notify failed: {e}')
    if not resp.get('ok'):
        sys.exit(f"notify failed: {resp.get('error')}")
    now = time.time()
    for it in items:
        state['items'][it['id']]['notified_at'] = now
    save_state(state)
    print(f'notify: sent 1 DM to the owner covering {len(items)} record(s)')

def cmd_moved(args):
    state = load_state()
    items = moved_items(state, time.time() - args.hours * 3600)
    if not items:
        print(f'Nothing moved in the last {args.hours:g}h.')
        return
    print(f'## Moved since {args.hours:g}h ago ({len(items)})\n')
    for it in items:
        print(moved_line(it).replace('• ', '- '))

def cmd_watch(args):
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    it['notify'] = bool(args.on)
    if args.on:
        it['notified_at'] = None
    save_state(state)
    print(f"{args.item_id}: notify {'on' if args.on else 'off'}")

def cmd_set_probe(args):
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    it['done_probe'] = args.probe
    save_state(state)
    print(f'{args.item_id}: done_probe={args.probe}')

# ------------------------------------------------------------------ report --

def cmd_report(args):
    state = load_state()
    items = [(iid, it) for iid, it in state['items'].items()
             if args.all or it['status'] in ('open', 'breached')]
    if not items:
        print('No open waiting-on items. Watchdog is clean.')
        return

    breached = [(iid, it) for iid, it in items if it['status'] == 'breached']
    others = [(iid, it) for iid, it in items if it['status'] != 'breached']
    breached.sort(key=lambda x: -age_hours(x[1]['since']))
    others.sort(key=lambda x: age_hours(x[1]['sla_hours']) - age_hours(x[1]['since']))

    print(f'## ⏳ Waiting-on Watchdog ({len(items)})\n')
    for iid, it in breached:
        hours = age_hours(it['since'])
        esc = f' -> {it["escalate_to"]}' if it['escalate_to'] else ''
        path = f' via {it["escalation_path"]}' if it['escalation_path'] else ''
        link = it.get('source', {}).get('permalink')
        linktxt = f' [thread]({link})' if link else ''
        flag = ' [NEEDS ESCALATION]' if it.get('needs_escalation', needs_escalation(it)) else ' [nudged]'
        print(f'- 🚨 ESCALATE: **{it["owner"]}** silent **{age_str(hours)}** '
              f'(SLA {it["sla_hours"]}h) on {it["what"]}{esc}{path};{linktxt}{flag} {iid}')
    for iid, it in others:
        hours = age_hours(it['since'])
        left = it['sla_hours'] - hours
        status_txt = it['status']
        link = it.get('source', {}).get('permalink')
        linktxt = f' [thread]({link})' if link else ''
        if status_txt in ('open',):
            countdown = f'{age_str(max(left,0))} left of {it["sla_hours"]}h SLA'
        else:
            countdown = status_txt
        print(f'- **{it["owner"]}** on {it["what"]} - {countdown}{linktxt} {iid} [{status_txt}]')

# ------------------------------------------------------------------- mutations --

def cmd_link(args):
    """Attach an existing item to a portfolio initiative (or detach with --none)."""
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    if args.none:
        it['initiative_id'] = None
        save_state(state)
        print(f'unlinked: {args.item_id}')
        return
    known = valid_initiative_ids()
    if known is not None and args.initiative not in known:
        sys.exit(f"--initiative '{args.initiative}' is not a portfolio initiative id. "
                 f"Known: {', '.join(sorted(known))}")
    it['initiative_id'] = args.initiative
    save_state(state)
    print(f'linked: {args.item_id} -> {args.initiative}')

def cmd_close(args):
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    it.update(status='answered', closed_at=time.time(), needs_escalation=False)
    if getattr(args, 'note', None):
        it['close_note'] = args.note
    save_state(state)
    _event('close', it, f"closed: {it.get('owner', '')}: {it.get('what', '')} | {getattr(args, 'note', None) or ''}")
    print(f'closed: {args.item_id}')

def cmd_drop(args):
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    it.update(status='dropped', closed_at=time.time(), needs_escalation=False)
    if getattr(args, 'note', None):
        it['close_note'] = args.note
    save_state(state)
    _event('drop', it, f"dropped: {it.get('owner', '')}: {it.get('what', '')}")
    print(f'dropped: {args.item_id}')

def cmd_set_done(args):
    if not (args.done_when or args.done_ticket):
        sys.exit('give --done-when and/or --done-ticket')
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    if args.done_ticket:
        it['done_ticket'] = args.done_ticket.upper()
    it['done_when'] = args.done_when or it.get('done_when') or f"{it['done_ticket']} reaches Done"
    save_state(state)
    print(f"set-done: {args.item_id} done_when={it['done_when']!r} done_ticket={it.get('done_ticket')}")

def cmd_touch(args):
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    now = time.time()
    it.update(since=now, last_nudge_at=now, status='open', breached_at=None, needs_escalation=False)
    save_state(state)
    _event('touch', it, f"nudge sent to {it.get('owner', '')}: {it.get('what', '')}")
    print(f'touched (nudge sent, SLA clock reset): {args.item_id}')

def cmd_reopen(args):
    """Undo a close/drop (mis-click safety on the dashboard): back to open with the
    original `since` clock intact — breach state is recomputed by the next sweep."""
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        sys.exit(f'item not found: {args.item_id}')
    it.update(status='open', closed_at=None, breached_at=None, needs_escalation=False)
    save_state(state)
    print(f'reopened: {args.item_id}')

def cmd_refile(args):
    """Move a record to another node. The triage pass runs on this."""
    try:
        node = resolve_or_die(args.node, allow_unfiled=bool(args.node_why))
    except UnknownNode as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
    state = load_state()
    it = state['items'].get(args.item_id)
    if not it:
        print(f'no such waiting-on: {args.item_id}', file=sys.stderr)
        sys.exit(1)
    was = it.get('node', UNFILED)
    it['node'] = node
    it['node_why'] = args.node_why
    save_state(state)
    print(f'{args.item_id}: {was} -> {node}')

# -------------------------------------------------------------------- main --

def main():
    p = argparse.ArgumentParser(description='Waiting-on SLA watchdog')
    sub = p.add_subparsers(dest='cmd')

    ap = sub.add_parser('add')
    ap.add_argument('--owner', required=True)
    ap.add_argument('--what', required=True)
    ap.add_argument('--sla-hours', type=float, required=True)
    ap.add_argument('--escalate-to')
    ap.add_argument('--escalation-path')
    ap.add_argument('--source')
    ap.add_argument('--since', help='epoch seconds; default now')
    ap.add_argument('--initiative',
                    help='portfolio.json initiative id (e.g. mp-exampleprogram-eshop); '
                         'rolls this item up as a blocker on the Portfolio board')
    ap.add_argument('--node', required=True,
                    help='work-tree node id; find one with work_tree.py find <text>')
    ap.add_argument('--node-why', default=None,
                    help='only with --node unfiled, and only for unattended runs')
    ap.add_argument('--done-when', default=None,
                    help='what exactly counts as answered; required (autoclose_check reads it)')
    ap.add_argument('--done-ticket', default=None,
                    help='Jira/Linear key whose Done state IS the answer; closes automatically')
    ap.add_argument('--no-link-why', default=None,
                    help='only when the ask has no link (said in a meeting): where it was asked')
    ap.add_argument('--done-probe', default=None,
                    help='a check that is not a reply, e.g. github-repo:yourcompany/team-os')
    ap.add_argument('--no-notify', action='store_true',
                    help='do not DM the owner when this record moves')

    sd = sub.add_parser('set-done', help='add or change done_when / done_ticket on a record')
    sd.add_argument('item_id')
    sd.add_argument('--done-when', default=None)
    sd.add_argument('--done-ticket', default=None)

    rf = sub.add_parser('refile', help='move a record to a different work-tree node')
    rf.add_argument('item_id')
    rf.add_argument('--node', required=True)
    rf.add_argument('--node-why', default=None)

    sp = sub.add_parser('sweep')
    sp.add_argument('--check-slack', action='store_true')
    sp.add_argument('--check-probes', action='store_true')

    np_ = sub.add_parser('notify', help='DM the owner the watched records that moved')
    np_.add_argument('--dry-run', action='store_true')

    mp = sub.add_parser('moved', help='records answered in the last N hours')
    mp.add_argument('--hours', type=float, default=24)

    wp = sub.add_parser('watch', help='turn the move notification on or off for a record')
    wp.add_argument('item_id')
    g = wp.add_mutually_exclusive_group(required=True)
    g.add_argument('--on', action='store_true')
    g.add_argument('--off', action='store_true')

    pp = sub.add_parser('set-probe', help='set a done-check that is not a reply')
    pp.add_argument('item_id')
    pp.add_argument('probe')

    rp = sub.add_parser('report')
    rp.add_argument('--all', action='store_true')

    lp = sub.add_parser('link')
    lp.add_argument('item_id')
    lp.add_argument('--initiative', help='portfolio.json initiative id')
    lp.add_argument('--none', action='store_true', help='detach from any initiative')

    cp = sub.add_parser('close')
    cp.add_argument('item_id')
    cp.add_argument('--note', help='why it closed, and the evidence; kept on the record')

    dp = sub.add_parser('drop')
    dp.add_argument('item_id')
    dp.add_argument('--note', help='why it was dropped; kept on the record')

    tp = sub.add_parser('touch')
    tp.add_argument('item_id')

    rop = sub.add_parser('reopen')
    rop.add_argument('item_id')

    args = p.parse_args()
    {'add': cmd_add, 'sweep': cmd_sweep, 'report': cmd_report,
     'close': cmd_close, 'drop': cmd_drop, 'touch': cmd_touch,
     'reopen': cmd_reopen, 'link': cmd_link, 'refile': cmd_refile,
     'set-done': cmd_set_done, 'notify': cmd_notify, 'moved': cmd_moved,
     'watch': cmd_watch, 'set-probe': cmd_set_probe}.get(
        args.cmd or 'sweep', cmd_sweep)(args)

READONLY_CMDS = {'report', 'list', 'show', 'moved'}

if __name__ == '__main__':
    # See .agent/scripts/ledger_lock.py: atomic replace protects the write,
    # not the read-modify-write cycle around it.
    _cmd = next((a for a in sys.argv[1:] if not a.startswith('-')), None)
    if _cmd in READONLY_CMDS:
        main()
    else:
        sys.path.insert(0, os.path.join(BASE_DIR, '.agent', 'scripts'))
        from ledger_lock import hold_ledger_lock
        hold_ledger_lock('waiting_on')
        # Propagate on the way out (derived views + commit + push) so other
        # sessions read this change immediately. See ledger_sync.py.
        from ledger_sync import run_and_sync
        run_and_sync('waiting_on', main)

---
description: Morning prep update - sweep overnight signals, set today's priorities, and prepare the workday focus
---
// turbo-all

# Morning Update Workflow

This workflow should be triggered each morning at ~09:30 WIB (or on-demand with `/daily-update morning`) to prepare the owner's daily priorities and review overnight signals.

## Run Automated Script (Morning Mode)

Execute the daily runner in morning mode for a fast, priority-focused sweep.

```bash
// turbo
python .agent/scripts/daily_update_runner.py --mode morning
```

## Carry-over First (mandatory, added 5 Oct 2026)

The runner puts a `⏭️ Carry-over` section at the top of [daily_update_morning.md](../../daily_update_morning.md) ([carryover_check.py](../scripts/carryover_check.py), also runnable by hand). Read it before anything else. Every item in it is a Top-5 candidate:

- **Records due today or tomorrow, breached or not.** The waiting-watchdog report only lists breached records, so a record due today that blocks tomorrow's meeting never appears there.
- **Tomorrow's meetings.** Prep for a meeting tomorrow starts today. The calendar pull below only reaches midday tomorrow.
- **Lines in the previous briefing that name today or tomorrow.** A deadline written in last week's briefing is still a deadline today.

On 5 Oct 2026 the morning update missed Palak's marketplace mapping (`WAIT-0930`), due that day for Teammate's review the next day, through all three gaps at once. the owner had to ask why it was forgotten.

## Status Claims Need A Probe (mandatory, added 30 Nov 2026)

Before the briefing lists any item as pending, open, "not sent" or "no reply", run `python3 .agent/scripts/status_claim_check.py <ids>` on its COM-/WAIT-/DEC- ids and print the verdict (OPEN, LIKELY_DONE, CANDIDATE, ANSWERED, UNVERIFIED, CLOSED) next to the item. LIKELY_DONE, ANSWERED and CLOSED items are shown as such, not as open. CANDIDATE is a possible delivery the owner has not confirmed: show it as "candidate, needs the owner to confirm". A probe that cannot run gives UNVERIFIED, never open. A draft file under `journal/drafts/` is never a status source. Run `python3 .agent/scripts/verify_briefing_numbers.py --briefing <file>` and fix every UNPROBED line.

## Calendar-Driven Meeting Prep (mandatory)

The day is built around meetings, so the calendar is a first-class source, not an afterthought.

1. Pull today's Work calendar (`.agent/skills/google-calendar-connector/gcal_manager.py list --profile work --days-back 0 --days-forward 1`). For EVERY meeting that needs the owner's input/decision/output (skip pure standups/prayer/all-day), create a **per-meeting prep item** as a ticket in `journal/state/tickets.json` (id `MTG-<TAG>-<MMDD>`, `due` = today, `kind: self`, owner the owner, correct `project`). This is what surfaces it on the `localhost:3737` Today board, so a meeting like the Example Catalogue weekly is never lost.
2. For each prep item, note the goal, the doc/Slack/email inputs to read first, and any scheduling conflicts (two events same slot). Link them.
3. Flag calendar conflicts and any invite-time mismatches (an emailed updated-invite time differing from the live calendar) explicitly.

## Email Check (mandatory)

the owner acts off email too, so sweep it every morning.

1. `gmail-connector` (Work, `you@yourcompany.com`) -- note the script sits at the skill root, NOT under `scripts/`:
   `python3 .agent/skills/gmail-connector/gmail_manager.py list --query "newer_than:2d -category:promotions -category:social" --limit 25`
2. Surface: (a) anything that is an **input for a meeting today** (e.g. a shared sheet/BRD/doc the meeting depends on), (b) **new meeting invites** not yet on the board, (c) threads **waiting on a the owner reply / decision**, (d) doc-comment mentions.
3. For each, state clearly whether it **needs and can be followed up by email** vs FYI, and tie it to the relevant meeting-prep item or todo.
4. Never auto-send email; surface the follow-up, draft only on request (approval-gated like Slack).

## Mention Ledger, DM Sweep & Prior-Day Backfill (mandatory)

The **Mention Ledger** (`.agent/skills/slack-tracker/scripts/mention_ledger.py`, cron `*/30`) is the only Slack input. Since 17 Dec 2026 the runner no longer skims 410 channels (772 KB, about 190k tokens); it runs `triage`, `todo-sync` and `brief --mark` and puts the brief in `sections.slack.brief` (about 40 KB). Every morning:

0. **Use the Slack brief from the harvest, do not call Slack again.** It lists every mention, thread reply and DM since the last briefing (grouped by channel, with verdict, action and link), the older open backlog, and channel traffic without a mention. In the briefing: list EVERY item under "New, still open" (one line each, YourManager and access items first), then the "Older, still on the owner" items as one line each or, past 20, the 🔥 ones plus a count. Never pick a handful by hand (the owner 17 Dec: mentions in channels and threads went missing that way). Channel traffic only feeds the day's signal. The ledger is the source of truth for unanswered mentions; do NOT re-derive them from raw channel dumps. `DAILY_SLACK_SKIM=1` brings the old skim back for one run.
   - **Stale-status guard (mandatory since 28 Sep 2026, the owner's correction):** an item is "unanswered" only if no signal shows the owner already handled it. The runner's `[10.9]` step already runs the calendar RSVP cross-check. Before surfacing ANY individual "waiting on your reply" thread, verify it: `python3 .agent/scripts/unanswered_status_check.py thread --channel <id> --ts <ts>` (exit 0 = HANDLED, drop the line; exit 1 = genuinely open). Same rule applies to invite-type asks: never write "belum dijawab" for an event whose `responseStatus` for the owner is accepted or declined.
0a. **Access requests are their own pass, and they are not optional.** `mention_ledger.py report` now prints a 🔑 block above everything else; embed it verbatim, oldest first. Then read `journal/state/access_requests.json` (hourly cron snapshot) for the **Google Drive share requests**, which arrive by email and never appear in Slack at all. Refresh it by hand with `python3 .agent/skills/access-watch/scripts/access_watch.py report --days 90 --out journal/state/access_requests.json` if the snapshot is stale.

   Anybody in that list is blocked on the owner and cannot work. It goes in the briefing above sprint numbers. Never bury an access ask inside the long "waiting on your reply" list: on 1 Sep 2026 four of them sat there for a day, and the 39-day-old Drive ones had never been surfaced anywhere. Granting stays approval-gated, so present the grant command, do not run it.

1. Deep-read open DMs, especially **YourManager** (`<SLACK_ID>`) and other leadership. **ANY message from YourManager is high priority by default** and must surface in the day's signal.
2. If **NO evening update ran the prior day**, also pull yesterday's **Fathom** meeting outcomes (registry + MCP) so closed-meeting decisions are not lost, since Fathom is otherwise an evening-only harvest step.
3. If **NO evening update ran the prior day**, also run the **tracker reconcile** from `.agent/workflows/evening-update.md` step 5b (verify long-overdue tickets against sent DMs/MOMs/email, update status with evidence) so the dashboard Today tab does not accumulate stale items.

## New Ledgers & Cards (mandatory)

Each ledger below is the **SOURCE OF TRUTH** for its domain — embed its `report` output verbatim and do NOT re-derive its items from raw Slack/Fathom/calendar dumps.

> Pre-meeting cards are retired (the owner, 23 Nov 2026). Do not generate or enrich them, and no cron job does.

1. **Commitments (the owner owes others)**: `python3 .agent/skills/commitment-ledger/scripts/commitment_ledger.py report`. **Do not embed the report.** Since 26 Sep 2026 the briefing carries one health line (open, overdue, against the targets in [`docs/ledger_hygiene.md`](../../docs/ledger_hygiene.md)) plus only what the owner must act on today: commitments due today or tomorrow, and overdue ones marked 🔥. **Overdue ones at P3 or P4 (`priority_decay.py`) are counted in the health line, not listed**: nobody has raised them in 14+ days, so they wait for the Saturday review. Link [`journal/master_followup_tracker.md`](../../journal/master_followup_tracker.md) for the rest. A 300-line overdue list every morning is how the ledgers stopped being read. If the last `sweep` printed `FALLBACK_TO_CLAUDE` or `pending_candidates` remain in `journal/state/commitments.json`, Claude extracts those candidates itself (read each candidate's text, decide if it is a real commitment, identify recipient + due) and registers the results via `commitment_ledger.py add ...`; do not leave candidates to rot.
2. **Waiting-on watchdog (others owe the owner)**: `python3 .agent/skills/waiting-watchdog/scripts/waiting_watchdog.py sweep --check-slack --check-probes` (also hourly on the cron host), then `... moved --hours 24` and `... report`. **Open the briefing with "Moved since yesterday, ready to continue"**: one line per record from `moved`, with what the owner can now pick up. Skip the block when nothing moved. **Do not embed the report.** One health line (open, breached), then **today's chase list: at most 5 breached records**, ordered by calculated priority (`python3 .agent/scripts/priority_decay.py report --list P2`, then P3), then the oldest. P4 records are never chased in the morning: nobody raised them for 30 days, so the Saturday review decides them. **A record qualifies only with dated evidence that it is still open**: its `open_evidence` in `journal/state/autoclose_state.json` (for example "ABC-123 is TODO, updated 2026-08-23"), or a Slack or MoM line you read this morning. A silent thread is not evidence; asks that finish as an action (access, tickets, docs) leave no reply. No evidence either way means one line to the owner asking, not a chase (26 Sep 2026: a draft chased Teammate for four things already done). Group by person: one draft message per person, in the owner's voice, covering that person's records on the list. the owner approves the batch with one word; after each send, `waiting_watchdog.py touch <id>` for every record it covered. Every other breached record waits for the Saturday review in `journal/ledger_audit/<date>.md`, not for today's Top-5. On the first morning after a Saturday review, put one line in the briefing: how many records the review left for the owner, linked.
3a. **Relevance line and signals** (added 13 Oct 2026): run `python3 .agent/scripts/priority_decay.py report` and put one line in the briefing: count per level (P1 to P4) and how many went silent 30+ days. Then, for every open record you saw raised in this morning's harvest (a Slack message, a MoM, an email that is clearly about it, not merely our own briefing), log it: `python3 .agent/scripts/priority_decay.py signal <ID> --why "<who raised it, where>"`. That resets its priority. Briefings never count as a signal.
3. **Decision log**: `python3 .agent/skills/decision-log/scripts/decision_log.py report` → embed verbatim (overdue-open decisions on top). Surface any decision whose deadline is today/past as a today-action.
4. **Work-tree coverage**: `python3 .agent/scripts/work_tree.py coverage` → if any OPEN record is unfiled, surface the count as one line in the briefing with the top 3 items from `journal/state/work_tree_triage.json`, and ask the owner which node each belongs to. An unfiled open record is work the tree cannot see, so it keeps appearing here until it is filed (CLAUDE.md, "Every Ticket Belongs To A Work-Tree Node"). File the answers with `<ledger>.py refile <ID> --node <node>`.
5. **Reply queue (drafts only)**: `python3 .agent/skills/reply-queue/scripts/reply_queue.py draft --limit 15`, then `... report` → embed, and link today's draft file `journal/reply_drafts_<date>.md` in the briefing. If the file contains a `## FALLBACK_TO_CLAUDE` section, Claude drafts those replies itself in the owner's voice: plain flowing prose, no emoji, no numbered-bold lists. Drafts are never sent from here — sending stays approval-gated via [`slack_send.md`](../protocols/slack_send.md).
6. **Auto reply draft grouping**: the runner already ran [`check_autodraft_grouping.py`](../scripts/check_autodraft_grouping.py) as step 8b, so read its section out of the harvest. Report it in the briefing **only when it says `SCATTERED`**, as one line naming the parent sessions the drafts split across. `OK` and `Not applicable` stay out of the briefing: a check that passes is not news. Scattered means the app parented a day's drafts to a live chat instead of that day's `auto-drafts-day` container, so the owner has to hunt several sidebar trees to find his own drafts.

## Priority Setting & Summary

1. The script writes two outputs: `daily_update_morning.md` (human-readable) and `_temp/harvest_morning_[date].json` (structured sidecar). It also saves the proposed plan to `_temp/daily_plan_[date].md`.
2. **For synthesis, read `_temp/harvest_morning_[date].json` first** -- it is a compact structured JSON (sections: jira, linear, calendar, slack, todo_p0) and avoids re-reading the full 100+ KB markdown dump. Fall back to `daily_update_morning.md` only if the JSON is missing or a section is empty. The markdown remains the user-facing deliverable and is NOT deleted.
3. Update `Dashboard.md`:
   - Create/update the `### [Date] (Pagi): Priorities & Prep` section.
   - Refresh the Calendar Focus for today.
   - Sync Jira sprint snapshot.
   - **Linear tasks (never skip, weekends included):** from the `linear` section, list every overdue or due-this-week issue assigned to the owner and every comment waiting on him (mentions first), each with its link. Each one either enters the top 5, the secondary list, or a one-line reason it can wait.
   - Ensure the visual dashboard is live: run `bash .agent/scripts/ensure_dashboard.sh`. Idempotent — it exits if `localhost:3737` is already up and restarts the server if it died. The server serves `Dashboard.md` live, so this surfaces the freshly-written section. Do NOT run `dashboard_sync.py` here: it would overwrite the hand-written `(Pagi)` section.
4. Present to the owner:
   - Today's calendar with P0/P1 meeting tags.
   - Top 5 proposed priorities (sourced from todo.md, overnight Slack, Jira, Linear).
   - Carryover items from yesterday.
   - Any overnight blockers or urgent messages.
5. Wait for the owner's alignment before updating todo.md priority order.

## Daily Brief Document (mandatory, added 23 Nov 2026)

Every daily update has one durable document: `journal/daily_briefings/<YYYY-MM-DD>.md`. the owner asked for it on 23 Nov 2026 so the day's prep and report can be opened, understood and followed up later. `_temp/daily_plan_<date>.md` stays as the short plan the runner and the mode check read; it is not the record.

1. The morning update writes the document after the owner agrees the order, with these sections in this order: `1. Calendar today`, `2. Top 5 (agreed order)`, `3. Secondary commitments`, `4. Replies you owe`, `5. Moved since <last update>`, `6. Wait and monitor`, `7. Numbers`, `8. Harvest coverage and gaps`, `9. Evening report` (left empty), `10. Follow-up log`. Use [`journal/daily_briefings/2026-11-23.md`](../../journal/daily_briefings/2026-11-23.md) as the model.
2. Sections 2 and 3 are checklists (`- [ ]`). Every item carries its ledger id and the link to its source (Slack permalink, ticket, Doc).
3. **Section 3 lists every secondary commitment for the day, not a sample**: new small asks, the owner's own tracker fixes, and every open commitment due tomorrow or overdue by 7 days or less that is not in the Top 5. Say which statuses were verified and which were not.
4. The Dashboard `(Pagi)` section links the document in its header block. The reply to the owner ends with a `Deliverable:` line for it.
5. Read yesterday's document first when it exists: section 9 (or, if the evening update did not run, the unticked boxes of sections 2 and 3) is the carry-over.
6. Commit and push the document in the same turn.

## Secondary Priorities Block (mandatory, added 23 Nov 2026)

the owner's rule, 23 Nov 2026: one hour every day to work the secondary priorities in one go, so they stop being missed.

1. After the order is agreed, find a free hour in the owner's work window on the Work calendar and book it: `bash .agent/scripts/book_secondary_block.sh <YYYY-MM-DD> <HH:MM> <HH:MM> <description file>`. The event is titled `Focus: secondary priorities (daily hour)`, has no attendees and no Meet link.
2. The description follows the focus block template below and lists the items of section 3 of the Daily Brief in the order to work them.
3. If the day has no free hour, say so in the briefing and name the block you propose to shorten. Do not skip the block silently.
4. What does not fit in the hour moves to the next day's section 3. Nothing leaves the list without a tick, a close in the ledger, or a drop that the owner agreed.

## Focus Block Enrichment (Calendar)

After the owner aligns on priorities, any **focus block** created/refreshed on their Work calendar (`gcal_manager.py create --profile work`) must carry a **rich `--desc`**, never just a terse one-liner. the owner acts directly off the calendar, so each block must answer: *what, why, where do I go, what do I do, who do I tell* — with clickable links. Use this template:

```
🎯 WHY: <one-line reason this matters now / the trigger>
📋 Ticket: <ME-XXX>
🔗 Docs: <Google Doc / PRD / Figma links>
💬 Context: <Slack permalink to the originating thread + who raised it>
✅ DO: <the concrete decision/output to produce in this block>
➡️ THEN: <who to communicate the result to + which channel>
```

Rules:
- Always hyperlink cited docs/threads (per [[feedback_always_link_cited_docs]]); never leave a source as plain text.
- Resolve every Slack ID to a name before writing it (per [[feedback_no_guessing_names]]).
- `gcal_manager.py update --event-id <id> --profile work` patches an existing block in place (`--summary`, `--desc`, `--start`, `--end`, `--attendees`, `--attach`). Add `--no-notify` on a work block so nobody is mailed. Get the id from `list --json`. MCP Calendar still points at Secondary, so never use it for Work. This line used to claim there was no `update` action at all, which left wrong descriptions standing on blocks earlier runs had written; corrected 22 Sep 2026.

## Quality Rubric (Morning Subset)

Apply checkpoints 1 (Source Citation), 2 (Cross-Reference & Completion), 4 (Staleness Scoring), 7 (Roster & Team Ownership), and 8 (Keyword Sweeper) from the Daily Update Quality Rubric. Other checkpoints are optional in morning mode.

Run verify_briefing_numbers.py against the harvest sidecar; fix any MISMATCH before delivery. (`python3 .agent/scripts/verify_briefing_numbers.py --briefing <briefing.md> --harvest _temp/harvest_morning_<date>.json`)

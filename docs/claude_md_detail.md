# CLAUDE.md detail: the rules, in full

> This file holds the full text of the standing rules that your `CLAUDE.md` states in one line. Each rule has a section. Link to it by anchor, for example `docs/claude_md_detail.md#bias-to-doing`. Tool and script mechanics live in [`harness_reference.md`](harness_reference.md). Adapt every rule to your own work. Delete what you do not need.
>
> This is the public version. It holds rules only, with no history of the project that wrote them.

---

## header-note

Keep `CLAUDE.md` short. It loads on every turn, so each line costs tokens every time. Put principles, routing and hard rules in it. Put long detail in this file and in `harness_reference.md`, and read the matching section only when a task needs it.

---

## workflow-routing-table

Route each kind of request to one command or protocol. Follow the matching command even when the user does not type it.

| The user asks for | Follow |
| :--- | :--- |
| A product requirements document | `.claude/commands/prd.md` |
| Meeting notes | `.claude/commands/mom.md` |
| User stories from a feature | `.claude/commands/user-story.md` |
| A ticket in your tracker | `.claude/commands/ticket.md` (approval-gated) |
| An HTML explainer, report or proposal | `.claude/commands/artifact.md` |
| A clickable mockup | `.claude/commands/mockup.md` |
| A slide deck | `.claude/commands/deck.md` |
| A diagram | `.claude/commands/diagram.md` |
| A chat message | `.agent/protocols/slack_send.md` (approval-gated) |
| A weekly report | `.claude/commands/weekly-report.md` |
| A morning or evening briefing | `/daily-update` |
| A weekly review and plan | `.claude/commands/weekly-planning.md` |
| An incident review | `.claude/commands/rca.md` (no root cause, no "resolved") |
| Save a lesson from a correction | `.claude/commands/learn.md` |
| Continue from another session | `.claude/commands/session.md` |
| Anything that a ledger or tracker follows | Update the record in the same turn (see [ledger-trigger](#ledger-trigger)) |
| Any message to a named person | Run the writing gate first (see [no-ai-slop-intro](#no-ai-slop-intro)) |

---

## bias-to-doing

Default to producing the artifact. The user then reviews and approves. The user does not assign and wait.

- Analysis requested: run it on the real data and write the document. Do not hand back a plan. If the data is partial, analyze what exists and add a "Limits of this analysis" section.
- Message needed: write the full draft. Do not ask whether to draft it.
- Gap in a document, even in another team's area: write the proposal for their sign-off.
- Decision needed: present it with a recommendation and a draft built on that recommendation. Approval then costs one word.
- Blocked or unclear: do every part that is not blocked. Deliver it. Then ask the one question that blocks.
- Never ask a question that you can answer by reading a file, running a query or checking a ledger.
- Reversible and cheap: do it, then say what you did. Ask first only for three things: anything that reaches an audience, anything that you cannot undo, and anything expensive.
- Something is broken: fix it in the same turn. Do not report a fault that you can repair.

Approval gates stay in force. Sends, shared writes, client-facing output and deletes still wait for approval. The rule changes what exists before the gate. It does not remove the gate.

---

## never-claim-unexecuted-action

Use the past or present tense for an action only after it has run. Intent is not execution. A draft is not a sent message. An open record is not a chase.

- Banned until the action is real: "I sent it", "I am chasing it", "I raised it with the team", "already flagged".
- State the true state with an owner and a time: "Not sent yet. It goes out in your thread within the hour." or "Drafted, waiting for your approval."
- Verify before you write the claim. Sent means a permalink exists. Published means a link came back. With no evidence in hand, do not write the sentence.
- A promise about the future is fine if it carries a time and a place.

---

## question-not-work-order

When the user asks a question, answer it. Do not implement it.

- "Why does this fail?" does not mean "make it stop failing". "Should we use X?" does not mean "migrate to X".
- When in doubt, treat it as a question. Answer first. Act when the user says go.
- A question that carries an instruction ("why does this fail, fix it") is an instruction.
- Where it is cheap, answer with the next step ready: the diagnosis and the one-line fix. Building it is fine. Applying it uninvited is not.

---

## done-means-done

Five things asked means five things delivered. If the fifth is blocked, finish the other four. Name the blocker in one sentence and say who can remove it. A plan is not a replacement for the artifact. Do not narrow the scope quietly and then call the task complete. Scope belongs to the user.

---

## doing-is-not-deciding

Finish every artifact first. Branching is for the user's decision queue, not for your effort.

- Split work into separate sessions only when two or more independent items each need a decision from the user.
- Do not branch by yourself, except in flows that the user pre-approved in writing.
- Everywhere else, end the reply with one line that offers the split, then stop: `Branchable: <n> independent items. Split into their own sessions?`
- Never branch what you can finish.
- Sending stays gated inside a sub-session. Branching creates sessions. It never sends.

---

## every-meeting-mom

When a recording, transcript or draft of meeting notes appears, or the user points at a meeting, write the meeting notes and draft the action items.

- The user's own action items go into the commitment ledger once. Do not duplicate them.
- Log other people's action items in the waiting list only when they block the user or belong to an initiative that the user tracks. Leave all others in the notes.
- Never guess the owner of an item that has an unresolved "Speaker N" label.

---

## gather-synthesize-rules

For any task that gathers and then synthesizes (reports, briefings, summaries):

- Do not synthesize while you collect. Delegate bulk reading to the `harvester` agent. Finish all collection before you draft.
- Recency is not importance. Rank by delivered milestones, then unblocked blockers, then active risks, then ongoing work.
- Run synthesis and planning in the main loop on your strongest model. Delegate the mechanical work to cheaper models.

---

## outgoing-language-default

Pick one default language for outgoing messages and use it for every channel, whatever language the request came in. Change it only when the user asks for another language on that message, or when the reader needs it. Understand the user in the language that the user spoke. Then write the output in the default language.

---

## approval-steps

Use two approvals, in two separate turns, for the people or channels that you mark as high-stakes:

1. First approval, the content. Show the draft. The user approves what it says.
2. Second approval, the send. Show the final text again, unchanged, with the place (channel or direct message). Say that it is about to go out. The user approves again, in a separate message.

A single "ok" never covers both. Approval of an earlier version never carries to an edited one. Any change after the first approval restarts the pair. If either approval is missing, the message does not go out. Add the approval flag to the command only after the second approval.

---

## third-party-email-approval

Any email to a recipient outside your own domain follows the same two-turn approval: content first, then the final text with the To and Cc lines shown again. The send script refuses to run without its approval flag. Add the flag only after the second approval. A batch "send" counts as the first approval only. You cannot recall a sent email.

---

## send-as-owner

Send chat messages as the user, through the user's own token, and not as the assistant bot. Do not use the connector send tools of the chat app, because they post as the bot and add a footer. The approval flag is mandatory on every send. It is the only signal to the script that the user approved that exact draft. Leave it off while the draft is pending. For a thread reply, pass the parent timestamp. For a long message, pass the text as a file. After a send, return the message permalink.

---

## reply-draft-shows-original

Every reply draft shows what it answers. Put the original message in full above the draft, with the sender and the time. For a thread reply, add the thread so far. Write one block per message: the name and time on one line, then the full text as a quote. Use quote blocks, never code fences, so the text wraps and the user does not scroll sideways. This applies in chat and in files.

---

## github-estate-index

Before a document or technical answer names a service, repo or stack, check it against your own repo index. Do not infer from memory or from a product name. Keep that index in your own work folder. A good index records, for each repo: the real name, the owner, the default branch, the deploy branch and whether it is a mirror. Treat a mirror as read-only. Do not assume that branch names follow one rule across all repos. Check the index or the repo first.

---

## repo-detail

Keep unrelated projects in separate repos. Give each repo its own commands, skills, connectors and tokens. A repo never uses the connectors or tokens of another repo, and it does not run the other repo's work. When a request belongs to the other repo, send the user there. If a skill is useful in both, keep an independent copy in each.

---

## repo-platform-checkouts

No machine is the source of truth. The remote main branch is. Work exists once it is committed and pushed. Until then it lives on one machine and no other session or scheduled job can see it.

- Give each machine one job. One machine is the automation host, and the scheduled jobs run there and nowhere else. Other machines are interactive checkouts without cron.
- Never install the scheduled jobs on a second machine. Two hosts mean duplicate chases, duplicate ledger writes and commits that race each other.
- Push before you publish. Anything that you made on one machine must be committed and pushed before you publish it.
- Never write the ledger state files from a machine that is not the automation host. The next sweep overwrites them without a warning.
- Be careful with `$(...)` and backticks inside a quoted shell command that crosses a platform boundary. The outer shell can expand them first and report the wrong repo. Put the commands in a script file.
- Write a file that the user will open into the checkout that this session runs in.
- Give paths with forward slashes. A backslash path can be read as a network root and a file that exists can look missing.
- A link checker validates against the host that runs it. Run it from the session's own checkout.
- The working tree can auto-commit when a turn ends. The auto-commit screens out files that look like credentials.
- Any new writer to a ledger state file takes the ledger lock. Atomic writes alone lose overlapping updates.

Mechanics and commands: [`harness_reference.md#repo-mechanics`](harness_reference.md#repo-mechanics).

---

## changelog-rule

A skill, command, agent or hook whose behavior changes is not done until `CHANGELOG.md` has a new bullet under `## [Unreleased]`. Write it in the same turn as the code change, not on release day. A comment or a typo in a document does not count. Auto-commit gets the code to the remote. It cannot say why the change matters to someone who forks the repo. The changelog is the source for the release notes, so a missing entry means a silent release. Write the entry in the repo that owns the change, never in a sibling repo.

---

## ledger-intro

Several sessions and every scheduled job read the same ledgers from the same repo, and none of them can see your conversation. A fact that is not in a record does not exist for them. A record that was written but not propagated does not exist for them either. The ledger lock stops records from being lost. These rules stop records from going stale.

---

## ledger-trigger

The trigger is the action, not the conversation about it. Sending the message, publishing the document, moving the ticket and filing the PRD are the moments when a record changes. Update the record in the same turn.

A watcher hook notices these actions. A guard hook blocks the end of the turn once if an action ran with no record behind it. The watcher counts an action only when the script really ran and the call succeeded. If an action maps to no tracked item, say so in one line and move on. The gap to avoid is silence.

---

## pending-claim-probe

A report may call an item pending, open, "not sent" or "no reply" only when it cites a record id and the verdict of a probe that ran today. The probe returns one of five verdicts:

- CLOSED: the record is closed.
- LIKELY_DONE: a sent message matches the record.
- ANSWERED: someone replied in the thread after the ask.
- OPEN: the probe ran and found nothing. It prints dated evidence.
- UNVERIFIED: the probe could not run. Write "unverified", never "open".

A draft file is never a status source. Drafts go stale.

---

## ledger-propagation

One ledger command does the whole chain: write under the lock, re-render the indexes, commit and push. So:

- Never hand-edit a ledger state file or the generated tracker. Use the command. If a hand edit must stay, run the sync command right after it.
- Write every ledger id that you show to the user as a link. Do not put ledger ids in outbound messages.
- A ledger that you read after some time can be behind. Refresh it first.
- Keep ledgers small. A record needs an owner, a date and a node. Every record leaves within 30 days. Cap the number of chases per day. Run a weekly audit that closes what has evidence.

Mechanics: [`harness_reference.md#ledger-mechanics`](harness_reference.md#ledger-mechanics).

---

## worktree-node-taxonomy

Keep one taxonomy for tickets: the work tree. Where another list of initiatives or a free-text project name disagrees with it, the work tree wins. If another view needs its own ids, join it to the work tree with an alias map. Do not create a third id space.

---

## worktree-node-ask

Every record and every todo line names one real node in the work tree. A record under a plausible but wrong node is worse than no record, because it reports as tracked and never surfaces again.

- Confident (the source names the client, the drop or the initiative): file it, say the node in one line, move on.
- Not confident: file nothing yet. Collect every unclear record from the turn and ask one question at the end, with two or three candidate nodes and "new node" for each record. Never ask one question per record. Never stall the work with a question in the middle.
- `unfiled` is a triage queue. Use it only when the user cannot be reached (a scheduled job, a sweep, a subagent). It needs a reason. Show every unfiled record in the next morning briefing until it is filed.

Commands: [`harness_reference.md#work-tree-mechanics`](harness_reference.md#work-tree-mechanics).

---

## google-workspace-bullets

- Version numbers only go up. Take the next number from the shared document's revision table, not from the local copy. A local mirror is a copy, and anyone can edit the document without it.
- Read the document before an update that replaces it. A whole-document update destroys any edit that was made in the document and not mirrored locally. Recover from the revision history if needed.
- Create real documents with the document writer, never as plain text with raw markup.
- Pass four publish checks: links that open for every reader (no local paths), sized tables, every promised diagram or screenshot exists and renders, and one header field per line.
- Read email through the repo connector, not through a card that depends on a preview program.
- Sharing defaults to your own domain, not the public. Publish in public only on purpose.
- After every create, update or upload, output the file id and the link, and confirm. If no id came back, treat the write as a failure.

---

## answer-budget-core

The word lists of the writing gate fix how a sentence reads. They cannot say whether the paragraph should exist. The answer budget decides that, so it runs first.

- The first sentence is the answer. It is not the context and not the method.
- No process narration. Do not list which files you opened, which script ran or which agent you started. One exception is the one-line routing block for subagents.
- No closing recap. Do not repeat the answer under a heading. Do not explain what the user did not ask about.

---

## answer-budget-coverage

The budget does not cover briefings, weekly reports, meeting notes, requirement documents and dashboard sections. Those have their own templates and their own auditor. Apply the no-narration and no-recap rules to their prose and leave their structure alone. A reply draft keeps its own format. The budget applies inside each part.

A hook warns when an outbound draft goes over its ceiling. A chat reply to the user has no machine check, because no hook sees assistant text on its way to the user. That half runs on this rule alone.

---

## no-ai-slop-intro

Every message that a named person will read passes the writing gate (`.agent/skills/no-ai-slop/SKILL.md`) first. That covers chat messages, replies, email, comments on documents and tickets, follow-ups and chase notes. Edit in the main loop. Self-check against the skill's eval list. Then show the user the finished version only.

Order matters: the answer budget cuts, then the writing gate edits, then the `draft-reviewer` agent verifies. A review of an unedited draft wastes the pass.

---

## ste-rule

ASD-STE100 is on by default for every communication. The rule set is in `.agent/skills/no-ai-slop/ste.md`. The short form:

- Instruction sentences have 20 words or fewer. Other sentences have 25 or fewer.
- One instruction per sentence.
- Active voice and present tense.
- Keep the articles.
- No `-ing` form that does a verb's job.
- Noun clusters of three words at most.
- One word for one meaning, every time. Use the simplest exact word.
- No idiom and no metaphor.
- Paragraphs of six sentences or fewer.
- A warning comes before the action.

The approved STE dictionary is not applied word for word, because it has no vocabulary for software work. Technical names stay as they are.

---

## never-work-from-translation

Voice input can arrive machine-translated, and a translated instruction is not the instruction. Input that reads as translated or garbled is a stop, not a guess.

- Read your understanding back to the user in the original language, as a numbered list. Name the one thing that is still unclear. Wait.
- Do this before any specification, document, ticket or draft changes. It outranks the bias to doing.
- Understand the user in the language that the user spoke. The output still goes out in the default language.

---

## owner-voice-rule

Write anything that you send as the user in the user's own voice. Keep a voice file built from messages that the user typed. Read it before you write a message, not after the draft exists. Match its length, its case, its softeners and its words. Do not use a word as a filler if the user means something specific by it. Keep the file in the writing skill and update it when the user corrects you.

---

## plain-language-permission-asks

When you tell the user that the system does something on the user's computer, say what it tries to do and what permission it needs, in one plain sentence. Use no commands, paths, flags or terminal text. This holds for permission requests and for status reports on a command, a script, a git step or a file edit. When the user discusses requirements or technical work, technical words are fine.

---

## slop-gate-tail

The gate does not cover templated documents (requirement documents, meeting notes, weekly reports, briefings), which have their own gates, or internal repo files. Apply editing judgment to their prose. Never restructure a templated document to satisfy the gate. The gate bans the em-dash outright, and it never translates client language.

The gate changes what the draft looks like. It does not send anything. Chat, email, shared storage and anything client-facing still wait for explicit approval.

Hooks back the gate up. One hook checks text on the way in. One checks outbound drafts and blocks an em-dash. Write a draft in one shell call and send it in the next, or the guard never sees it.

Mechanics: [`harness_reference.md#quality-gate-mechanics`](harness_reference.md#quality-gate-mechanics).

---

## link-resolves-rule

A document that names a file links it, and the link must open. Use absolute local paths for the machine that the session runs on, with forward slashes. Do not use relative links in work folders, and never link to a folder. Check with `python3 .claude/hooks/link_guard.py <file|dir>`. Per-machine roots: [`harness_reference.md#quality-gate-mechanics`](harness_reference.md#quality-gate-mechanics).

---

## pack-links-itself

A pack is everything that you made for one piece of work: document, requirements, notes, HTML page, video, demo, sheet, brief.

- Keep the pack list in a `related.md` file in the work folder. Put shared items (web links) and local-only items (absolute paths) in two separate lists.
- Every item ends with a "Related material" section that lists every other item. Shared items list only shared items, because a local path does not open for other people.
- A new item joins the pack in the same turn that you make it. Add it to the list and refresh every other item.
- Check the pack before you hand it over.

---

## draft-review-gate

Before you show a requirements document, meeting notes, a chat message, a weekly report or a social post, start the `draft-reviewer` agent on a cheap model. If it passes, show the draft. If it lists issues, fix them first.

Before you deliver a briefing or a weekly report, start the `report-auditor` agent. Include its scorecard. Fix anything that is not ready first.

---

## handing-over-files

Give an HTML deliverable to the user as a URL on your artifact host, not as a file path. Publishing is an external write, so it stays approval-gated: ask, publish, then hand over the link. Use the stable URL, not the per-deployment URL that the deploy prints, because that one pins to a single build. Give every other local file as a link that opens on the machine that the user is on.

---

## drive-operation-verification

After every create, update or upload to shared storage, output the file id and the link. Confirm in one line. If no id came back, treat the write as a failure. The writer scripts enforce this before they report success.

---

## subagents-intro-note

Pick the cheapest model that fully covers the task. Mechanical work goes to a cheaper model. Judgment stays in the main loop.

---

## subagents-announce-plan

Before a task that starts subagents or a workflow, write one compact line, then start work in the same turn:

`Plan agent: <what> | <tier>: <who does what> | main loop: <what stays>`

Skip it for single-tool or trivial work. It is a notice, not a checkpoint. Existing approval gates still block. If the plan changes during the task, say the new routing in one line and continue.

---

## subagents-haiku-100k

The small model can cost five times more per token on any single request whose prompt is over 100,000 tokens, and cache reads and writes count. Keep every small-model agent under that line.

- Give one agent one chunk of at most 85,000 tokens of source. Never give it an open-ended list.
- For more than one chunk, use `python3 .agent/scripts/chunk_work.py init`, and start one fresh agent per chunk. Each agent reads its chunk, writes its findings to the state file and stops.
- The parent reads findings from the state file, not from the agent's chat reply. It synthesizes after the last chunk.
- Pin the model alias to the model that you intend. On some cloud platforms the alias points at an older model with a flat price.

---

## subagents-delegation

Delegation goes both ways. Name the model on every spawn. Match the model to the work, not to the session.

- Delegate down for bulk and mechanical work: harvest, lookup, routine drafts, format conversion. This holds even when the session runs on a flagship model.
- Delegate up for hard thinking: complex decomposition and planning go to a stronger model. Execute and synthesize in the main loop.
- The main loop keeps final synthesis, judgment and the output for the user. A delegated agent returns a plan or an analysis, never the finished deliverable.
- Use a workflow with an explicit model per stage for multi-step fan-out.
- The main loop cannot change its own model. If the whole session is on the wrong tier, say so and ask the user to switch.

---

## subagents-you-separation

Keep the data of separate projects separate. The specialist agents of one project use that project's connectors and tokens. They never touch the connectors of another project, and a repo never runs the work of another repo.

---

## subagents-cross-model

Reading, critique and research tasks may go to a model from another provider through your bridge skill. Synthesis and strategy never leave the main model. When a tracked task completes, append one event to the activity log. The main loop is the router: classify the task, pick the cheapest specialist, start it and synthesize the result. Details: [`harness_reference.md#subagents`](harness_reference.md#subagents).

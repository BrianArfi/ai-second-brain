# CLAUDE.md slim map (15 Oct 2026)

> Plan item B1. `CLAUDE.md` was 82,954 bytes, now 60,900 (about 30 KB outside the managed sections, from about 52 KB). Blocks below moved verbatim into [`claude_md_detail.md`](claude_md_detail.md); `CLAUDE.md` keeps a condensed statement plus a link. The `ASB:MANAGED` sections (about 31 KB) are untouched: the desktop app rewrites them, and slimming them is plan item C3. Line numbers refer to `CLAUDE.md` before this change.

| Section | Old lines | Moved bytes | Kept bytes | Destination anchor |
| :--- | :--- | ---: | ---: | :--- |
| Header blockquote | 3-3 | 328 | 294 | [`#header-note`](claude_md_detail.md#header-note) |
| Workflow Routing table (full rows) | 20-40 | 2716 | 1749 | [`#workflow-routing-table`](claude_md_detail.md#workflow-routing-table) |
| Bias to DOING, not reporting (standing rule) | 42-51 | 1971 | 759 | [`#bias-to-doing`](claude_md_detail.md#bias-to-doing) |
| Never claim an action that has not happened (standing rule, hard) | 53-57 | 1024 | 533 | [`#never-claim-unexecuted-action`](claude_md_detail.md#never-claim-unexecuted-action) |
| A question is a question, not a work order (standing rule, hard) | 59-63 | 737 | 404 | [`#question-not-work-order`](claude_md_detail.md#question-not-work-order) |
| Done means done (standing rule) | 65-65 | 474 | 306 | [`#done-means-done`](claude_md_detail.md#done-means-done) |
| Doing is not deciding (companion, standing) | 67-72 | 1041 | 534 | [`#doing-is-not-deciding`](claude_md_detail.md#doing-is-not-deciding) |
| Every meeting -> MoM + action items (standing rule) | 74-74 | 698 | 390 | [`#every-meeting-mom`](claude_md_detail.md#every-meeting-mom) |
| Standing rules for any gather->synthesize task | 76-79 | 641 | 377 | [`#gather-synthesize-rules`](claude_md_detail.md#gather-synthesize-rules) |
| Every outgoing message defaults to English | 92-92 | 624 | 418 | [`#outgoing-language-default`](claude_md_detail.md#outgoing-language-default) |
| Double approval for YourManager and Teammate: steps | 102-104 | 574 | 342 | [`#YourManager-Teammate-approval-steps`](claude_md_detail.md#YourManager-Teammate-approval-steps) |
| Double approval for every email to a third party | 106-106 | 419 | 393 | [`#third-party-email-approval`](claude_md_detail.md#third-party-email-approval) |
| Send AS the owner, never the Claude bot | 108-108 | 879 | 392 | [`#send-as-owner`](claude_md_detail.md#send-as-owner) |
| Every reply draft shows what it answers | 110-110 | 606 | 328 | [`#reply-draft-shows-original`](claude_md_detail.md#reply-draft-shows-original) |
| Technical ground truth: the GitHub estate index | 127-131 | 1472 | 445 | [`#github-estate-index`](claude_md_detail.md#github-estate-index) |
| You separate repo: paths and hard data separation | 137-139 | 881 | 392 | [`#you-repo-detail`](claude_md_detail.md#you-repo-detail) |
| Repo & Platform: checkouts, auto-commit, memory, ledger lock | 151-176 | 3233 | 810 | [`#repo-platform-checkouts`](claude_md_detail.md#repo-platform-checkouts) |
| Skill behavior changes an entry in CHANGELOG.md | 180-202 | 1486 | 328 | [`#changelog-rule`](claude_md_detail.md#changelog-rule) |
| Ledger Discipline: why | 208-208 | 371 | 187 | [`#ledger-intro`](claude_md_detail.md#ledger-intro) |
| Ledger Discipline: the trigger and the hooks | 222-224 | 896 | 353 | [`#ledger-trigger`](claude_md_detail.md#ledger-trigger) |
| Ledger Discipline: propagation, links, commands, keeping small | 228-237 | 1278 | 751 | [`#ledger-propagation`](claude_md_detail.md#ledger-propagation) |
| Work-tree node rule: single taxonomy and portfolio alias | 245-247 | 478 | 247 | [`#worktree-node-taxonomy`](claude_md_detail.md#worktree-node-taxonomy) |
| Work-tree node rule: when the node is not obvious | 260-266 | 1163 | 584 | [`#worktree-node-ask`](claude_md_detail.md#worktree-node-ask) |
| Google Workspace: versions, overwrite, publish checks, email, sharing, verification | 274-281 | 3222 | 635 | [`#google-workspace-bullets`](claude_md_detail.md#google-workspace-bullets) |
| Answer Budget: wordlist note and first three bullets | 292-296 | 704 | 320 | [`#answer-budget-core`](claude_md_detail.md#answer-budget-core) |
| Answer Budget: not covered and machine check | 302-304 | 618 | 279 | [`#answer-budget-coverage`](claude_md_detail.md#answer-budget-coverage) |
| No AI Slop: scope and order | 307-309 | 697 | 402 | [`#no-ai-slop-intro`](claude_md_detail.md#no-ai-slop-intro) |
| ASD-STE100 on by default | 311-311 | 968 | 580 | [`#ste-rule`](claude_md_detail.md#ste-rule) |
| Never work from a translation (standing rule, hard) | 313-315 | 844 | 460 | [`#never-work-from-translation`](claude_md_detail.md#never-work-from-translation) |
| Anything sent as the owner is written in the owner's measured voice | 319-319 | 1119 | 519 | [`#owner-voice-rule`](claude_md_detail.md#owner-voice-rule) |
| Permission asks and reports on my own actions are plain human language | 323-323 | 624 | 438 | [`#plain-language-permission-asks`](claude_md_detail.md#plain-language-permission-asks) |
| No AI Slop: not covered, no-send, hooks | 327-331 | 970 | 494 | [`#slop-gate-tail`](claude_md_detail.md#slop-gate-tail) |
| Every Link Resolves, And Every File Named Is Linked | 335-335 | 485 | 326 | [`#link-resolves-rule`](claude_md_detail.md#link-resolves-rule) |
| Draft Review (before showing to the owner) | 338-340 | 532 | 315 | [`#draft-review-gate`](claude_md_detail.md#draft-review-gate) |
| Handing Over Files | 344-350 | 1246 | 463 | [`#handing-over-files`](claude_md_detail.md#handing-over-files) |
| Drive Operation Verification | 353-353 | 431 | 192 | [`#drive-operation-verification`](claude_md_detail.md#drive-operation-verification) |
| Subagents: pick the cheapest row | 371-371 | 104 | 109 | [`#subagents-intro-note`](claude_md_detail.md#subagents-intro-note) |
| Subagents: announce the plan, don't gate on it | 373-379 | 790 | 353 | [`#subagents-announce-plan`](claude_md_detail.md#subagents-announce-plan) |
| Subagents: Haiku 100k rule | 381-385 | 875 | 357 | [`#subagents-haiku-100k`](claude_md_detail.md#subagents-haiku-100k) |
| Subagents: delegation goes both ways | 387-392 | 1486 | 427 | [`#subagents-delegation`](claude_md_detail.md#subagents-delegation) |
| Subagents: You and Work data separation | 394-394 | 282 | 245 | [`#subagents-you-separation`](claude_md_detail.md#subagents-you-separation) |
| Subagents: cross-model offload, GLM mode, router, activity log | 396-396 | 799 | 306 | [`#subagents-cross-model`](claude_md_detail.md#subagents-cross-model) |

Check run on 15 Oct 2026: every moved block is a substring of `claude_md_detail.md`, and the `ASB:MANAGED` region of `CLAUDE.md` is byte-identical to before.

## Fidelity check

Run on 15 Oct 2026. Compared the last `CLAUDE.md` before the slim (commit `0d20e24cc^`) with the current `CLAUDE.md` and `claude_md_detail.md`, rule by rule: each condensed sentence against every obligation, number, name, exception and gate of the original. The full original text is still in `claude_md_detail.md`; this check is about what the condensed sentence in `CLAUDE.md` says on its own. The `ASB:MANAGED` blocks were not touched (checked byte for byte against `HEAD`).

Rules that kept everything and needed no change: never claim an unexecuted action; a question is a question; done means done; the YourManager and Teammate two-turn approval (names, both ids, every channel, separate turns, restart on edit, `--approved` after the second); third-party email approval (domain, two turns, batch counts as the first, no recall); outgoing language default; Slack confirm and handle rules; Ringkasan block (2 to 4 bullets, plain Indonesian, 60 words, skip at two sentences or fewer, outside the ceiling); the five channel ceilings (120, 80, 150, 60, 40) and the lift on request; never work from a translation (stop, read back in the original language, numbered, one ambiguity, wait, before any change, outranks bias to doing, output stays English); the owner counts as a human; `/learn` offer; link resolves; draft review; Drive verification; Haiku 100k (85k, chunk file, never the chat reply); delegation both ways; You data separation; ledger table and node table.

| Rule | Obligation the condensed sentence had dropped or softened | Fix in `CLAUDE.md` |
| :--- | :--- | :--- |
| Routing row: RCA | "3 owned prevention actions" | Added to the row |
| Routing row: sync | "never hand-edit the public repo" | Added to the row |
| Bias to DOING | Partial data: analyse what exists and state the limits. A gap in another team's domain gets a written proposal | Both added |
| Every meeting -> MoM | the owner's own items are auto-captured, so never duplicate. Everything else stays in the MoM, untracked | Both added |
| YourManager and Teammate approval | If either approval is missing, the message does not go out | Added |
| Send AS the owner | No environment bypass for `--approved`. Include the permalink the command prints | Both added |
| Reply draft shows original | Applies in chat and in files | Added |
| Checkouts | Push before you publish. A file the owner opens goes to the checkout this session runs in. Run `link_guard.py` from that checkout | All three added |
| Ledger: keeping small | At most 5 chases a day in the morning update. `work_tree.json` is not one of the four ledgers | Both added |
| Work-tree node: not obvious | Never one question per record, never mid-flow | Added |
| ASD-STE100 | One word per meaning, noun clusters of three words maximum | Both added |
| the owner's voice | No bullet list under three parallel items | Added |
| Plain-language permission asks | Applies on screen or aloud, and to Talk Mode | Added |
| No AI Slop: not covered | Never restructure a templated document | Added |
| Subagents: announce the plan | If the plan changes mid-task, say the new routing in one line | Added |
| Subagents: cross-model | On completing a tracked task, append one event via `activity_log.py` | Added |

Left in the detail file on purpose, because they are mechanism or history and no obligation depends on them: the 12 Aug, 25 Aug and 20 Sep incidents, the `portfolio.json` alias file, the list of banned phrases under "never claim", the Drive revision and format-pass mechanics, the artifact deploy hash-URL note, `claude_fallback` and the GLM flag file. After the edits `CLAUDE.md` grew by about 1.1 KB (61,024 to 62,156 bytes).

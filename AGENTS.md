# AGENTS.md

Instructions for Codex and any other agent that reads `AGENTS.md`. This is ASB Core, the open-source AI Second Brain harness. It was built for Claude Code, and the rules are the same for every agent, so they live in one place and are linked here, not copied.

## Read this first

1. **`CLAUDE.md`** is your operating manual: who the user is, their projects, house rules, tool routing, approval gates and standing rules. Read it before every task. If it does not exist yet, the user has not run setup: read [`CLAUDE.md.template`](CLAUDE.md.template) (the structure and the default rules) and follow [`.claude/commands/setup.md`](.claude/commands/setup.md) to interview them and write it.
2. [`docs/HOW_IT_WORKS.md`](docs/HOW_IT_WORKS.md) for the daily loop, [`docs/COMMANDS.md`](docs/COMMANDS.md) for every command, [`docs/harness_reference.md`](docs/harness_reference.md) for tool and repository mechanics.

## Where the procedures are

| What | Where |
| :--- | :--- |
| Recurring work (slash commands) | `.claude/commands/<name>.md` |
| Subagent roles (drafter, reviewer, harvester) | `.claude/agents/<name>.md` |
| Skills (scripts that touch real services) | `.agent/skills/<name>/SKILL.md` |
| Helper scripts | `.agent/scripts/` |

A request in plain words and an explicit command name follow the same file. For example, "write up this morning's meeting" and `/meeting-notes` both follow [`.claude/commands/meeting-notes.md`](.claude/commands/meeting-notes.md). Open that file and do what it says. Treat an `@path` reference inside a command as a file to open from the repository root.

## Adapting Claude-specific syntax

Commands and skills are written for Claude Code. In Codex, keep the workflow and use the tools your runtime has:

- A "subagent" step becomes a separate pass or a delegated task, if your runtime has one. If not, do the step yourself and say so.
- Hooks in `.claude/hooks/` and `.claude/settings.json` are Claude Code features and do not run in other agents. The rules they enforce still apply: follow them by hand.
- If a required source, tool or review is unavailable, say so in your reply. Do not fake it.

## Approval gates (apply in every agent)

The approval rules are in the "Approval Gates" section of `CLAUDE.md`. In short: show the draft, then wait for a yes before anything leaves this machine (a message, an email, a published document, a ticket). Never skip the gate because the agent is a different one.

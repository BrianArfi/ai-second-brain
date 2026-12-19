---
name: dashboard-updater
description: Refreshes Dashboard.md from Drive, Calendar, and Slack in one pass. Use when the dashboard has gone stale, rather than editing it by hand.
---

If LOCAL.md exists in this folder, read it first: it holds this workspace's own names, paths and ids.

# Dashboard Update Skill

The **Dashboard Update Skill** is a centralized automation routine designed to synchronize the local Product Dashboard (`Dashboard.md`) with the latest developments across Google Drive, Google Calendar, and Slack.

## Purpose
To eliminate manual effort in keeping the product dashboard relevant. This skill aggregates:
- **Roadmap Updates**: Pulls the latest statuses from the Q2 Roadmap docs in the work Drive.
- **Calendar Focus**: Syncs the upcoming week's focus using the Google Calendar Connector.
- **Slack Intelligence**: Synthesizes recent discussions (blockers, alignments) into a daily briefing.

## Usage
Run the following command to trigger a full synchronization:
```bash
python3 .agent/skills/dashboard-updater/scripts/dashboard_sync.py
```

## Architecture
1. **Collector Layer**: Invokes `gcal_manager.py`, `gdrive_manager.py`, and `slack_client.py` to gather raw data.
2. **Synthesis Layer**: Uses LLM-ready formatting to summarize Slack discussions and roadmap changes.
3. **Writer Layer**: Updates the specific sections in `Dashboard.md` while preserving custom user notes.

## Dependencies
- `Google Calendar Connector` (work profile)
- `Work Drive Connector`
- `Slack Connector` (User Token required for search)

## Settings
`dashboard_sync.py` reads three env vars. Defaults are the generic ones:
- `DASHBOARD_CAL_PROFILE` (default `work`): the calendar profile for `gcal_manager.py sweep`.
- `DASHBOARD_DRIVE_CONNECTOR` (default `work-drive-connector`): the folder name of the Drive connector skill.
- `DASHBOARD_LABEL` (default `WORK`): the tag in the Calendar Focus heading when the sync fails.

---
name: Master Product List Updater
description: A skill to systematically update the Master Product List (Google Sheet and Doc formats) after a new feature or PRD is created, using the Google Sheets API.
---

If LOCAL.md exists in this folder, read it first: it holds this workspace's own names, paths and ids.

# Master Product List Updater

This skill automates the registration of new features and PRDs into the roadmap tracking ecosystem. It ensures that local Markdown, Google Docs, and Google Sheets are synchronized in a single step.

## Automated Workflow

When a PRD is finalized (State 4):
1. Use the `register_prd.py` script to update all destinations.
2. The script will:
    - Update `Master_Product_List_Restructured.md` (Local).
    - Update the corresponding Google Doc on the work Drive.
    - Insert/Update rows in the "Master Product List & Breakdown (MECE)" Google Sheet tab.

## Usage

```bash
python3 .agent/skills/master-product-list/register_prd.py \
  --component "Core Platform" \
  --feature "ExampleProgram Legacy Sync" \
  --details "Event-driven sync pipeline; product data, pricing, and stock write-back; delta sync" \
  --version "V1 Phase" \
  --status "Full" \
  --url "https://docs.google.com/document/d/<DOC_ID>/edit" \
  --title "PRD Seller Portal ExampleProgram Legacy Sync"
```

## Sheet Integrity
The script uses `batchUpdate` to insert rows into the correct Component block in the Google Sheet (ID from env `MASTER_LIST_SHEET_ID` or the same key in `local.json`), preserving the hierarchical layout.

## Workspace settings
The script reads three values, each from an env var first, then the same key in `local.json` next to this file, then a default:

| Value | Env var and local.json key | Default |
|---|---|---|
| Local list file (path from repo root) | `MASTER_LIST_MD` | `Master_Product_List_Restructured.md` |
| Google Sheet id | `MASTER_LIST_SHEET_ID` | none, the sheet step needs it |
| Drive connector folder | `MASTER_LIST_CONNECTOR` | `work-drive-connector`, or the one other primary `*-drive-connector` |

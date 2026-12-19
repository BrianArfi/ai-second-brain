# Example scenarios for project-tracking-update

## Scenario A: Task Completed - "RBAC Requirements Finalized"

1. **Dashboard Priorities**: Mark `[x] Review RBAC Requirements`.
2. **Dashboard Summary**: Add `- [x] **[Acme Seller]** RBAC Requirements Finalized`.
3. **Project Table**: Update Seller Portal backlog. Next Action: "Order Fulfillment Workflow".
4. **todo.md**: Search "RBAC" - found in 2 places. Mark both `[x]`.
5. **Ledger**: Was RBAC blocking an external item? Check `waiting_watchdog.py report` / `commitment_ledger.py report`, close if resolved.
6. **Backlog**: Mark RBAC done in `Clients/Acme/Seller Portal/backlog.md`.
7. **Verification**: Grep "RBAC" across `Dashboard.md`, `todo.md`, and the ledger reports. Found an old `P0: RBAC` in the backlog? Mark it `[x]` too. No conflicts found.

## Scenario B: External Dependency Resolved - "Alex delivered the roadmap reframe"

1. **Dashboard**: Update Advisor's Note to reflect that the blocker is resolved.
2. **Dashboard Summary**: Add `- [x] **[Acme]** Alex delivered Q2 roadmap reframe`.
3. **Project Table**: Update milestone in relevant Acme section.
4. **todo.md**: Find "Follow up Alex on Q2 Roadmap reframing" and mark `[x]`.
5. **Ledger**:
    - `waiting_watchdog.py close <WAIT-id> --note "Alex delivered the Q2 roadmap reframe, <link>"`.
    - If it unblocks a new self-task, `commitment_ledger.py add ...` for "Review Alex's reframe and provide feedback".
6. **Backlog**: N/A (strategic item, not engineering task).
7. **Verification**: Grep "Alex" and "roadmap" in `waiting_watchdog.py report --all` and `todo.md` - ensure no stale references remain active.

## Scenario C: Overdue Detection during Daily Update

1. `python3 .agent/skills/waiting-watchdog/scripts/waiting_watchdog.py report` - breached items already sort to the top with age and an ESCALATE flag, this is the scan.
2. Found: Alex's "Reframe roadmap" shows 🚨 ESCALATE, breached 2 days.
3. Nothing to hand-edit in the ledger for this - the status is computed from `since` + `sla_hours` on every report run.
4. Update Dashboard Advisor's Note: "🔴 1 overdue: Alex's roadmap reframe (breached 2d). Suggest Slack follow-up."
5. No changes needed in todo.md or backlog (task not completed, just flagged).

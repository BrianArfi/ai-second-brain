#!/usr/bin/env bash
# Book the daily one-hour "Secondary priorities" block on the Work calendar.
# Usage: book_secondary_block.sh <YYYY-MM-DD> <HH:MM start> <HH:MM end> <desc file>
set -eu
cd .
day="$1"; start="$2"; end="$3"; desc_file="$4"
python3 .agent/skills/google-calendar-connector/gcal_manager.py create --profile work \
  --summary "Focus: secondary priorities (daily hour)" \
  --start "${day}T${start}:00" --end "${day}T${end}:00" \
  --no-meet --desc "$(cat "$desc_file")"

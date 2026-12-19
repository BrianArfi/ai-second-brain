#!/usr/bin/env python3
"""Owner-name normalisation for the batch files.

The waiting-on ledger stores the owner as free text, so one person appears under
several spellings and the chase queue splits them into separate bundles. This
map collapses only the cases that are certain. It does NOT merge two people who
only share a first name: different people with similar names.

The entries below are placeholders that show the shape. Replace them with the
spellings your own ledger holds.
"""

ALIASES = {
    "Alex": "Alex Doe",
    "Alex D.": "Alex Doe",
    "Sam Roe / Kim Poe": "Sam Roe",
}

def canonical(name):
    n = (name or "unknown").strip()
    return ALIASES.get(n, n)

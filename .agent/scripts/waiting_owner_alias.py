#!/usr/bin/env python3
"""Owner-name normalisation for the batch files.

The waiting-on ledger stores the owner as free text, so one person appears under
several spellings and the chase queue splits them into separate bundles. This
map collapses only the cases that are certain. It does NOT merge Mohammad Ali
with Teammate, or Teammate with Teammate: different
people with similar names.
"""

ALIASES = {
    "Teammate Yuda": "Teammate Tri Yuda",
    "Teammate": "Teammate Tri Yuda",
    "Teammate Tri Yuda, Teammate Ur Rahman": "Teammate Tri Yuda",
    "Teammate Yuda and Teammate Rahman": "Teammate Tri Yuda",
    "Teammate Meer (ExampleVendor)": "Teammate Meer",
    "Teammate Meer / Teammate Tahir": "Teammate Meer",
    "Teammate Teammate and Teammate Meer": "Teammate Meer",
    "Teammate / Teammate / Teammate (ExampleVendor)": "Teammate Rasheed",
    "Teammate Teammate and Alex Teammate": "Teammate Teammate",
    "Teammate Singh": "Teammate Dev Singh",
    "Teammate Dev Singh / ExampleCo": "Teammate Dev Singh",
    "Teammate Dev Singh, Teammate Teammate, Teammate Rahman": "Teammate Dev Singh",
    "Teammate Teammate": "Teammate Shahin",
    "Teammate (Teammate) Shahin": "Teammate Shahin",
    "Teammate Shahin": "Teammate Shahin",
    "Teammate Shahin and Teammate": "Teammate Shahin",
    "Teammate, Teammate, Teammate": "Teammate",
    "Teammate and Teammate": "Teammate",
    "Teammate and Teammate": "Teammate",
    "Rita": "Rita Alali",
    "Teammate / Teammate": "Teammate",
    "YourManager Teammate Labna": "YourManager Teammate",
    "Teammate, Teammate Ismail, Amr Teammate (Finance)": "Teammate",
    "Teammate Al Helal": "Teammate Teammate",
    "Teammate Helal": "Teammate Teammate",
    "Teammate": "Teammate",
    "Teammate": "Teammate",
    "Teammate Teammate": "Teammate Al Ashqar",
    "Fadi Jihad Abu Teammate": "Teammate",
    "Ruba Al Teammate": "Teammate",
    "Ruba": "Teammate",
    "Teammate / Teammate Wahba": "Teammate",
    "Teammate / Teammate Teammate": "Teammate",
    "Teammate": "Teammate",
    "Teammate / Teammate Ismail / Teammate Teammate": "Teammate",
    "Marta": "Marta Babiano",
    "Teammate Sanka, Teammate Teammate, Teammate Meer": "Teammate Sanka",
    "Teammate & Teammate": "Teammate Raza",
    "Muhammad Ali": "Mohammad Ali",
}

def canonical(name):
    n = (name or "unknown").strip()
    return ALIASES.get(n, n)

"""
audit_data.py
=============
Extracts key distributions from classified_lmic_records.csv and
indigenous_records.csv for dashboard building.
Prints JSON-formatted summary to console.
"""

import csv
import sys
import json
from collections import Counter, defaultdict

csv.field_size_limit(sys.maxsize)

LMIC_CSV  = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\classified_lmic_records.csv"
IND_CSV   = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_records.csv"
IND2_CSV  = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_confirmed.csv"
NAR_CSV   = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\narrative_summaries_study2.csv"

PERIODS = ["2001-2005", "2006-2010", "2011-2015", "2016-2020", "2021-2025"]

def assign_period(year_str):
    try:
        y = int(year_str)
    except:
        return "Unknown"
    for p in PERIODS:
        s, e = int(p[:4]), int(p[5:])
        if s <= y <= e:
            return p
    return "Unknown"

# ── LMIC records ──────────────────────────────────────────────────────────────
lmic_rows = []
with open(LMIC_CSV, "r", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        row["period"] = assign_period(row.get("pub_year", ""))
        lmic_rows.append(row)

# Volume by period
vol_by_period = Counter(r["period"] for r in lmic_rows)

# Authorship type by period
auth_by_period = defaultdict(Counter)
for r in lmic_rows:
    auth_by_period[r["period"]][r.get("authorship_type", "U")] += 1

# Detection method
detection = Counter(r.get("lmic_detection_method", "") for r in lmic_rows)

# Study design (classified records only)
designs = Counter(r.get("study_design", "") for r in lmic_rows if r.get("study_design"))

# LMIC region (classified records only)
regions = Counter(r.get("lmic_region", "") for r in lmic_rows if r.get("lmic_region"))

# Global surgery themes (classified records only)
themes = Counter()
for r in lmic_rows:
    if r.get("global_surgery_theme"):
        for t in r["global_surgery_theme"].split("; "):
            if t.strip():
                themes[t.strip()] += 1

# LMIC countries detected
countries = Counter()
for r in lmic_rows:
    for c in r.get("lmic_countries_detected", "").split(" | "):
        c = c.strip()
        if c:
            countries[c] += 1

# Study design by period
design_by_period = defaultdict(Counter)
for r in lmic_rows:
    if r.get("study_design"):
        design_by_period[r["period"]][r["study_design"]] += 1

# ── Indigenous records ────────────────────────────────────────────────────────
ind_rows = []
for fp in [IND_CSV, IND2_CSV]:
    try:
        with open(fp, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row["period"] = assign_period(row.get("pub_year", ""))
                ind_rows.append(row)
    except FileNotFoundError:
        pass

ind_by_period = Counter(r["period"] for r in ind_rows)
ind_keywords  = Counter()
for r in ind_rows:
    for kw in r.get("indigenous_keywords_found", "").split("; "):
        kw = kw.strip()
        if kw:
            ind_keywords[kw] += 1

# ── Narratives ────────────────────────────────────────────────────────────────
narratives = {}
with open(NAR_CSV, "r", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        narratives[row["period"]] = {
            "n": row.get("n_abstracts_analysed", ""),
            "text": row.get("narrative", "")[:300] + "..."
        }

# ── Print summary ─────────────────────────────────────────────────────────────
summary = {
    "lmic_total": len(lmic_rows),
    "vol_by_period": dict(sorted(vol_by_period.items())),
    "auth_by_period": {p: dict(auth_by_period[p]) for p in PERIODS},
    "detection_method": dict(detection),
    "study_designs": dict(designs.most_common(10)),
    "lmic_regions": dict(regions.most_common()),
    "global_surgery_themes": dict(themes.most_common()),
    "top_countries": dict(countries.most_common(20)),
    "design_by_period": {p: dict(design_by_period[p].most_common(5)) for p in PERIODS},
    "indigenous_total": len(ind_rows),
    "indigenous_by_period": dict(sorted(ind_by_period.items())),
    "indigenous_top_keywords": dict(ind_keywords.most_common(10)),
    "narrative_preview": narratives,
}

print(json.dumps(summary, indent=2))

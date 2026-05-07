"""
audit_periods.py
================
Extracts exact per-period counts for themes, countries, and regions
from surgical_lmic_records.csv and sensitivity_llic_records.csv.
Prints JSON for dashboard building.
"""
import csv, sys, json
from collections import Counter, defaultdict
csv.field_size_limit(sys.maxsize)

SURGICAL = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\surgical_lmic_records.csv"
SENSITIVE= r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\sensitivity_llic_records.csv"

PERIODS = ["2001-2005","2006-2010","2011-2015","2016-2020","2021-2025"]

def period(y):
    try: y=int(y)
    except: return "Unknown"
    for p in PERIODS:
        if int(p[:4])<=y<=int(p[5:]): return p
    return "Unknown"

def load(fp):
    rows=[]
    with open(fp,"r",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row["_period"]=period(row.get("pub_year",""))
            rows.append(row)
    return rows

surgical = load(SURGICAL)
sensitive= load(SENSITIVE)

# ── Themes by period (surgical corpus) ───────────────────────────────────────
theme_by_period = defaultdict(Counter)
for r in surgical:
    t = r.get("surgical_theme","").strip()
    if t:
        theme_by_period[r["_period"]][t] += 1

# ── Countries by period (sensitivity corpus) ──────────────────────────────────
country_by_period = defaultdict(Counter)
for r in sensitive:
    cs = r.get("lmic_countries_detected","") or r.get("country_resolved","")
    for c in cs.replace(" | ","|").split("|"):
        c=c.strip()
        if c and c not in ("Georgia",):
            country_by_period[r["_period"]][c] += 1

# ── Regions by period (surgical corpus) ───────────────────────────────────────
region_by_period = defaultdict(Counter)
for r in surgical:
    reg = r.get("lmic_region","").strip()
    if reg:
        region_by_period[r["_period"]][reg] += 1

# ── Authorship by period (surgical corpus, typed only) ────────────────────────
auth_by_period = defaultdict(Counter)
for r in surgical:
    t = r.get("authorship_type_resolved", r.get("authorship_type","U"))
    if t != "U":
        auth_by_period[r["_period"]][t] += 1

# ── Volume ────────────────────────────────────────────────────────────────────
vol_surgical  = Counter(r["_period"] for r in surgical)
vol_sensitive = Counter(r["_period"] for r in sensitive)

out = {
    "volume": {
        "surgical":  {p: vol_surgical[p]  for p in PERIODS},
        "sensitive": {p: vol_sensitive[p] for p in PERIODS},
    },
    "themes_by_period": {
        p: dict(theme_by_period[p].most_common(10)) for p in PERIODS
    },
    "countries_by_period": {
        p: dict(country_by_period[p].most_common(12)) for p in PERIODS
    },
    "regions_by_period": {
        p: dict(region_by_period[p].most_common()) for p in PERIODS
    },
    "auth_by_period": {
        p: dict(auth_by_period[p]) for p in PERIODS
    },
}

print(json.dumps(out, indent=2))

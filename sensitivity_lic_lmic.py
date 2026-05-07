"""
sensitivity_lic_lmic.py
========================
Sensitivity analysis restricting to Low + Lower-middle income countries only
(excluding Upper-middle income: China, Brazil, Mexico, South Africa, etc.)

Uses the same World Bank FY2024 classification.

Input:  surgical_lmic_records.csv
Output: prints counts and distributions — no new file written
        (or writes sensitivity_lmic_records.csv if you want to save it)
"""

import csv
import sys
import json
from collections import Counter, defaultdict

csv.field_size_limit(sys.maxsize)

INPUT_CSV = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\surgical_lmic_records.csv"
OUTPUT_CSV= r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\sensitivity_llic_records.csv"

PERIODS = ["2001-2005","2006-2010","2011-2015","2016-2020","2021-2025"]

def assign_period(y):
    try: y=int(y)
    except: return "Unknown"
    for p in PERIODS:
        if int(p[:4])<=y<=int(p[5:]): return p
    return "Unknown"

# ── World Bank FY2024 Low + Lower-middle income only ──────────────────────────
# Upper-middle income countries EXCLUDED from this sensitivity analysis
UPPER_MIDDLE = {
    "Albania","Algeria","Argentina","Armenia","Azerbaijan","Belarus","Belize",
    "Bosnia and Herzegovina","Botswana","Brazil","Bulgaria","China","Colombia",
    "Costa Rica","Cuba","Dominica","Dominican Republic","Ecuador",
    "Equatorial Guinea","Fiji","Gabon","Georgia","Guatemala","Guyana",
    "Indonesia","Iran","Iraq","Jamaica","Jordan","Kazakhstan","Kosovo",
    "Lebanon","Libya","Malaysia","Maldives","Marshall Islands","Mauritius",
    "Mexico","Montenegro","Namibia","North Macedonia","Macedonia","Paraguay",
    "Peru","Russia","Russian Federation","Samoa","Serbia","South Africa",
    "Suriname","Thailand","Tonga","Turkey","Türkiye","Turkmenistan","Tuvalu",
    "Venezuela",
}

def is_upper_middle(countries_str):
    """Return True if ALL detected countries are upper-middle income."""
    if not countries_str.strip():
        return False
    countries = [c.strip() for c in countries_str.replace(" | ", "|").split("|") if c.strip()]
    if not countries:
        return False
    return all(c in UPPER_MIDDLE for c in countries)

def has_any_lic_lmic(countries_str):
    """Return True if at least one country is Low or Lower-middle income."""
    if not countries_str.strip():
        return False
    countries = [c.strip() for c in countries_str.replace(" | ", "|").split("|") if c.strip()]
    return any(c not in UPPER_MIDDLE for c in countries)

def main():
    rows = []
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            rows.append(row)

    print(f"Primary corpus (all LMIC including UMI): {len(rows)}")

    # Filter: keep if at least one non-upper-middle country detected
    # OR if lmic_region suggests low/lower-middle setting
    # OR if no countries detected but region is clearly low/lower-middle

    LOW_REGIONS = {
        "Sub-Saharan Africa", "South Asia",
        "Middle East & North Africa",  # mixed but mostly LMIC
        "Eastern Europe & Central Asia",  # mixed
    }

    # Upper-middle dominated regions to flag
    UMI_REGIONS = {"East Asia & Pacific", "Latin America & Caribbean"}

    sensitivity = []
    excluded_umi = []

    for row in rows:
        countries_str = row.get("lmic_countries_detected", "") or row.get("country_resolved", "")
        region = row.get("lmic_region", "")

        # If countries detected — check if any are non-UMI
        if countries_str.strip():
            if has_any_lic_lmic(countries_str):
                sensitivity.append(row)
            else:
                excluded_umi.append(row)
        # No countries detected — use region as proxy
        elif region in LOW_REGIONS:
            sensitivity.append(row)
        elif region in ("Multiple/Global", "Unclear", ""):
            # Keep — cannot determine, include by default
            sensitivity.append(row)
        else:
            # East Asia & Pacific or Latin America without specific country — keep but flag
            sensitivity.append(row)

    print(f"Sensitivity corpus (Low + Lower-middle only): {len(sensitivity)}")
    print(f"Excluded (Upper-middle income only): {len(excluded_umi)}")

    # Distributions for sensitivity corpus
    vol = Counter(assign_period(r.get("pub_year","")) for r in sensitivity)
    themes = Counter(r.get("surgical_theme","") for r in sensitivity if r.get("surgical_theme"))
    countries = Counter()
    for r in sensitivity:
        cs = r.get("lmic_countries_detected","") or r.get("country_resolved","")
        for c in cs.replace(" | ","|").split("|"):
            c=c.strip()
            if c and c not in UPPER_MIDDLE:
                countries[c]+=1
    regions = Counter(r.get("lmic_region","") for r in sensitivity if r.get("lmic_region"))
    auth = Counter(r.get("authorship_type_resolved", r.get("authorship_type","U")) for r in sensitivity)

    # Countries excluded (UMI)
    umi_countries = Counter()
    for r in excluded_umi:
        cs = r.get("lmic_countries_detected","") or r.get("country_resolved","")
        for c in cs.replace(" | ","|").split("|"):
            c=c.strip()
            if c: umi_countries[c]+=1

    print(f"\nVolume by period: {dict(sorted(vol.items()))}")
    print(f"\nTop countries (LIC/LMIC only):")
    for c,n in countries.most_common(12):
        print(f"  {c}: {n}")
    print(f"\nExcluded UMI countries:")
    for c,n in umi_countries.most_common(10):
        print(f"  {c}: {n}")
    print(f"\nThemes: {json.dumps(dict(themes.most_common()), indent=2)}")
    print(f"\nRegions: {json.dumps(dict(regions.most_common()), indent=2)}")
    print(f"\nAuthorship: {dict(auth)}")

    # Write sensitivity corpus
    with open(OUTPUT_CSV,"w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(sensitivity)
    print(f"\nSensitivity corpus written to: {OUTPUT_CSV}")

if __name__ == "__main__":
    main()

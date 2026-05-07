"""
inspect_excluded.py
===================
Samples excluded records to understand what Haiku excluded and why.
Prints 20 random examples from the blank-theme excluded group.
"""
import csv, sys, json, random
csv.field_size_limit(sys.maxsize)
random.seed(42)

NONSURGICAL = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\nonsurgical_lmic_records.csv"

rows = []
with open(NONSURGICAL, "r", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        rows.append(row)

# Blank theme excluded
blank = [r for r in rows if not r.get("surgical_theme","").strip()]
themed = [r for r in rows if r.get("surgical_theme","").strip()]

print(f"Total excluded: {len(rows)}")
print(f"  Blank theme: {len(blank)}")
print(f"  Themed: {len(themed)}")

print(f"\n=== 20 random blank-theme excluded records ===\n")
sample = random.sample(blank, min(20, len(blank)))
for r in sample:
    print(f"PMID: {r['pmid']} | Year: {r.get('pub_year','')}")
    print(f"Title: {r.get('title','')[:120]}")
    print(f"Reason: {r.get('surgical_relevance_note','')}")
    print(f"Abstract: {r.get('abstract','')[:200]}")
    print()

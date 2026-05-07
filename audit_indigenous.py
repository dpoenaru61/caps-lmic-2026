"""
audit_indigenous.py
===================
Extracts topic/keyword/MeSH distributions from indigenous_records.csv
and indigenous_confirmed.csv to characterise the Indigenous arm.
"""
import csv, sys, json
from collections import Counter
csv.field_size_limit(sys.maxsize)

IND1 = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_records.csv"
IND2 = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_confirmed.csv"

PERIODS = ["2001-2005","2006-2010","2011-2015","2016-2020","2021-2025"]
def period(y):
    try: y=int(y)
    except: return "Unknown"
    for p in PERIODS:
        if int(p[:4])<=y<=int(p[5:]): return p
    return "Unknown"

rows = []
for fp in [IND1, IND2]:
    try:
        with open(fp,"r",encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rows.append(row)
    except: pass

print(f"Total Indigenous records: {len(rows)}")

# Period distribution
vol = Counter(period(r.get("pub_year","")) for r in rows)
print(f"\nVolume by period: {dict(sorted(vol.items()))}")

# MeSH terms
mesh = Counter()
for r in rows:
    for m in r.get("mesh_terms","").split("; "):
        m = m.strip()
        if m and len(m) > 3:
            mesh[m] += 1

print(f"\nTop 30 MeSH terms:")
for m,n in mesh.most_common(30):
    print(f"  {n:4d}  {m}")

# Keywords found
kw = Counter()
for r in rows:
    for k in r.get("indigenous_keywords_found","").split("; "):
        k=k.strip()
        if k: kw[k]+=1
print(f"\nKeywords matched:")
for k,n in kw.most_common(15):
    print(f"  {n:4d}  {k}")

# Journal distribution
journals = Counter(r.get("journal","") for r in rows)
print(f"\nTop journals:")
for j,n in journals.most_common(10):
    print(f"  {n:3d}  {j}")

# Publication types
pub_types = Counter()
for r in rows:
    for pt in r.get("publication_types","").split("; "):
        pt=pt.strip()
        if pt: pub_types[pt]+=1
print(f"\nPublication types:")
for pt,n in pub_types.most_common(10):
    print(f"  {n:3d}  {pt}")

# Sample titles to understand topics
import random
random.seed(42)
sample = random.sample(rows, min(25, len(rows)))
print(f"\n25 random titles:")
for r in sample:
    print(f"  [{r.get('pub_year','')}] {r.get('title','')[:100]}")

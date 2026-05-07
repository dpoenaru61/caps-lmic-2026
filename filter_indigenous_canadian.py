"""
filter_indigenous_canadian.py
==============================
Restricts Indigenous arm to papers with at least one Canadian-affiliated author.
Applies the same high-confidence Canadian detection logic as detect_canadian.py.

Input:  indigenous_records.csv + indigenous_confirmed.csv
Output: prints counts and sample titles
        writes indigenous_canadian_records.csv
"""
import csv, sys, re, json
from collections import Counter
csv.field_size_limit(sys.maxsize)

IND1 = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_records.csv"
IND2 = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_confirmed.csv"
OUT  = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_canadian_records.csv"

PERIODS = ["2001-2005","2006-2010","2011-2015","2016-2020","2021-2025"]
def period(y):
    try: y=int(y)
    except: return "Unknown"
    for p in PERIODS:
        if int(p[:4])<=y<=int(p[5:]): return p
    return "Unknown"

# High-confidence Canadian patterns (from detect_canadian.py)
HIGH_PATTERNS = [
    r"\bcanada\b", r"\bcanadian\b",
    r"\bontario\b", r"\bquebec\b", r"\bqu[eé]bec\b",
    r"\bbritish columbia\b", r"\balberta\b", r"\bsaskatchewan\b",
    r"\bmanitoba\b", r"\bnova scotia\b", r"\bnew brunswick\b",
    r"\bnewfoundland\b", r"\bnunavut\b", r"\bnorthwest territories\b",
    r"\byukon\b", r"\bprince edward island\b",
    r"\b(?:ON|QC|BC|AB|SK|MB|NS|NB|NL|PE|NT|NU|YT)\b",
    r"[A-Z]\d[A-Z]\s?\d[A-Z]\d",
]
HIGH_INSTITUTIONS = [
    "mcgill","montreal children","sickkids","hospital for sick children",
    "university of toronto","university of alberta","university of calgary",
    "university of british columbia","ubc","dalhousie","mcmaster",
    "bc children","cheo","stollery","iwk","university of manitoba",
    "university of saskatchewan","queen's university","university of montreal",
    "université de montréal","laval university","université laval",
    "université de sherbrooke","laurentian university","health sciences north",
    "northern ontario","alberta health services","bc cancer","sunnybrook",
    "university health network","cancer care ontario","cancercare manitoba",
]
high_re = re.compile("|".join(HIGH_PATTERNS), re.IGNORECASE)

def is_canadian(row):
    combined = " ".join([
        row.get("affiliations",""),
        row.get("first_author_affiliation",""),
        row.get("last_author_affiliation",""),
    ])
    if high_re.search(combined):
        return True
    t = combined.lower()
    return any(inst in t for inst in HIGH_INSTITUTIONS)

# Load all indigenous records
rows = []
fieldnames = None
for fp in [IND1, IND2]:
    try:
        with open(fp,"r",encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if fieldnames is None:
                fieldnames = reader.fieldnames
            for row in reader:
                rows.append(row)
    except FileNotFoundError:
        pass

print(f"Total Indigenous records: {len(rows)}")

# Filter to Canadian-affiliated
canadian = [r for r in rows if is_canadian(r)]
non_canadian = [r for r in rows if not is_canadian(r)]

print(f"Canadian-affiliated: {len(canadian)}")
print(f"Non-Canadian (excluded): {len(non_canadian)}")

# Period distribution
vol = Counter(period(r.get("pub_year","")) for r in canadian)
print(f"\nVolume by period: {dict(sorted(vol.items()))}")

# MeSH in Canadian subset
mesh = Counter()
for r in canadian:
    for m in r.get("mesh_terms","").split("; "):
        m=m.strip()
        if m and len(m)>3: mesh[m]+=1
print(f"\nTop MeSH terms:")
for m,n in mesh.most_common(20):
    print(f"  {n:3d}  {m}")

# Journals
journals = Counter(r.get("journal","") for r in canadian)
print(f"\nTop journals:")
for j,n in journals.most_common(8):
    print(f"  {n:3d}  {j}")

# All titles
print(f"\nAll titles in Canadian Indigenous corpus:")
for r in sorted(canadian, key=lambda x: x.get("pub_year","")):
    print(f"  [{r.get('pub_year','')}] {r.get('title','')[:110]}")

# Write output
with open(OUT,"w",newline="",encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
    w.writeheader()
    w.writerows(canadian)

print(f"\nOutput written: {OUT}")

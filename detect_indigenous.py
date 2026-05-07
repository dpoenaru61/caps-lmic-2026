"""
detect_indigenous.py
====================
Applies Indigenous Canadian topic detection to raw_records_study2.csv.
Operates independently of the LMIC pipeline (separate results section).

Detection is keyword + MeSH based — affiliation-agnostic.
No Canadian affiliation requirement: a study on Indigenous Canadian health
by any author team is in scope.

Produces:
  indigenous_records.csv  : confirmed Indigenous Canadian pediatric surgery papers
  indigenous_review.csv   : borderline cases for manual review

Adds columns:
  indigenous_keywords_found : matched keywords/MeSH
  indigenous_confidence     : 'high' | 'review'
"""

import csv
import sys

csv.field_size_limit(sys.maxsize)
import re
import os

INPUT_CSV         = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\raw_records_study2.csv"
OUTPUT_DIR        = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output"
INDIGENOUS_CSV    = os.path.join(OUTPUT_DIR, "indigenous_records.csv")
REVIEW_CSV        = os.path.join(OUTPUT_DIR, "indigenous_review.csv")

# ── Keyword lists ─────────────────────────────────────────────────────────────

# HIGH confidence — specific and unambiguous in Canadian context
HIGH_KEYWORDS = [
    r"\bfirst nations?\b",
    r"\bfirst[ -]nation\b",
    r"\bnative canadian\b",
    r"\bcanadian indigenous\b",
    r"\bindigenous canadian\b",
    r"\bindigenous child(?:ren)?\b",
    r"\binuit\b",
    r"\bm[eé]tis\b",
    r"\bnunavut\b",
    r"\bnorthwest territories\b",
    r"\byukon\b",
    r"\bnunavik\b",
    r"\bnunangat\b",
    r"\bnuna[tv]ut\b",
    r"\breserv(?:e|ation)\b.*\bcanad",    # "reserve" near "Canada"
    r"\bcanad.*\breserv(?:e|ation)\b",
    r"\bband council\b",
    r"\btreaty\b.*\bcanad",
    r"\breconciliation\b.*\bhealth\b",
    r"\btruth and reconciliation\b",
    r"\bcolonial(?:ism|ization)?\b.*\bhealth\b",
    r"\bresidential school\b",
    r"\bsixties scoop\b",
    # MeSH-derived (may appear in mesh_terms field)
    r"\bindians, north american\b",
    r"\bamerican indian\b",    # MeSH legacy term
    r"\bnative peoples\b",
]

# MEDIUM confidence — require Canadian context signal nearby or manual review
MEDIUM_KEYWORDS = [
    r"\bindigenous\b",          # Without "Canadian" qualifier — needs review
    r"\baboriginal\b",          # Used broadly; review needed
    r"\bnative\b",              # Very broad
    r"\btribal\b",
    r"\bremote communit(?:y|ies)\b",
    r"\brural indigenous\b",
    r"\bhealth dispar(?:ity|ities)\b.*\bindigenous\b",
    r"\bindigenous.*\bhealth dispar\b",
]

high_re   = re.compile("|".join(HIGH_KEYWORDS),   re.IGNORECASE)
medium_re = re.compile("|".join(MEDIUM_KEYWORDS),  re.IGNORECASE)


def classify_indigenous(title: str, abstract: str, mesh: str) -> tuple[str, list[str]]:
    """
    Returns (confidence, list_of_matched_keywords).
    confidence: 'high' | 'review' | 'none'
    """
    combined = " ".join([title, abstract, mesh])
    matched  = []

    high_matches = high_re.findall(combined)
    if high_matches:
        matched = list(set(m.lower() for m in high_matches))
        return "high", matched

    med_matches = medium_re.findall(combined)
    if med_matches:
        # Upgrade to high if any Canadian geographic signal also present
        canada_signal = bool(re.search(
            r"\bcanada\b|\bcanadian\b|\bontario\b|\bquebec\b|\balberta\b|\bbc\b|\bmanitoba\b",
            combined, re.IGNORECASE
        ))
        matched = list(set(m.lower() for m in med_matches))
        if canada_signal:
            return "high", matched
        return "review", matched

    return "none", []


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    counts = {"high": 0, "review": 0, "none": 0}

    EXTRA_FIELDS = ["indigenous_confidence", "indigenous_keywords_found"]

    with open(INPUT_CSV, "r", encoding="utf-8") as inf:
        reader     = csv.DictReader(inf)
        fieldnames = reader.fieldnames + EXTRA_FIELDS

        with open(INDIGENOUS_CSV, "w", newline="", encoding="utf-8") as ind_f, \
             open(REVIEW_CSV,     "w", newline="", encoding="utf-8") as rev_f:

            ind_w = csv.DictWriter(ind_f, fieldnames=fieldnames, extrasaction="ignore")
            rev_w = csv.DictWriter(rev_f, fieldnames=fieldnames, extrasaction="ignore")
            ind_w.writeheader()
            rev_w.writeheader()

            for row in reader:
                conf, keywords = classify_indigenous(
                    row.get("title",    ""),
                    row.get("abstract", ""),
                    row.get("mesh_terms",""),
                )
                row["indigenous_confidence"]     = conf
                row["indigenous_keywords_found"] = "; ".join(keywords)
                counts[conf] += 1

                if conf == "high":
                    ind_w.writerow(row)
                elif conf == "review":
                    rev_w.writerow(row)
                # "none" records are simply not written

    print("\n=== Indigenous Detection Complete ===")
    print(f"  High confidence:  {counts['high']}")
    print(f"  For manual review:{counts['review']}")
    print(f"  Not Indigenous:   {counts['none']}")
    print(f"\nOutputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

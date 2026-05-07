"""
detect_canadian.py
==================
Applies Canadian affiliation detection to raw_records_study2.csv.
Produces:
  - canadian_records.csv       : high + medium confidence Canadian-affiliated records
  - canadian_unresolved.csv    : records where Canadian affiliation is uncertain
  - non_canadian.csv           : records with no Canadian signal at all

Confidence tiers:
  high   — "Canada", province name/abbreviation, postal code, or named institution found
  medium — Canadian city or ambiguous institution name only
  none   — no Canadian signal detected
"""

import csv
import re
import os
import sys

# Increase CSV field size limit to handle long affiliation/abstract fields
csv.field_size_limit(sys.maxsize)

INPUT_CSV       = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\raw_records_study2.csv"
OUTPUT_DIR      = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output"
CANADIAN_CSV    = os.path.join(OUTPUT_DIR, "canadian_records.csv")
UNRESOLVED_CSV  = os.path.join(OUTPUT_DIR, "canadian_unresolved.csv")
NON_CANADIAN_CSV= os.path.join(OUTPUT_DIR, "non_canadian.csv")

# ── Match lists ───────────────────────────────────────────────────────────────

# HIGH confidence — direct country/province/territory identifiers
HIGH_PATTERNS = [
    r"\bcanada\b", r"\bcanadian\b",
    # Provinces & territories — full names
    r"\bontario\b", r"\bquebec\b", r"\bqu[eé]bec\b",
    r"\bbritish columbia\b", r"\balberta\b", r"\bsaskatchewan\b",
    r"\bmanitoba\b", r"\bnova scotia\b", r"\bnew brunswick\b",
    r"\bnewfoundland\b", r"\bpei\b", r"\bprince edward island\b",
    r"\bnunavut\b", r"\bnorthwest territories\b", r"\byukon\b",
    # Province abbreviations (word-boundary critical to avoid false matches)
    r"\b(?:ON|QC|BC|AB|SK|MB|NS|NB|NL|PE|NT|NU|YT)\b",
    # Canadian postal code pattern: A1A 1A1 or A1A1A1
    r"[A-Z]\d[A-Z]\s?\d[A-Z]\d",
]

# HIGH confidence — named Canadian pediatric surgery institutions
HIGH_INSTITUTIONS = [
    "mcgill", "montreal children", "mch", "muhc",
    "chu sainte-justine", "sainte-justine", "sainte justine",
    "hospital for sick children", "sickkids",
    "university of toronto", "university of alberta",
    "university of calgary", "university of british columbia", "ubc",
    "university of ottawa", "dalhousie", "mcmaster",
    "bc children", "british columbia children",
    "cheo", "children's hospital of eastern ontario",
    "stollery", "iwk", "izaak walton killam",
    "university of manitoba", "university of saskatchewan",
    "university of western ontario", "western university",
    "queen's university", "queens university",
    "university of montreal", "université de montréal",
    "laval university", "université laval",
    "université de sherbrooke", "sherbrooke",
    "northern ontario", "laurentian university",
    "health sciences north",
]

# MEDIUM confidence — cities that are predominantly Canadian but could be ambiguous
# To qualify as medium, a city match must be accompanied by at least one
# corroborating Canadian signal (see classify_canadian below)
MEDIUM_CITIES = [
    r"\btoronto\b", r"\bmontreal\b", r"\bvancouver\b",
    r"\bcalgary\b", r"\bedmonton\b", r"\bottawa\b",
    r"\bwinnipeg\b", r"\bhalifax\b", r"\bsaskatoon\b",
    r"\bregina\b", r"\bvictoria\b", r"\bst\.?\s?john'?s\b",
    r"\bfredericton\b", r"\bcharlottetown\b",
    r"\bwhitehorse\b", r"\byellowknife\b", r"\biqaluit\b",
    r"\bkingston\b",   # ambiguous (also Jamaica, UK)
    r"\bhamilton\b",   # ambiguous (also NZ, Bermuda)
    r"\blondon\b",     # highly ambiguous
    r"\bsudbury\b", r"\bthunder bay\b", r"\bkitchener\b",
    r"\bwaterloo\b",   # ambiguous but Waterloo ON is key research site
    r"\bguelph\b", r"\bburlington\b", r"\blethbridge\b",
    r"\bred deer\b", r"\bkamloops\b", r"\bkelowna\b",
    r"\bnanaimo\b", r"\babbotsford\b",
]

# Corroborating signals — must be genuinely Canada-specific
# Generic terms (university, hospital, children's) are excluded because they
# appear globally and do not disambiguate Canadian cities
CORROBORATING_PATTERNS = [
    # Explicit country/national identifier
    r"\bcanada\b", r"\bcanadian\b",
    # Province and territory full names
    r"\bontario\b", r"\bquebec\b", r"\bqu[eé]bec\b", r"\balberta\b",
    r"\bbritish columbia\b", r"\bmanitoba\b", r"\bsaskatchewan\b",
    r"\bnova scotia\b", r"\bnew brunswick\b", r"\bnewfoundland\b",
    r"\bnunavut\b", r"\bnorthwest territories\b", r"\byukon\b",
    r"\bprince edward island\b",
    # Province/territory two-letter abbreviations (must be word-bounded)
    r"\b(?:ON|QC|BC|AB|SK|MB|NS|NB|NL|PE|NT|NU|YT)\b",
    # Canadian postal code pattern
    r"[A-Z]\d[A-Z]\s?\d[A-Z]\d",
    # Named Canadian institutions not already in HIGH_INSTITUTIONS
    r"\bhealth sciences north\b",
    r"\bsunnybrook\b",
    r"\bmount sinai\b.*\btoronto\b",
    r"\bst\.?\s?michael'?s\b.*\btoronto\b",
    r"\buniversity health network\b",
    r"\buhn\b",
    r"\bcancercare manitoba\b",
    r"\bcancer care ontario\b",
    r"\balberta health services\b",
    r"\bbc cancer\b",
]

corroborating_re = re.compile("|".join(CORROBORATING_PATTERNS), re.IGNORECASE)

# ── Compile patterns ──────────────────────────────────────────────────────────

high_re   = re.compile("|".join(HIGH_PATTERNS), re.IGNORECASE)
medium_re = re.compile("|".join(MEDIUM_CITIES), re.IGNORECASE)


def check_institution_high(text: str) -> bool:
    t = text.lower()
    return any(inst in t for inst in HIGH_INSTITUTIONS)


def classify_canadian(affiliations: str, first_aff: str, last_aff: str) -> str:
    """
    Returns 'high', 'medium', or 'none'.

    high   — explicit Canada/province/postal code/named institution found
    medium — Canadian city found AND at least one corroborating signal
             (university, hospital, health centre, province abbreviation, etc.)
    none   — city match with no corroboration, or no Canadian signal at all
    """
    combined = " ".join([affiliations, first_aff, last_aff])

    if not combined.strip():
        return "none"

    if high_re.search(combined) or check_institution_high(combined):
        return "high"

    if medium_re.search(combined) and corroborating_re.search(combined):
        return "medium"

    return "none"


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    counts = {"high": 0, "medium": 0, "none": 0}

    with open(INPUT_CSV, "r", encoding="utf-8") as inf:
        reader = csv.DictReader(inf)
        fieldnames = reader.fieldnames + ["canadian_confidence"]

        with open(CANADIAN_CSV, "w", newline="", encoding="utf-8") as can_f, \
             open(UNRESOLVED_CSV, "w", newline="", encoding="utf-8") as unr_f, \
             open(NON_CANADIAN_CSV, "w", newline="", encoding="utf-8") as non_f:

            can_w = csv.DictWriter(can_f, fieldnames=fieldnames, extrasaction="ignore")
            unr_w = csv.DictWriter(unr_f, fieldnames=fieldnames, extrasaction="ignore")
            non_w = csv.DictWriter(non_f, fieldnames=fieldnames, extrasaction="ignore")

            can_w.writeheader()
            unr_w.writeheader()
            non_w.writeheader()

            for row in reader:
                conf = classify_canadian(
                    row.get("affiliations", ""),
                    row.get("first_author_affiliation", ""),
                    row.get("last_author_affiliation", ""),
                )
                row["canadian_confidence"] = conf
                counts[conf] += 1

                if conf == "high":
                    can_w.writerow(row)
                elif conf == "medium":
                    # Medium goes to unresolved for manual / LLM review
                    unr_w.writerow(row)
                else:
                    non_w.writerow(row)

    print("\n=== Canadian Detection Complete ===")
    print(f"  High confidence (Canadian):   {counts['high']}")
    print(f"  Medium confidence (unresolved): {counts['medium']}")
    print(f"  No Canadian signal:           {counts['none']}")
    print(f"\nOutputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

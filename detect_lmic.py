"""
detect_lmic.py
==============
Applies LMIC detection to canadian_records.csv (output of detect_canadian.py).

Two-stage detection:
  Stage 1 — Affiliation-based: checks author affiliations for any LMIC country name
  Stage 2 — LLM-based: for records where affiliations are sparse/absent,
             uses Claude API to extract study setting from abstract

World Bank 2024 income classification (fixed list):
  Low income + Lower-middle income + Upper-middle income
  Source: World Bank Country and Lending Groups FY2024
  https://datahelpdesk.worldbank.org/knowledgebase/articles/906519

Produces:
  lmic_records.csv        : confirmed LMIC-collaborative records (both arms)
  lmic_unresolved.csv     : sent to LLM stage 2
  lmic_negative.csv       : Canadian records with no LMIC signal

Also adds columns:
  lmic_countries_detected : pipe-separated list of LMIC countries found in affiliations
  lmic_detection_method   : 'affiliation' | 'llm_abstract' | 'none'
  lmic_llm_setting        : LLM-extracted study setting (if stage 2 applied)
  authorship_type         : 1–4 typology (see below)
"""

import csv
import sys

csv.field_size_limit(sys.maxsize)
import re
import os
import time
import json
import anthropic

INPUT_CSV      = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\canadian_records.csv"
OUTPUT_DIR     = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output"
LMIC_CSV       = os.path.join(OUTPUT_DIR, "lmic_records.csv")
UNRESOLVED_CSV = os.path.join(OUTPUT_DIR, "lmic_unresolved.csv")
NEGATIVE_CSV   = os.path.join(OUTPUT_DIR, "lmic_negative.csv")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL         = "claude-opus-4-5"
LLM_BATCH_SIZE    = 50    # abstracts per LLM call
LLM_SLEEP         = 3     # seconds between batches

# ── World Bank FY2024 LMIC Country List ──────────────────────────────────────
# Low income (L), Lower-middle income (LM), Upper-middle income (UM)
# High income countries are explicitly EXCLUDED.
# Source: World Bank (July 2023, FY2024 classification)

LMIC_COUNTRIES = {
    # LOW INCOME
    "Afghanistan": "L", "Burkina Faso": "L", "Burundi": "L",
    "Central African Republic": "L", "Chad": "L", "Congo, Dem. Rep.": "L",
    "Democratic Republic of the Congo": "L", "DRC": "L",
    "Eritrea": "L", "Ethiopia": "L", "Gambia": "L", "Guinea": "L",
    "Guinea-Bissau": "L", "Korea, Dem. People's Rep.": "L", "North Korea": "L",
    "Liberia": "L", "Libya": "L", "Madagascar": "L", "Malawi": "L",
    "Mali": "L", "Mozambique": "L", "Niger": "L", "Rwanda": "L",
    "Sierra Leone": "L", "Somalia": "L", "South Sudan": "L",
    "Sudan": "L", "Syrian Arab Republic": "L", "Syria": "L",
    "Togo": "L", "Uganda": "L", "Yemen": "L",

    # LOWER-MIDDLE INCOME
    "Algeria": "LM", "Angola": "LM", "Bangladesh": "LM", "Benin": "LM",
    "Bhutan": "LM", "Bolivia": "LM", "Cabo Verde": "LM", "Cape Verde": "LM",
    "Cambodia": "LM", "Cameroon": "LM", "Comoros": "LM",
    "Congo, Rep.": "LM", "Republic of the Congo": "LM",
    "Côte d'Ivoire": "LM", "Ivory Coast": "LM", "Cote d'Ivoire": "LM",
    "Djibouti": "LM", "Egypt": "LM", "El Salvador": "LM",
    "Eswatini": "LM", "Swaziland": "LM", "Ghana": "LM",
    "Haiti": "LM", "Honduras": "LM", "India": "LM", "Kenya": "LM",
    "Kiribati": "LM", "Kyrgyz Republic": "LM", "Kyrgyzstan": "LM",
    "Lao PDR": "LM", "Laos": "LM", "Lesotho": "LM",
    "Mauritania": "LM", "Micronesia": "LM", "Moldova": "LM",
    "Mongolia": "LM", "Morocco": "LM", "Myanmar": "LM", "Burma": "LM",
    "Nepal": "LM", "Nicaragua": "LM", "Nigeria": "LM",
    "Pakistan": "LM", "Papua New Guinea": "LM",
    "Philippines": "LM", "São Tomé and Príncipe": "LM",
    "Senegal": "LM", "Solomon Islands": "LM", "Sri Lanka": "LM",
    "Tajikistan": "LM", "Tanzania": "LM", "Timor-Leste": "LM", "East Timor": "LM",
    "Tunisia": "LM", "Ukraine": "LM", "Uzbekistan": "LM",
    "Vanuatu": "LM", "Vietnam": "LM", "Viet Nam": "LM",
    "West Bank and Gaza": "LM", "Palestine": "LM", "Gaza": "LM",
    "Zambia": "LM", "Zimbabwe": "LM",

    # UPPER-MIDDLE INCOME
    "Albania": "UM", "Argentina": "UM", "Armenia": "UM",
    "Azerbaijan": "UM", "Belarus": "UM", "Belize": "UM",
    "Bosnia and Herzegovina": "UM", "Botswana": "UM", "Brazil": "UM",
    "Bulgaria": "UM", "China": "UM", "Colombia": "UM",
    "Costa Rica": "UM", "Cuba": "UM", "Dominica": "UM",
    "Dominican Republic": "UM", "Ecuador": "UM", "Equatorial Guinea": "UM",
    "Fiji": "UM", "Gabon": "UM", "Georgia": "UM",
    "Guatemala": "UM", "Guyana": "UM", "Indonesia": "UM",
    "Iran": "UM", "Iraq": "UM", "Jamaica": "UM",
    "Jordan": "UM", "Kazakhstan": "UM", "Kosovo": "UM",
    "Lebanon": "UM", "Libya": "UM", "Malaysia": "UM",
    "Maldives": "UM", "Marshall Islands": "UM", "Mauritius": "UM",
    "Mexico": "UM", "Montenegro": "UM", "Namibia": "UM",
    "North Macedonia": "UM", "Macedonia": "UM",
    "Paraguay": "UM", "Peru": "UM", "Russia": "UM",
    "Russian Federation": "UM", "Samoa": "UM", "Serbia": "UM",
    "South Africa": "UM", "Suriname": "UM", "Thailand": "UM",
    "Tonga": "UM", "Turkey": "UM", "Türkiye": "UM",
    "Turkmenistan": "UM", "Tuvalu": "UM", "Venezuela": "UM",
}

# Build a fast lookup regex from country names (longest first to avoid partial matches)
_sorted_countries = sorted(LMIC_COUNTRIES.keys(), key=len, reverse=True)
LMIC_REGEX = re.compile(
    r"\b(" + "|".join(re.escape(c) for c in _sorted_countries) + r")\b",
    re.IGNORECASE
)

# ── Authorship typology ───────────────────────────────────────────────────────

def get_author_type(first_aff: str, last_aff: str) -> str:
    """
    Type 1: Canadian first + Canadian last (Canadian-led, Canadian-closed)
    Type 2: Canadian first + LMIC last   (Canadian-led, LMIC-senior)
    Type 3: LMIC first   + Canadian last (LMIC-led, Canadian-senior)
    Type 4: LMIC first   + LMIC last     (Full local LMIC ownership)
    Type U: Undetermined (missing affiliation data)
    """
    fa_can  = bool(re.search(r"\bcanada\b|\bcanadian\b", first_aff, re.IGNORECASE))
    la_can  = bool(re.search(r"\bcanada\b|\bcanadian\b", last_aff,  re.IGNORECASE))
    fa_lmic = bool(LMIC_REGEX.search(first_aff))
    la_lmic = bool(LMIC_REGEX.search(last_aff))

    # Fallback to province/institution if "Canada" not explicit
    from detect_canadian import high_re, check_institution_high
    if not fa_can:
        fa_can = bool(high_re.search(first_aff)) or check_institution_high(first_aff)
    if not la_can:
        la_can = bool(high_re.search(last_aff))  or check_institution_high(last_aff)

    if not first_aff and not last_aff:
        return "U"

    if fa_can and la_can:
        return "1"
    elif fa_can and la_lmic:
        return "2"
    elif fa_lmic and la_can:
        return "3"
    elif fa_lmic and la_lmic:
        return "4"
    else:
        return "U"


# ── Stage 1: Affiliation-based LMIC detection ─────────────────────────────────

def detect_lmic_affiliation(affiliations: str) -> list[str]:
    """Return list of LMIC country names found in affiliation string."""
    matches = LMIC_REGEX.findall(affiliations)
    # Normalise case and deduplicate
    seen = set()
    result = []
    for m in matches:
        key = m.title()
        if key not in seen:
            seen.add(key)
            result.append(key)
    return result


# ── Stage 2: LLM abstract extraction ─────────────────────────────────────────

LLM_SYSTEM = """You are a research assistant helping classify pediatric surgery publications.
For each abstract provided, determine:
1. The country or countries where the study was CONDUCTED (the study setting, not where authors are from).
2. Whether any of those countries are Low- or Middle-Income Countries (LMICs) per World Bank 2024 classification.

Respond ONLY with a JSON array, one object per abstract, in this exact format:
[
  {
    "pmid": "12345678",
    "study_setting_countries": ["Uganda", "Kenya"],
    "any_lmic": true,
    "lmic_countries": ["Uganda", "Kenya"]
  }
]
If the study setting cannot be determined from the abstract, use empty lists and set any_lmic to false.
Do NOT include any text outside the JSON array."""


def llm_classify_batch(batch: list[dict], client) -> list[dict]:
    """Send a batch of records to Claude for LMIC study-setting extraction.
    Retries up to 3 times on failure. Falls back to per-record processing
    if batch JSON is unparseable.
    """
    prompt_parts = []
    for rec in batch:
        prompt_parts.append(
            f"PMID: {rec['pmid']}\nAbstract: {rec['abstract'][:600]}"
        )
    user_prompt = "\n\n---\n\n".join(prompt_parts)

    for attempt in range(3):
        try:
            response = client.messages.create(
                model=LLM_MODEL,
                max_tokens=4000,
                system=LLM_SYSTEM,
                messages=[{"role": "user", "content": user_prompt}],
            )
            raw = response.content[0].text.strip()
            # Strip markdown fences
            raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw, flags=re.MULTILINE).strip()
            # Extract JSON array even if there is surrounding text
            match = re.search(r"\[.*\]", raw, re.DOTALL)
            if match:
                raw = match.group(0)
            results = json.loads(raw)
            return results
        except json.JSONDecodeError as e:
            print(f"  JSON parse error (attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(5)
        except Exception as e:
            print(f"  LLM batch error (attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(10)

    # Final fallback: process records one at a time
    print(f"  Falling back to single-record processing for {len(batch)} records ...")
    results = []
    for rec in batch:
        try:
            single_prompt = f"PMID: {rec['pmid']}\nAbstract: {rec['abstract'][:600]}"
            resp = client.messages.create(
                model=LLM_MODEL,
                max_tokens=200,
                system=LLM_SYSTEM,
                messages=[{"role": "user", "content": single_prompt}],
            )
            raw = resp.content[0].text.strip()
            raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw, flags=re.MULTILINE).strip()
            match = re.search(r"\[.*\]", raw, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                results.extend(parsed)
            time.sleep(0.5)
        except Exception as e:
            print(f"    Single record {rec['pmid']} failed: {e}")
    return results


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    EXTRA_FIELDS = [
        "lmic_countries_detected", "lmic_detection_method",
        "lmic_llm_setting", "authorship_type",
    ]

    stage1_lmic    = []
    stage2_pending = []
    negatives      = []

    print("Reading canadian_records.csv ...")
    with open(INPUT_CSV, "r", encoding="utf-8") as inf:
        reader = csv.DictReader(inf)
        base_fields = reader.fieldnames

        for row in reader:
            aff_combined = " | ".join([
                row.get("affiliations", ""),
                row.get("first_author_affiliation", ""),
                row.get("last_author_affiliation", ""),
            ])
            lmic_found = detect_lmic_affiliation(aff_combined)

            row["lmic_countries_detected"] = " | ".join(lmic_found)
            row["lmic_llm_setting"]        = ""
            row["authorship_type"]         = get_author_type(
                row.get("first_author_affiliation", ""),
                row.get("last_author_affiliation", ""),
            )

            if lmic_found:
                row["lmic_detection_method"] = "affiliation"
                stage1_lmic.append(row)
            elif not row.get("abstract", "").strip():
                # No abstract — cannot do LLM stage; treat as negative
                row["lmic_detection_method"] = "none"
                negatives.append(row)
            else:
                row["lmic_detection_method"] = "pending_llm"
                stage2_pending.append(row)

    print(f"Stage 1 complete:")
    print(f"  LMIC (affiliation-confirmed): {len(stage1_lmic)}")
    print(f"  Pending LLM review:           {len(stage2_pending)}")
    print(f"  Negatives (no abstract):      {len(negatives)}")

    # ── Stage 2: LLM abstract extraction ─────────────────────────────────────
    CHECKPOINT_FILE = os.path.join(OUTPUT_DIR, "lmic_llm_checkpoint.json")

    # Load existing checkpoint if resuming
    llm_results_map = {}
    if os.path.exists(CHECKPOINT_FILE):
        try:
            with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
                llm_results_map = json.load(f)
            print(f"Resuming Stage 2 — {len(llm_results_map)} records already processed")
        except Exception:
            print("Checkpoint unreadable — starting Stage 2 fresh")

    pending_unprocessed = [r for r in stage2_pending if r["pmid"] not in llm_results_map]
    print(f"\nStage 2: LLM extraction on {len(pending_unprocessed)} remaining records "
          f"({len(stage2_pending)} total, {len(llm_results_map)} already done) ...")

    for i in range(0, len(pending_unprocessed), LLM_BATCH_SIZE):
        batch = pending_unprocessed[i:i+LLM_BATCH_SIZE]
        batch_n = i // LLM_BATCH_SIZE + 1
        total_n = (len(pending_unprocessed) - 1) // LLM_BATCH_SIZE + 1
        print(f"  Batch {batch_n} / {total_n} ...")
        results = llm_classify_batch(batch, client)
        for r in results:
            llm_results_map[str(r.get("pmid", ""))] = r
        # Save checkpoint after every batch
        with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
            json.dump(llm_results_map, f)
        time.sleep(LLM_SLEEP)

    llm_lmic    = []
    llm_negative= []

    for row in stage2_pending:
        pmid   = row["pmid"]
        result = llm_results_map.get(pmid, {})
        if result.get("any_lmic"):
            countries = result.get("lmic_countries", [])
            row["lmic_countries_detected"] = " | ".join(countries)
            row["lmic_detection_method"]   = "llm_abstract"
            row["lmic_llm_setting"]        = ", ".join(
                result.get("study_setting_countries", []))
            llm_lmic.append(row)
        else:
            row["lmic_detection_method"] = "none"
            llm_negative.append(row)

    print(f"Stage 2 complete:")
    print(f"  Newly confirmed LMIC (LLM):  {len(llm_lmic)}")
    print(f"  LMIC negative (LLM):         {len(llm_negative)}")

    all_lmic     = stage1_lmic + llm_lmic
    all_negative = negatives + llm_negative

    # ── Write outputs ─────────────────────────────────────────────────────────
    fieldnames = base_fields + EXTRA_FIELDS

    with open(LMIC_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_lmic)

    with open(NEGATIVE_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_negative)

    print(f"\n=== LMIC Detection Complete ===")
    print(f"  Total LMIC-collaborative records: {len(all_lmic)}")
    print(f"  Non-LMIC Canadian records:        {len(all_negative)}")
    print(f"  Outputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

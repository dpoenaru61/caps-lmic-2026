# Study 2 Pipeline — Canadian Involvement in Global & Indigenous Pediatric Surgery
# A 25-Year Bibliometric Analysis (2001–2025)
# CAPS 2026 Annual Meeting | St. John's, Newfoundland

## Pipeline Overview

Run scripts in this order:

```
Step 1  pipeline_study2.py          → raw_records_study2.csv
Step 2  detect_canadian.py          → canadian_records.csv
                                      canadian_unresolved.csv
                                      non_canadian.csv
Step 3  detect_lmic.py              → lmic_records.csv
                                      lmic_negative.csv
Step 4  detect_indigenous.py        → indigenous_records.csv
                                      indigenous_review.csv
Step 5  narrative_analysis_study2.py→ classified_lmic_records.csv
                                      narrative_summaries_study2.csv
```

Steps 4 and 5 are independent — indigenous detection runs on the raw corpus,
LMIC narrative analysis runs on lmic_records.csv.

## Working Directory
G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\

## Environment Variables Required
- ANTHROPIC_API_KEY
- NCBI_API_KEY  (optional but recommended)

## Key Design Decisions

### Canadian Affiliation Detection (detect_canadian.py)
Three-tier confidence system:
- HIGH: "Canada", province/territory name or abbreviation, postal code,
        or named Canadian pediatric surgery institution
- MEDIUM: Canadian city name only (exported to unresolved for review)
- NONE: No Canadian signal

Manual or LLM review of unresolved (medium) records is recommended before
proceeding to LMIC detection.

### LMIC Definition
World Bank FY2024 fixed list (Low + Lower-middle + Upper-middle income).
High-income countries explicitly excluded.
Detection is two-stage:
  Stage 1 — country name string match in author affiliations
  Stage 2 — LLM extraction of study setting from abstract (catches
             Canadian-only-authored papers set in LMICs)

### Authorship Typology (Arm A — LMIC records only)
Type 1: Canadian first + Canadian last  (colonial model)
Type 2: Canadian first + LMIC last      (Canadian-led, LMIC-senior)
Type 3: LMIC first   + Canadian last    (LMIC-led, Canadian-senior)
Type 4: LMIC first   + LMIC last        (full local ownership)
Type U: Undetermined (sparse affiliation data)

### Indigenous Arm (detect_indigenous.py)
Keyword + MeSH based, affiliation-agnostic.
HIGH confidence: specific unambiguous terms (First Nations, Inuit, Métis, etc.)
REVIEW: broader terms (Indigenous, Aboriginal) with or without Canadian context
This arm is a separate results section. May be dropped if yield is low.

### Narrative Analysis (narrative_analysis_study2.py)
- If total LMIC records ≤ 500: analyse all abstracts
- If > 500: stratified random sample of 500 (proportional by period, seed=42)
- Per-abstract classification: study design, surgical domain, primary condition,
  LMIC region, global surgery theme
- Per-period narrative synthesis (250–350 words each)

## Planned Outputs for CAPS Abstract
- Volume trends by 5-year period (LMIC-collaborative papers)
- Country/region distribution and trends
- Authorship typology trends (decolonisation arc)
- Study design trends
- Thematic narrative per period
- Indigenous arm: volume, topics, trends (if yield sufficient)

## Random Seed
42 (all random operations)

## Notes
- Pre-2014 affiliation data in PubMed is sparse; authorship typology for
  2001–2013 records will have higher Type U rate — report as limitation
- World Bank income classifications are fixed at FY2024; some countries
  (e.g., China, Sri Lanka) were LMIC for much of the study period but
  are classified as LMIC per the fixed list — acknowledge in methods
- Q3 journals excluded from any publication target per project policy

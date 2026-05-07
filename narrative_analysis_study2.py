"""
narrative_analysis_study2.py
=============================
LLM-based thematic narrative analysis of LMIC-collaborative pediatric surgery
abstracts (Study 2).

Input:  lmic_records.csv
Output: narrative_summaries_study2.csv  — per-period thematic summaries
        classified_lmic_records.csv     — individual records with study design
                                          and topic classification added

Two tasks per abstract batch:
  Task A — Study design classification (same taxonomy as Study 1)
  Task B — Thematic topic extraction (surgery domain, condition, intervention)

Sampling strategy:
  If total n ≤ 500  → analyse all abstracts
  If total n > 500  → stratified random sample of 500 (proportional by 5-year period)
  Random seed: 42
"""

import csv
import sys

csv.field_size_limit(sys.maxsize)
import json
import os
import re
import time
import random
import anthropic
from collections import defaultdict

random.seed(42)

INPUT_CSV       = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\lmic_records.csv"
OUTPUT_DIR      = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output"
CLASSIFIED_CSV  = os.path.join(OUTPUT_DIR, "classified_lmic_records.csv")
NARRATIVE_CSV   = os.path.join(OUTPUT_DIR, "narrative_summaries_study2.csv")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL         = "claude-opus-4-5"
BATCH_SIZE        = 20
SLEEP_BETWEEN     = 3
MAX_SAMPLE        = 500

PERIODS = {
    "2001-2005": (2001, 2005),
    "2006-2010": (2006, 2010),
    "2011-2015": (2011, 2015),
    "2016-2020": (2016, 2020),
    "2021-2025": (2021, 2025),
}

# ── Study design taxonomy (identical to Study 1) ──────────────────────────────

STUDY_DESIGNS = [
    "Randomized Controlled Trial",
    "Non-randomized Trial",
    "Systematic Review",
    "Meta-analysis",
    "Cohort Study",
    "Case-Control Study",
    "Cross-Sectional Study",
    "Case Series",
    "Case Report",
    "Qualitative Study",
    "Survey",
    "Database/Registry Analysis",
    "Economic Analysis",
    "Technical Report / Operative Description",
    "Editorial / Commentary / Letter",
    "Review (narrative)",
    "Other",
]

CLASSIFICATION_SYSTEM = f"""You are a medical research classifier. For each abstract, assign:

1. study_design — choose exactly one from this list:
{chr(10).join(f'   - {d}' for d in STUDY_DESIGNS)}

2. surgical_domain — the primary pediatric surgical domain (e.g., "abdominal surgery",
   "neonatal surgery", "trauma", "oncology", "urology", "thoracic", "burns",
   "neurosurgery", "orthopaedics", "global surgery/capacity building",
   "anaesthesia/perioperative", "other")

3. primary_condition — the main clinical condition or topic (2–5 words)

4. lmic_region — the LMIC region where the study was conducted, from:
   "Sub-Saharan Africa", "South Asia", "East Asia & Pacific",
   "Latin America & Caribbean", "Middle East & North Africa",
   "Eastern Europe & Central Asia", "Multiple/Global", "Unclear"

5. global_surgery_theme — one or more of:
   "Access & infrastructure", "Training & capacity building",
   "Outcomes & epidemiology", "Cost-effectiveness",
   "Surgical volume & need", "Technology & innovation",
   "Paediatric-specific", "Anaesthesia", "Other"

Respond ONLY with a JSON array, one object per abstract:
[
  {{
    "pmid": "12345678",
    "study_design": "Cohort Study",
    "surgical_domain": "abdominal surgery",
    "primary_condition": "intestinal obstruction neonates",
    "lmic_region": "Sub-Saharan Africa",
    "global_surgery_theme": ["Outcomes & epidemiology", "Paediatric-specific"]
  }}
]
No text outside the JSON array."""


NARRATIVE_SYSTEM = """You are a senior academic researcher in global pediatric surgery.
You will receive a set of abstracts from a specific 5-year period of Canadian-involved
LMIC pediatric surgery research.

Write a coherent narrative synthesis (250–350 words) covering:
1. The dominant clinical themes and surgical domains addressed
2. The geographic focus (which LMIC regions or countries)
3. The predominant study designs and their methodological implications
4. Any notable evolution in research focus or collaboration patterns within this period
5. Key gaps or limitations evident in the body of work

Write in academic prose suitable for a bibliometric manuscript (Annals of Surgery / JPeds level).
Do NOT use bullet points. Do NOT list individual paper titles or PMIDs.
Begin directly with the synthesis — no preamble."""


def assign_period(year_str: str) -> str:
    try:
        y = int(year_str)
    except (ValueError, TypeError):
        return "Unknown"
    for label, (start, end) in PERIODS.items():
        if start <= y <= end:
            return label
    return "Unknown"


def classify_batch(batch: list[dict], client) -> list[dict]:
    prompt_parts = [
        f"PMID: {r['pmid']}\nAbstract: {r['abstract'][:600]}"
        for r in batch
    ]
    user_prompt = "\n\n---\n\n".join(prompt_parts)

    for attempt in range(3):
        try:
            resp = client.messages.create(
                model=LLM_MODEL,
                max_tokens=5000,
                system=CLASSIFICATION_SYSTEM,
                messages=[{"role": "user", "content": user_prompt}],
            )
            raw = resp.content[0].text.strip()
            raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw, flags=re.MULTILINE).strip()
            match = re.search(r"\[.*\]", raw, re.DOTALL)
            if match:
                raw = match.group(0)
            return json.loads(raw)
        except json.JSONDecodeError as e:
            print(f"  JSON parse error (attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(5)
        except Exception as e:
            print(f"  Classification batch error (attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(10)

    # Fallback: single-record processing
    print(f"  Falling back to single-record processing for {len(batch)} records ...")
    results = []
    for r in batch:
        try:
            single = f"PMID: {r['pmid']}\nAbstract: {r['abstract'][:600]}"
            resp = client.messages.create(
                model=LLM_MODEL,
                max_tokens=300,
                system=CLASSIFICATION_SYSTEM,
                messages=[{"role": "user", "content": single}],
            )
            raw = resp.content[0].text.strip()
            raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw, flags=re.MULTILINE).strip()
            m = re.search(r"\[.*\]", raw, re.DOTALL)
            if m:
                results.extend(json.loads(m.group(0)))
            time.sleep(0.5)
        except Exception as e:
            print(f"    Single record {r['pmid']} failed: {e}")
    return results


def narrate_period(period: str, abstracts: list[str], client) -> str:
    # Truncate to avoid context limits
    combined = "\n\n---\n\n".join(a[:600] for a in abstracts[:80])
    user_prompt = (
        f"Period: {period}\nNumber of abstracts: {len(abstracts)}\n\n"
        f"ABSTRACTS:\n{combined}"
    )
    try:
        resp = client.messages.create(
            model=LLM_MODEL,
            max_tokens=1000,
            system=NARRATIVE_SYSTEM,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return resp.content[0].text.strip()
    except Exception as e:
        print(f"  Narrative error for {period}: {e}")
        return ""


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Load records
    records = []
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        base_fields = reader.fieldnames
        for row in reader:
            row["period"] = assign_period(row.get("pub_year", ""))
            records.append(row)

    print(f"Loaded {len(records)} LMIC records")

    # Stratified sampling if needed
    if len(records) > MAX_SAMPLE:
        print(f"Sampling {MAX_SAMPLE} records (stratified by period, seed=42) ...")
        by_period = defaultdict(list)
        for r in records:
            by_period[r["period"]].append(r)
        sample = []
        for period, recs in by_period.items():
            n = max(1, round(MAX_SAMPLE * len(recs) / len(records)))
            sample.extend(random.sample(recs, min(n, len(recs))))
        sample = sample[:MAX_SAMPLE]
        analyse_records = sample
    else:
        analyse_records = records

    print(f"Analysing {len(analyse_records)} records ...")

    # ── Task A: Study design + topic classification ───────────────────────────
    CLASSIFY_CHECKPOINT = os.path.join(OUTPUT_DIR, "narrative_classify_checkpoint.json")

    # Load checkpoint if resuming
    classification_map = {}
    if os.path.exists(CLASSIFY_CHECKPOINT):
        try:
            with open(CLASSIFY_CHECKPOINT, "r", encoding="utf-8") as f:
                classification_map = json.load(f)
            print(f"Resuming classification — {len(classification_map)} records already done")
        except Exception:
            print("Checkpoint unreadable — starting fresh")

    pending_classify = [r for r in analyse_records
                        if r.get("abstract") and r["pmid"] not in classification_map]
    total_batches = max(1, (len(pending_classify) - 1) // BATCH_SIZE + 1)
    print(f"Classifying {len(pending_classify)} remaining records ...")

    for i in range(0, len(pending_classify), BATCH_SIZE):
        batch = pending_classify[i:i+BATCH_SIZE]
        print(f"  Classification batch {i//BATCH_SIZE + 1} / {total_batches}")
        results = classify_batch(batch, client)
        for res in results:
            classification_map[str(res.get("pmid", ""))] = res
        with open(CLASSIFY_CHECKPOINT, "w", encoding="utf-8") as f:
            json.dump(classification_map, f)
        time.sleep(SLEEP_BETWEEN)

    # Merge classifications back into all records
    EXTRA_FIELDS = [
        "period", "study_design", "surgical_domain",
        "primary_condition", "lmic_region", "global_surgery_theme",
    ]
    fieldnames = base_fields + [f for f in EXTRA_FIELDS if f not in base_fields]

    with open(CLASSIFIED_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in records:
            cls = classification_map.get(row["pmid"], {})
            row["study_design"]        = cls.get("study_design", "")
            row["surgical_domain"]     = cls.get("surgical_domain", "")
            row["primary_condition"]   = cls.get("primary_condition", "")
            row["lmic_region"]         = cls.get("lmic_region", "")
            row["global_surgery_theme"]= "; ".join(cls.get("global_surgery_theme", []))
            writer.writerow(row)

    print(f"Classified records written to {CLASSIFIED_CSV}")

    # ── Task B: Period-level narrative synthesis ──────────────────────────────
    by_period = defaultdict(list)
    for r in analyse_records:
        by_period[r["period"]].append(r.get("abstract", ""))

    narratives = []
    for period in sorted(PERIODS.keys()):
        abstracts = by_period.get(period, [])
        if not abstracts:
            continue
        print(f"  Narrative synthesis: {period} ({len(abstracts)} abstracts)")
        text = narrate_period(period, abstracts, client)
        narratives.append({
            "period": period,
            "n_abstracts_analysed": len(abstracts),
            "narrative": text,
        })
        time.sleep(SLEEP_BETWEEN)

    with open(NARRATIVE_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["period", "n_abstracts_analysed", "narrative"])
        writer.writeheader()
        writer.writerows(narratives)

    print(f"\nNarrative summaries written to {NARRATIVE_CSV}")
    print("=== Narrative Analysis Complete ===")


if __name__ == "__main__":
    main()

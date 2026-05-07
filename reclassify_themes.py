"""
reclassify_themes.py
====================
Runs a fresh thematic classification on ALL 2,459 LMIC records using a
surgery-domain-specific taxonomy derived from the narrative syntheses.
Replaces the generic "Paediatric-specific" / "Other" categories with
clinically meaningful surgical themes.

Input:  resolved_lmic_records.csv (or classified_lmic_records.csv if resolve not run)
Output: themed_lmic_records.csv

New columns:
  surgical_theme      : primary surgical theme (see taxonomy below)
  surgical_theme_2    : secondary theme (if applicable)
  clinical_condition  : specific condition or topic (2-4 words)
  thematic_confidence : 'high' | 'medium' | 'low'
"""

import csv
import json
import os
import re
import sys
import time
import anthropic

csv.field_size_limit(sys.maxsize)

INPUT_CSV  = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\resolved_lmic_records.csv"
OUTPUT_CSV = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\themed_lmic_records.csv"
CHECKPOINT = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\themes_checkpoint.json"

# Fallback to classified_lmic_records.csv if resolved not yet available
import os as _os
if not _os.path.exists(INPUT_CSV):
    INPUT_CSV = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\classified_lmic_records.csv"
    print(f"resolved_lmic_records.csv not found — using classified_lmic_records.csv")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL         = "claude-opus-4-5"
BATCH_SIZE        = 50
SLEEP_BETWEEN     = 2

THEME_SYSTEM = """You are a senior pediatric surgeon classifying global surgery research papers.

For each abstract, assign:

1. surgical_theme — PRIMARY theme from this list ONLY:
   - "Congenital anomalies" (e.g., intestinal atresia, anorectal malformations, abdominal wall defects, cleft lip/palate, hypospadias, undescended testes)
   - "Trauma & injury" (e.g., burns, fractures, road traffic injuries, violence, drowning)
   - "Oncology" (e.g., Wilms tumor, neuroblastoma, retinoblastoma, lymphoma, bone tumors)
   - "Neonatal surgery" (e.g., NEC, meconium ileus, esophageal atresia, duodenal atresia — if neonatal focus is primary)
   - "Abdominal & GI surgery" (e.g., appendicitis, intussusception, pyloric stenosis, hernias, intestinal obstruction)
   - "Infectious & inflammatory" (e.g., typhoid perforation, peritonitis, empyema, osteomyelitis, sepsis)
   - "Nutrition & stunting" (e.g., malnutrition, stunting, growth outcomes, nutritional status in surgical patients)
   - "Anaesthesia & perioperative care" (e.g., safe anaesthesia, pain management, postoperative outcomes)
   - "Surgical capacity & systems" (e.g., workforce, infrastructure, training, surgical volume, access, cost, policy)
   - "Urology & genitourinary" (e.g., posterior urethral valves, bladder exstrophy, VUR, nephrectomy)
   - "Orthopaedics" (e.g., clubfoot, developmental dysplasia, osteosarcoma, spinal conditions)
   - "Neurosurgery" (e.g., hydrocephalus, spina bifida, head injury, brain tumors)
   - "Thoracic surgery" (e.g., congenital lung lesions, esophageal conditions, chest trauma)
   - "Global health methods" (e.g., systematic reviews, meta-analyses, bibliometric studies of global surgery broadly)
   - "Other surgical" (use only if genuinely does not fit any above category)

2. surgical_theme_2 — secondary theme if applicable, from same list, or "" if none

3. clinical_condition — the specific condition studied (2-5 words, e.g., "Wilms tumor outcomes", "typhoid perforation repair", "hydrocephalus shunting Africa")

4. thematic_confidence — "high" if clear from abstract, "medium" if inferred, "low" if abstract too vague

Respond ONLY with a JSON array:
[
  {
    "pmid": "12345678",
    "surgical_theme": "Oncology",
    "surgical_theme_2": "Surgical capacity & systems",
    "clinical_condition": "Wilms tumor survival Africa",
    "thematic_confidence": "high"
  }
]
No text outside the JSON array."""


def classify_themes_batch(batch, client):
    prompt_parts = []
    for r in batch:
        prompt_parts.append(
            f"PMID: {r['pmid']}\n"
            f"Title: {r.get('title','')[:200]}\n"
            f"Abstract: {r.get('abstract','')[:600]}"
        )
    user_prompt = "\n\n---\n\n".join(prompt_parts)

    for attempt in range(3):
        try:
            resp = client.messages.create(
                model=LLM_MODEL, max_tokens=5000,
                system=THEME_SYSTEM,
                messages=[{"role":"user","content":user_prompt}],
            )
            raw = resp.content[0].text.strip()
            raw = re.sub(r"^```json\s*|^```\s*|```$","",raw,flags=re.MULTILINE).strip()
            m   = re.search(r"\[.*\]", raw, re.DOTALL)
            if m:
                return json.loads(m.group(0))
        except json.JSONDecodeError as e:
            print(f"  JSON error attempt {attempt+1}: {e}")
            if attempt < 2: time.sleep(5)
        except Exception as e:
            print(f"  LLM error attempt {attempt+1}: {e}")
            if attempt < 2: time.sleep(10)

    # Single-record fallback
    print(f"  Falling back to single-record for {len(batch)} records ...")
    results = []
    for r in batch:
        try:
            single = (f"PMID: {r['pmid']}\nTitle: {r.get('title','')[:200]}\n"
                      f"Abstract: {r.get('abstract','')[:600]}")
            resp = client.messages.create(
                model=LLM_MODEL, max_tokens=300, system=THEME_SYSTEM,
                messages=[{"role":"user","content":single}],
            )
            raw = resp.content[0].text.strip()
            raw = re.sub(r"^```json\s*|^```\s*|```$","",raw,flags=re.MULTILINE).strip()
            m   = re.search(r"\[.*\]", raw, re.DOTALL)
            if m:
                results.extend(json.loads(m.group(0)))
            time.sleep(0.5)
        except Exception as e:
            print(f"    {r['pmid']} failed: {e}")
    return results


def main():
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    rows = []
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        reader      = csv.DictReader(f)
        base_fields = reader.fieldnames
        for row in reader:
            rows.append(row)

    print(f"Loaded {len(rows)} records for thematic classification")

    # Load checkpoint
    theme_map = {}
    if os.path.exists(CHECKPOINT):
        try:
            with open(CHECKPOINT,"r",encoding="utf-8") as f:
                theme_map = json.load(f)
            print(f"Resuming — {len(theme_map)} records already classified")
        except Exception:
            print("Checkpoint unreadable — starting fresh")

    pending = [r for r in rows if r["pmid"] not in theme_map and r.get("abstract","").strip()]
    total_b = (len(pending)-1)//BATCH_SIZE+1
    print(f"Classifying {len(pending)} records in {total_b} batches ...\n")

    for i in range(0, len(pending), BATCH_SIZE):
        batch   = pending[i:i+BATCH_SIZE]
        batch_n = i//BATCH_SIZE+1
        print(f"  Batch {batch_n}/{total_b} ...")
        results = classify_themes_batch(batch, client)
        for r in results:
            theme_map[str(r.get("pmid",""))] = r
        with open(CHECKPOINT,"w",encoding="utf-8") as f:
            json.dump(theme_map, f)
        time.sleep(SLEEP_BETWEEN)

    # Write output
    EXTRA = ["surgical_theme","surgical_theme_2","clinical_condition","thematic_confidence"]
    fieldnames = base_fields + [f for f in EXTRA if f not in base_fields]

    theme_counts = {}
    with open(OUTPUT_CSV,"w",newline="",encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            res = theme_map.get(row["pmid"], {})
            row["surgical_theme"]      = res.get("surgical_theme","")
            row["surgical_theme_2"]    = res.get("surgical_theme_2","")
            row["clinical_condition"]  = res.get("clinical_condition","")
            row["thematic_confidence"] = res.get("thematic_confidence","")
            writer.writerow(row)
            t = row["surgical_theme"]
            if t:
                theme_counts[t] = theme_counts.get(t,0)+1

    print(f"\n=== Thematic Classification Complete ===")
    print(f"  Records classified: {len(theme_map)}")
    print(f"\n  Theme distribution:")
    for t,n in sorted(theme_counts.items(), key=lambda x:-x[1]):
        print(f"    {t}: {n}")
    print(f"\nOutput: {OUTPUT_CSV}")


if __name__ == "__main__":
    main()

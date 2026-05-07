"""
filter_surgical_relevance.py
============================
Binary surgical relevance filter applied to all LMIC records.
Asks Claude: is this paper directly relevant to pediatric surgery?

Excludes papers that are purely:
- Nutritional epidemiology without surgical context
- Infectious disease without surgical relevance
- General pediatric medicine
- Public health / health systems without surgical focus
- Developmental/neurodevelopmental outcomes unrelated to surgery

Input:  themed_lmic_records.csv
Output: surgical_lmic_records.csv  (confirmed surgical relevance only)
        nonsurgical_lmic_records.csv (excluded records)

Adds columns:
  surgical_relevant       : true | false
  surgical_relevance_note : brief reason
"""

import csv
import json
import os
import re
import sys
import time
import anthropic

csv.field_size_limit(sys.maxsize)

INPUT_CSV       = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\themed_lmic_records.csv"
SURGICAL_CSV    = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\surgical_lmic_records.csv"
NONSURGICAL_CSV = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\nonsurgical_lmic_records.csv"
CHECKPOINT      = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\surgical_relevance_checkpoint.json"

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL         = "claude-haiku-4-5-20251001"
BATCH_SIZE        = 40
SLEEP_BETWEEN     = 2

SYSTEM = """You are a senior pediatric surgeon reviewing publications for inclusion in a bibliometric study of global pediatric surgery.

For each abstract, determine whether the paper is DIRECTLY RELEVANT to pediatric surgery.

Include (surgical_relevant = true) if the paper concerns:
- Any surgical condition, operation, or operative technique in children
- Perioperative care, anaesthesia for surgery, surgical complications
- Surgical capacity, surgical training, surgical workforce, surgical systems
- Trauma requiring surgical management (burns, fractures, abdominal injury)
- Congenital anomalies managed surgically
- Oncology requiring surgical intervention
- Endoscopy, laparoscopy, or other minimally invasive procedures in children

Exclude (surgical_relevant = false) if the paper concerns:
- Pure nutritional epidemiology or stunting without surgical context
- Infectious disease management without surgical relevance (malaria, TB, diarrhea, vaccination)
- General pediatric medicine, developmental pediatrics, neurodevelopment
- Mental health, behavioural outcomes
- Non-surgical public health interventions
- Obstetric or maternal health topics
- Purely laboratory or basic science without clinical surgical application

When in doubt, err toward INCLUSION — only exclude if clearly non-surgical.

Respond ONLY with a JSON array:
[
  {
    "pmid": "12345678",
    "surgical_relevant": true,
    "surgical_relevance_note": "RCT of surgical repair technique for anorectal malformation"
  }
]
Keep the note to one sentence. No text outside the JSON array."""


def filter_batch(batch, client):
    prompt_parts = []
    for r in batch:
        prompt_parts.append(
            f"PMID: {r['pmid']}\n"
            f"Title: {r.get('title','')[:200]}\n"
            f"Abstract: {r.get('abstract','')[:500]}\n"
            f"Theme: {r.get('surgical_theme','')}"
        )
    user_prompt = "\n\n---\n\n".join(prompt_parts)

    for attempt in range(3):
        try:
            resp = client.messages.create(
                model=LLM_MODEL, max_tokens=8000,
                system=SYSTEM,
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
            single = (
                f"PMID: {r['pmid']}\n"
                f"Title: {r.get('title','')[:200]}\n"
                f"Abstract: {r.get('abstract','')[:500]}\n"
                f"Theme: {r.get('surgical_theme','')}"
            )
            resp = client.messages.create(
                model=LLM_MODEL, max_tokens=200, system=SYSTEM,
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

    print(f"Loaded {len(rows)} records for surgical relevance filtering")

    # Load checkpoint
    relevance_map = {}
    if os.path.exists(CHECKPOINT):
        try:
            with open(CHECKPOINT,"r",encoding="utf-8") as f:
                relevance_map = json.load(f)
            print(f"Resuming — {len(relevance_map)} records already filtered")
        except Exception:
            print("Checkpoint unreadable — starting fresh")

    pending = [r for r in rows if r["pmid"] not in relevance_map]
    total_b = max(1,(len(pending)-1)//BATCH_SIZE+1)
    print(f"Filtering {len(pending)} records in {total_b} batches ...\n")

    for i in range(0, len(pending), BATCH_SIZE):
        batch   = pending[i:i+BATCH_SIZE]
        batch_n = i//BATCH_SIZE+1
        print(f"  Batch {batch_n}/{total_b} ...")
        results = filter_batch(batch, client)
        for r in results:
            relevance_map[str(r.get("pmid",""))] = r
        with open(CHECKPOINT,"w",encoding="utf-8") as f:
            json.dump(relevance_map, f)
        time.sleep(SLEEP_BETWEEN)

    # Write outputs
    EXTRA = ["surgical_relevant","surgical_relevance_note"]
    fieldnames = base_fields + [f for f in EXTRA if f not in base_fields]

    surgical     = []
    nonsurgical  = []
    unclassified = []

    for row in rows:
        res = relevance_map.get(row["pmid"], {})
        row["surgical_relevant"]       = res.get("surgical_relevant", None)
        row["surgical_relevance_note"] = res.get("surgical_relevance_note", "")

        if res.get("surgical_relevant") is True:
            surgical.append(row)
        elif res.get("surgical_relevant") is False:
            nonsurgical.append(row)
        else:
            # No abstract or unclassified — include by default
            row["surgical_relevant"] = True
            row["surgical_relevance_note"] = "No abstract — included by default"
            surgical.append(row)
            unclassified.append(row)

    with open(SURGICAL_CSV,"w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(surgical)

    with open(NONSURGICAL_CSV,"w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(nonsurgical)

    # Theme breakdown of excluded records
    from collections import Counter
    excluded_themes = Counter(r.get("surgical_theme","") for r in nonsurgical)

    print(f"\n=== Surgical Relevance Filter Complete ===")
    print(f"  Included (surgical):     {len(surgical)}")
    print(f"  Excluded (non-surgical): {len(nonsurgical)}")
    print(f"  Included by default (no abstract): {len(unclassified)}")
    print(f"\n  Excluded by theme:")
    for t,n in excluded_themes.most_common():
        print(f"    {t}: {n}")
    print(f"\nFinal surgical corpus: {len(surgical)} records")
    print(f"Output: {SURGICAL_CSV}")


if __name__ == "__main__":
    main()

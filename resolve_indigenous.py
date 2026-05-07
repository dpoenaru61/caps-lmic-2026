"""
resolve_indigenous.py
=====================
LLM resolution pass for the 920 borderline Indigenous records in
indigenous_review.csv. Asks Claude whether each paper specifically
concerns Indigenous Canadian populations (First Nations, Inuit, Métis,
or other Canadian Indigenous peoples).

Input:  indigenous_review.csv
Output: indigenous_confirmed.csv  — LLM-confirmed Canadian Indigenous papers
        indigenous_excluded.csv   — LLM-excluded (non-Canadian Indigenous)

Final combined Indigenous corpus:
  indigenous_records.csv (high-confidence) + indigenous_confirmed.csv (LLM-resolved)

Random seed: 42
"""

import csv
import json
import os
import re
import sys
import time
import anthropic

csv.field_size_limit(sys.maxsize)

INPUT_CSV       = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\indigenous_review.csv"
OUTPUT_DIR      = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output"
CONFIRMED_CSV   = os.path.join(OUTPUT_DIR, "indigenous_confirmed.csv")
EXCLUDED_CSV    = os.path.join(OUTPUT_DIR, "indigenous_excluded.csv")
CHECKPOINT_FILE = os.path.join(OUTPUT_DIR, "indigenous_llm_checkpoint.json")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL         = "claude-opus-4-5"
BATCH_SIZE        = 50
LLM_SLEEP         = 3

LLM_SYSTEM = """You are a research assistant classifying pediatric surgery publications.

For each abstract, determine whether the paper specifically concerns Indigenous Canadian populations.
This includes: First Nations, Inuit, Métis, Aboriginal Canadians, or any Canadian Indigenous community.

Do NOT classify as Canadian Indigenous if the paper is about:
- Indigenous populations in Australia, New Zealand, USA, Latin America, Africa, or elsewhere
- Indigenous in the sense of "native to a region" without referring to people
- General global Indigenous health without specific Canadian focus

Respond ONLY with a JSON array, one object per abstract:
[
  {
    "pmid": "12345678",
    "is_canadian_indigenous": true,
    "reasoning": "Paper studies First Nations children in Ontario"
  }
]
Keep reasoning to one sentence. No text outside the JSON array."""


def llm_resolve_batch(batch: list[dict], client) -> list[dict]:
    prompt_parts = []
    for rec in batch:
        prompt_parts.append(
            f"PMID: {rec['pmid']}\n"
            f"Title: {rec.get('title', '')[:200]}\n"
            f"Abstract: {rec.get('abstract', '')[:600]}"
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
            print(f"  LLM error (attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(10)

    # Fallback: single-record processing
    print(f"  Falling back to single-record processing for {len(batch)} records ...")
    results = []
    for rec in batch:
        try:
            single = (
                f"PMID: {rec['pmid']}\n"
                f"Title: {rec.get('title', '')[:200]}\n"
                f"Abstract: {rec.get('abstract', '')[:600]}"
            )
            resp = client.messages.create(
                model=LLM_MODEL,
                max_tokens=200,
                system=LLM_SYSTEM,
                messages=[{"role": "user", "content": single}],
            )
            raw = resp.content[0].text.strip()
            raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw, flags=re.MULTILINE).strip()
            m = re.search(r"\[.*\]", raw, re.DOTALL)
            if m:
                results.extend(json.loads(m.group(0)))
            time.sleep(0.5)
        except Exception as e:
            print(f"    Single record {rec['pmid']} failed: {e}")
    return results


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Load review records
    records = []
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            records.append(row)

    print(f"Loaded {len(records)} records for LLM resolution")

    # Load checkpoint if resuming
    llm_results_map = {}
    if os.path.exists(CHECKPOINT_FILE):
        try:
            with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
                llm_results_map = json.load(f)
            print(f"Resuming — {len(llm_results_map)} records already processed")
        except Exception:
            print("Checkpoint unreadable — starting fresh")

    pending = [r for r in records if r["pmid"] not in llm_results_map]
    total_batches = (len(pending) - 1) // BATCH_SIZE + 1
    print(f"Processing {len(pending)} remaining records in {total_batches} batches ...\n")

    for i in range(0, len(pending), BATCH_SIZE):
        batch = pending[i:i + BATCH_SIZE]
        batch_n = i // BATCH_SIZE + 1
        print(f"  Batch {batch_n} / {total_batches} ...")
        results = llm_resolve_batch(batch, client)
        for r in results:
            llm_results_map[str(r.get("pmid", ""))] = r
        # Save checkpoint
        with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
            json.dump(llm_results_map, f)
        time.sleep(LLM_SLEEP)

    # Write outputs
    extra_fields = ["indigenous_llm_confirmed", "indigenous_llm_reasoning"]
    out_fieldnames = fieldnames + extra_fields

    confirmed = []
    excluded  = []

    for row in records:
        result = llm_results_map.get(row["pmid"], {})
        row["indigenous_llm_confirmed"] = result.get("is_canadian_indigenous", False)
        row["indigenous_llm_reasoning"] = result.get("reasoning", "")
        if result.get("is_canadian_indigenous"):
            confirmed.append(row)
        else:
            excluded.append(row)

    with open(CONFIRMED_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=out_fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(confirmed)

    with open(EXCLUDED_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=out_fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(excluded)

    print(f"\n=== Indigenous LLM Resolution Complete ===")
    print(f"  Confirmed Canadian Indigenous: {len(confirmed)}")
    print(f"  Excluded (non-Canadian):       {len(excluded)}")
    print(f"  Total Indigenous corpus:       325 (high-conf) + {len(confirmed)} (LLM) = {325 + len(confirmed)}")
    print(f"\nOutputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

"""
resolve_undetermined.py
=======================
LLM pass to resolve:
  1. Undetermined (U) authorship types — infer first/last author country
     from affiliation strings, author names, and abstract context
  2. Unclear study country — extract study setting country from abstract

Input:  classified_lmic_records.csv
Output: resolved_lmic_records.csv  (same file + resolved fields)

New columns added:
  authorship_type_resolved  : resolved type (1-4) or U if still unclear
  authorship_resolution_method : 'original' | 'llm_resolved' | 'unresolvable'
  country_resolved          : best-guess study country if originally unclear
  country_resolution_method : 'original' | 'llm_resolved' | 'unresolvable'
"""

import csv
import json
import os
import re
import sys
import time
import anthropic

csv.field_size_limit(sys.maxsize)

INPUT_CSV   = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\classified_lmic_records.csv"
OUTPUT_CSV  = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\resolved_lmic_records.csv"
CHECKPOINT  = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\resolve_undetermined_checkpoint.json"

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL         = "claude-opus-4-5"
BATCH_SIZE        = 30
SLEEP_BETWEEN     = 3

# World Bank 2024 LMIC country list (abbreviated — key ones)
LMIC_COUNTRIES = {
    "Afghanistan","Angola","Bangladesh","Benin","Bolivia","Brazil","Burkina Faso",
    "Burundi","Cambodia","Cameroon","Central African Republic","Chad","China",
    "Colombia","Colombia","Congo","Côte d'Ivoire","Cuba","DR Congo","Ecuador",
    "Egypt","El Salvador","Ethiopia","Ghana","Guatemala","Guinea","Haiti",
    "Honduras","India","Indonesia","Iran","Iraq","Jamaica","Jordan","Kazakhstan",
    "Kenya","Kyrgyzstan","Laos","Lebanon","Lesotho","Liberia","Libya","Madagascar",
    "Malawi","Malaysia","Mali","Mauritania","Mexico","Moldova","Mongolia","Morocco",
    "Mozambique","Myanmar","Nepal","Nicaragua","Niger","Nigeria","Pakistan",
    "Papua New Guinea","Paraguay","Peru","Philippines","Rwanda","Senegal",
    "Sierra Leone","Somalia","South Africa","South Sudan","Sri Lanka","Sudan",
    "Syria","Tajikistan","Tanzania","Thailand","Timor-Leste","Togo","Tunisia",
    "Turkey","Uganda","Ukraine","Uzbekistan","Venezuela","Vietnam","Yemen",
    "Zambia","Zimbabwe","Palestine","West Bank","Gaza",
}

CANADIAN_SIGNALS = [
    "canada","canadian","ontario","quebec","alberta","british columbia",
    "manitoba","saskatchewan","nova scotia","new brunswick","newfoundland",
    "mcgill","toronto","sickkids","stollery","cheo","dalhousie","ubc",
    " on ","montreal","vancouver","calgary","edmonton","ottawa","winnipeg",
]

LMIC_SIGNALS = [c.lower() for c in LMIC_COUNTRIES]

AUTH_SYSTEM = """You are a research analyst resolving author country affiliations for academic papers.

For each record, you are given:
- PMID
- First author name and affiliation
- Last author name and affiliation  
- Full affiliation string
- Abstract excerpt

Your task: determine the PRIMARY COUNTRY of the first author and last author.

Then assign an authorship type:
  Type 1: First = Canada, Last = Canada
  Type 2: First = Canada, Last = LMIC country
  Type 3: First = LMIC country, Last = Canada
  Type 4: First = LMIC country, Last = LMIC country
  U: Cannot determine with confidence

LMIC countries include all World Bank Low, Lower-middle, and Upper-middle income countries.
Canada is a High Income country.

Respond ONLY with a JSON array:
[
  {
    "pmid": "12345678",
    "first_author_country": "Canada",
    "last_author_country": "Uganda",
    "authorship_type": "2",
    "confidence": "high"
  }
]
If you truly cannot determine, set authorship_type to "U" and confidence to "low".
No text outside the JSON array."""

COUNTRY_SYSTEM = """You are a research analyst extracting study setting information from medical abstracts.

For each record, determine the PRIMARY COUNTRY where the study was CONDUCTED (not where authors are from).

Use clues like: hospital names, city names, country names, study population descriptions, health system references.

Respond ONLY with a JSON array:
[
  {
    "pmid": "12345678",
    "study_country": "Uganda",
    "study_region": "Sub-Saharan Africa",
    "confidence": "high"
  }
]
If you cannot determine the study country, set study_country to "" and confidence to "low".
study_region must be one of: Sub-Saharan Africa, South Asia, East Asia & Pacific, 
Latin America & Caribbean, Middle East & North Africa, Eastern Europe & Central Asia, 
Multiple/Global, Unclear.
No text outside the JSON array."""


def llm_batch(records, client, system, prompt_fn, batch_size=BATCH_SIZE):
    """Generic LLM batch processor with retry and single-record fallback."""
    results = {}
    pending = list(records)

    for i in range(0, len(pending), batch_size):
        batch = pending[i:i+batch_size]
        prompt_parts = [prompt_fn(r) for r in batch]
        user_prompt  = "\n\n---\n\n".join(prompt_parts)

        success = False
        for attempt in range(3):
            try:
                resp = client.messages.create(
                    model=LLM_MODEL, max_tokens=4000,
                    system=system,
                    messages=[{"role":"user","content":user_prompt}],
                )
                raw = resp.content[0].text.strip()
                raw = re.sub(r"^```json\s*|^```\s*|```$","",raw,flags=re.MULTILINE).strip()
                m   = re.search(r"\[.*\]", raw, re.DOTALL)
                if m:
                    parsed = json.loads(m.group(0))
                    for r in parsed:
                        results[str(r.get("pmid",""))] = r
                    success = True
                    break
            except Exception as e:
                print(f"  Batch {i//batch_size+1} attempt {attempt+1} error: {e}")
                time.sleep(10)

        if not success:
            # Single-record fallback
            for rec in batch:
                try:
                    resp = client.messages.create(
                        model=LLM_MODEL, max_tokens=300,
                        system=system,
                        messages=[{"role":"user","content":prompt_fn(rec)}],
                    )
                    raw = resp.content[0].text.strip()
                    raw = re.sub(r"^```json\s*|^```\s*|```$","",raw,flags=re.MULTILINE).strip()
                    m   = re.search(r"\[.*\]", raw, re.DOTALL)
                    if m:
                        for r in json.loads(m.group(0)):
                            results[str(r.get("pmid",""))] = r
                    time.sleep(0.5)
                except Exception as e:
                    print(f"    Single record {rec.get('pmid','')} failed: {e}")

        batch_n = i//batch_size+1
        total_n = (len(pending)-1)//batch_size+1
        print(f"  Batch {batch_n}/{total_n} done ({len(results)} resolved so far)")
        time.sleep(SLEEP_BETWEEN)

    return results


def auth_prompt(r):
    return (
        f"PMID: {r['pmid']}\n"
        f"First author: {r.get('first_author','')} | Affiliation: {r.get('first_author_affiliation','')[:300]}\n"
        f"Last author: {r.get('last_author','')} | Affiliation: {r.get('last_author_affiliation','')[:300]}\n"
        f"All affiliations: {r.get('affiliations','')[:400]}\n"
        f"Abstract: {r.get('abstract','')[:200]}"
    )


def country_prompt(r):
    return (
        f"PMID: {r['pmid']}\n"
        f"Title: {r.get('title','')[:150]}\n"
        f"Abstract: {r.get('abstract','')[:600]}\n"
        f"Affiliations: {r.get('affiliations','')[:300]}"
    )


def main():
    os.makedirs(os.path.dirname(OUTPUT_CSV), exist_ok=True)
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Load all records
    rows = []
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        reader     = csv.DictReader(f)
        base_fields = reader.fieldnames
        for row in reader:
            rows.append(row)

    print(f"Loaded {len(rows)} records")

    # Load checkpoint
    checkpoint = {}
    if os.path.exists(CHECKPOINT):
        try:
            with open(CHECKPOINT, "r", encoding="utf-8") as f:
                checkpoint = json.load(f)
            print(f"Checkpoint loaded: {len(checkpoint.get('auth',{}))} auth, "
                  f"{len(checkpoint.get('country',{}))} country resolutions")
        except Exception:
            print("Checkpoint unreadable — starting fresh")

    auth_results    = checkpoint.get("auth", {})
    country_results = checkpoint.get("country", {})

    # ── Pass 1: Resolve undetermined authorship ───────────────────────────────
    auth_pending = [r for r in rows
                    if r.get("authorship_type","U") == "U"
                    and r["pmid"] not in auth_results
                    and (r.get("first_author_affiliation") or r.get("affiliations"))]

    print(f"\nPass 1: Resolving {len(auth_pending)} undetermined authorship records ...")
    new_auth = llm_batch(auth_pending, client, AUTH_SYSTEM, auth_prompt)
    auth_results.update(new_auth)

    checkpoint["auth"] = auth_results
    with open(CHECKPOINT, "w", encoding="utf-8") as f:
        json.dump(checkpoint, f)
    print(f"  Auth resolution complete: {len(auth_results)} total resolved")

    # ── Pass 2: Resolve unclear countries ─────────────────────────────────────
    country_pending = [r for r in rows
                       if r.get("lmic_region","") in ("Unclear","")
                       and r.get("abstract","").strip()
                       and r["pmid"] not in country_results]

    print(f"\nPass 2: Resolving {len(country_pending)} unclear country records ...")
    new_country = llm_batch(country_pending, client, COUNTRY_SYSTEM, country_prompt)
    country_results.update(new_country)

    checkpoint["country"] = country_results
    with open(CHECKPOINT, "w", encoding="utf-8") as f:
        json.dump(checkpoint, f)
    print(f"  Country resolution complete: {len(country_results)} total resolved")

    # ── Merge and write output ─────────────────────────────────────────────────
    EXTRA = ["authorship_type_resolved","authorship_resolution_method",
             "country_resolved","country_resolution_method"]
    fieldnames = base_fields + [f for f in EXTRA if f not in base_fields]

    type_counts = {"1":0,"2":0,"3":0,"4":0,"U":0}
    resolved_auth = 0
    resolved_country = 0

    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()

        for row in rows:
            pmid = row["pmid"]
            orig_type = row.get("authorship_type","U")

            # Authorship resolution
            if orig_type != "U":
                row["authorship_type_resolved"]    = orig_type
                row["authorship_resolution_method"] = "original"
            elif pmid in auth_results:
                res = auth_results[pmid]
                new_type = res.get("authorship_type","U")
                if new_type != "U" and res.get("confidence","") != "low":
                    row["authorship_type_resolved"]    = new_type
                    row["authorship_resolution_method"] = "llm_resolved"
                    resolved_auth += 1
                else:
                    row["authorship_type_resolved"]    = "U"
                    row["authorship_resolution_method"] = "unresolvable"
            else:
                row["authorship_type_resolved"]    = "U"
                row["authorship_resolution_method"] = "unresolvable"

            type_counts[row["authorship_type_resolved"]] = \
                type_counts.get(row["authorship_type_resolved"], 0) + 1

            # Country resolution
            orig_region = row.get("lmic_region","")
            if orig_region not in ("Unclear",""):
                row["country_resolved"]          = row.get("lmic_countries_detected","")
                row["country_resolution_method"] = "original"
            elif pmid in country_results:
                res = country_results[pmid]
                if res.get("study_country") and res.get("confidence","") != "low":
                    row["country_resolved"]          = res["study_country"]
                    row["lmic_region"]               = res.get("study_region", orig_region)
                    row["country_resolution_method"] = "llm_resolved"
                    resolved_country += 1
                else:
                    row["country_resolved"]          = ""
                    row["country_resolution_method"] = "unresolvable"
            else:
                row["country_resolved"]          = ""
                row["country_resolution_method"] = "unresolvable"

            writer.writerow(row)

    print(f"\n=== Resolution Complete ===")
    print(f"  Authorship newly resolved: {resolved_auth} (of {len(auth_pending)} undetermined)")
    print(f"  Country newly resolved:    {resolved_country} (of {len(country_pending)} unclear)")
    print(f"\n  Final authorship distribution:")
    for t,n in sorted(type_counts.items()):
        print(f"    Type {t}: {n}")
    print(f"\nOutput: {OUTPUT_CSV}")


if __name__ == "__main__":
    main()

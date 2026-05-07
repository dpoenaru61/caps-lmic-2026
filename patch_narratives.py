"""
patch_narratives.py
===================
Re-runs narrative synthesis for periods that errored in the main run
and appends/replaces them in narrative_summaries_study2.csv.
"""

import csv
import sys
import os
import re
import time
import json
import anthropic
from collections import defaultdict

csv.field_size_limit(sys.maxsize)

INPUT_CSV     = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\classified_lmic_records.csv"
NARRATIVE_CSV = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output\narrative_summaries_study2.csv"

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL         = "claude-opus-4-5"

# Periods to re-run — add any others that errored
RERUN_PERIODS = ["2006-2010", "2011-2015"]

PERIODS = {
    "2001-2005": (2001, 2005),
    "2006-2010": (2006, 2010),
    "2011-2015": (2011, 2015),
    "2016-2020": (2016, 2020),
    "2021-2025": (2021, 2025),
}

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


def assign_period(year_str):
    try:
        y = int(year_str)
    except (ValueError, TypeError):
        return "Unknown"
    for label, (start, end) in PERIODS.items():
        if start <= y <= end:
            return label
    return "Unknown"


def narrate_period(period, abstracts, client):
    combined = "\n\n---\n\n".join(a[:600] for a in abstracts[:80])
    user_prompt = (
        f"Period: {period}\nNumber of abstracts: {len(abstracts)}\n\n"
        f"ABSTRACTS:\n{combined}"
    )
    for attempt in range(3):
        try:
            resp = client.messages.create(
                model=LLM_MODEL,
                max_tokens=1000,
                system=NARRATIVE_SYSTEM,
                messages=[{"role": "user", "content": user_prompt}],
            )
            return resp.content[0].text.strip()
        except Exception as e:
            print(f"  Attempt {attempt+1}/3 failed: {e}")
            time.sleep(15)
    return ""


def main():
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Load classified records and group abstracts by period
    by_period = defaultdict(list)
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            period = assign_period(row.get("pub_year", ""))
            if row.get("abstract"):
                by_period[period].append(row["abstract"])

    # Load existing narratives
    existing = {}
    with open(NARRATIVE_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            existing[row["period"]] = row

    # Re-run failed periods
    for period in RERUN_PERIODS:
        abstracts = by_period.get(period, [])
        print(f"Re-running narrative: {period} ({len(abstracts)} abstracts) ...")
        text = narrate_period(period, abstracts, client)
        if text:
            existing[period] = {
                "period": period,
                "n_abstracts_analysed": len(abstracts),
                "narrative": text,
            }
            print(f"  Done — {len(text)} chars")
        else:
            print(f"  Failed again — leaving blank")
        time.sleep(5)

    # Write all periods back sorted
    fieldnames = ["period", "n_abstracts_analysed", "narrative"]
    with open(NARRATIVE_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for period in sorted(PERIODS.keys()):
            if period in existing:
                writer.writerow(existing[period])

    print(f"\nNarrative CSV updated: {NARRATIVE_CSV}")
    print("Periods present:")
    for period in sorted(PERIODS.keys()):
        status = "OK" if period in existing and existing[period].get("narrative") else "MISSING"
        print(f"  {period}: {status}")


if __name__ == "__main__":
    main()

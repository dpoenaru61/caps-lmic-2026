"""
pipeline_study2.py  (v2 — retry + resume)
==========================================
Study 2: Canadian Involvement in Global & Indigenous Pediatric Surgery
         A 25-Year Bibliometric Analysis (2001–2025)

Changes from v1:
  - All HTTP calls wrapped in retry_get() with exponential backoff
  - Pagination loop cleaned up (single esearch path with retstart)
  - Resume capability: existing PMIDs in raw_records_study2.csv are loaded
    at startup and skipped, so the script can be restarted safely after a crash
  - Append mode on CSV when resuming

Author: Dan Poenaru / Montreal Children's Hospital
Random seed: 42
"""

import os
import time
import csv
import xml.etree.ElementTree as ET
from datetime import datetime
import requests

# ── Configuration ─────────────────────────────────────────────────────────────

EMAIL      = "dan.poenaru@mcgill.ca"
API_KEY    = os.environ.get("NCBI_API_KEY", "")
OUTPUT_DIR = r"G:\My Drive\A CURRENT RESEARCH\caps-bibliometrics-2026-global\output"
RAW_CSV    = os.path.join(OUTPUT_DIR, "raw_records_study2.csv")
LOG_FILE   = os.path.join(OUTPUT_DIR, "pipeline_study2.log")

START_YEAR  = 2001
END_YEAR    = 2025
CHUNK_SIZE  = 3
MAX_RECORDS = 9900
BATCH_SIZE  = 150
SLEEP_STD   = 0.5
SLEEP_LONG  = 15
MAX_RETRIES = 5
RETRY_WAIT  = [5, 15, 30, 60, 120]

# ── Journal Lists ──────────────────────────────────────────────────────────────

CORE_JOURNALS = [
    "Journal of Pediatric Surgery",
    "Pediatric Surgery International",
    "Seminars in Pediatric Surgery",
    "European Journal of Pediatric Surgery",
    "African Journal of Paediatric Surgery",
    "Annals of Pediatric Surgery",
]

GENERAL_JOURNALS = [
    # High-impact general/surgical journals
    "Annals of Surgery",
    "JAMA Surgery",
    "JAMA",
    "The Lancet",
    "The New England Journal of Medicine",
    "BMJ",
    "PLOS Medicine",
    "World Journal of Surgery",
    "Surgery",
    "American Journal of Surgery",
    "Journal of the American College of Surgeons",
    "British Journal of Surgery",
    "Surgical Endoscopy",
    "Journal of Surgical Research",
    "International Journal of Surgery",
    # Global health / global surgery journals
    "Lancet Global Health",
    "BMJ Global Health",
    "Global Health Science and Practice",
    "Journal of Global Health",
    "Annals of Global Health",
    "Bulletin of the World Health Organization",
    "Tropical Medicine and International Health",
    # Trauma / emergency surgery
    "World Journal of Emergency Surgery",
    "Injury",
    # Open access / broad scope
    "PLOS ONE",
    "Surgery Open Science",
    # Pediatric journals
    "BMC Pediatrics",
    "Pediatrics",
    "JAMA Pediatrics",
    "Archives of Disease in Childhood",
    "Acta Paediatrica",
]

PEDS_MESH = (
    '"Infant"[MeSH] OR "Child"[MeSH] OR "Adolescent"[MeSH] OR '
    '"Infant, Newborn"[MeSH] OR "Child, Preschool"[MeSH]'
)

# ── Helpers ────────────────────────────────────────────────────────────────────

def log(msg, fh=None):
    ts   = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    if fh:
        fh.write(line + "\n")
        fh.flush()


def retry_get(url, params, timeout=60, log_fh=None):
    for attempt in range(MAX_RETRIES):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except Exception as e:
            wait = RETRY_WAIT[min(attempt, len(RETRY_WAIT) - 1)]
            log(f"  HTTP error (attempt {attempt+1}/{MAX_RETRIES}): {type(e).__name__} — retrying in {wait}s", log_fh)
            time.sleep(wait)
    raise RuntimeError(f"Failed after {MAX_RETRIES} attempts: {url}")


def esearch_page(query, retmax, retstart=0, log_fh=None):
    params = {
        "db": "pubmed", "term": query,
        "retmax": retmax, "retstart": retstart,
        "retmode": "json", "email": EMAIL,
    }
    if API_KEY:
        params["api_key"] = API_KEY
    r    = retry_get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                     params, timeout=30, log_fh=log_fh)
    data = r.json()["esearchresult"]
    return data.get("idlist", []), int(data.get("count", 0))


def efetch_xml(pmids, log_fh=None):
    params = {
        "db": "pubmed", "id": ",".join(pmids),
        "rettype": "xml", "retmode": "xml", "email": EMAIL,
    }
    if API_KEY:
        params["api_key"] = API_KEY
    r = retry_get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                  params, timeout=90, log_fh=log_fh)
    return r.text


def parse_xml_records(xml_text):
    records = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return records

    for article in root.findall(".//PubmedArticle"):
        rec = {}

        pmid_el      = article.find(".//PMID")
        rec["pmid"]  = pmid_el.text.strip() if pmid_el is not None else ""

        title_el     = article.find(".//ArticleTitle")
        rec["title"] = "".join(title_el.itertext()).strip() if title_el is not None else ""

        abstract_parts  = article.findall(".//AbstractText")
        rec["abstract"] = " ".join("".join(p.itertext()).strip() for p in abstract_parts).strip()

        journal_el     = article.find(".//Journal/Title")
        rec["journal"] = journal_el.text.strip() if journal_el is not None else ""

        pub_year = ""
        py_el    = article.find(".//PubDate/Year")
        if py_el is not None:
            pub_year = py_el.text.strip()
        else:
            med_el = article.find(".//MedlineDate")
            if med_el is not None:
                pub_year = med_el.text.strip()[:4]
        rec["pub_year"] = pub_year

        authors      = []
        affiliations = []
        for author in article.findall(".//Author"):
            last = getattr(author.find("LastName"), "text", "") or ""
            fore = getattr(author.find("ForeName"), "text", "") or ""
            init = getattr(author.find("Initials"), "text", "") or ""
            authors.append(f"{last} {fore}".strip() if fore else f"{last} {init}".strip())
            for aff in author.findall(".//AffiliationInfo/Affiliation"):
                if aff.text:
                    affiliations.append(aff.text.strip())

        rec["authors"]      = "; ".join(authors)
        rec["n_authors"]    = len(authors)
        rec["affiliations"] = " | ".join(affiliations)
        rec["first_author"] = authors[0]  if authors else ""
        rec["last_author"]  = authors[-1] if authors else ""

        first_aff     = ""
        first_auth_el = article.find(".//Author")
        if first_auth_el is not None:
            fa_aff = first_auth_el.find(".//AffiliationInfo/Affiliation")
            if fa_aff is not None and fa_aff.text:
                first_aff = fa_aff.text.strip()
        rec["first_author_affiliation"] = first_aff

        last_aff       = ""
        all_authors_el = article.findall(".//Author")
        if all_authors_el:
            la_aff = all_authors_el[-1].find(".//AffiliationInfo/Affiliation")
            if la_aff is not None and la_aff.text:
                last_aff = la_aff.text.strip()
        rec["last_author_affiliation"] = last_aff

        mesh_terms    = [
            mh.find("DescriptorName").text.strip()
            for mh in article.findall(".//MeshHeading")
            if mh.find("DescriptorName") is not None
        ]
        rec["mesh_terms"] = "; ".join(mesh_terms)

        doi_el     = article.find(".//ArticleId[@IdType='doi']")
        rec["doi"] = doi_el.text.strip() if doi_el is not None else ""

        pub_types             = [pt.text.strip() for pt in article.findall(".//PublicationType") if pt.text]
        rec["publication_types"] = "; ".join(pub_types)
        rec["search_arm"]        = ""

        records.append(rec)
    return records


def build_arm1_query(y, y_end):
    jf = " OR ".join(f'"{j}"[Journal]' for j in CORE_JOURNALS)
    return f"({jf}) AND {y}:{y_end}[dp]"


def build_arm2_query(y, y_end):
    jf = " OR ".join(f'"{j}"[Journal]' for j in GENERAL_JOURNALS)
    return f"({jf}) AND ({PEDS_MESH}) AND {y}:{y_end}[dp]"


def fetch_arm(arm_name, query_fn, year_start, year_end, writer, seen_pmids, log_fh):
    total_new = 0
    chunk     = CHUNK_SIZE
    y         = year_start

    while y <= year_end:
        y_end = min(y + chunk - 1, year_end)
        query = query_fn(y, y_end)

        try:
            _, count = esearch_page(query, retmax=0, log_fh=log_fh)
        except RuntimeError as e:
            log(f"  [{arm_name}] esearch count failed {y}-{y_end}: {e}", log_fh)
            y += chunk
            continue

        log(f"  [{arm_name}] {y}-{y_end}: {count} hits", log_fh)

        if count == 0:
            y += chunk
            time.sleep(SLEEP_STD)
            continue

        if count > MAX_RECORDS and chunk > 1:
            log(f"  [{arm_name}] {count} > {MAX_RECORDS} — switching to 1-year chunks", log_fh)
            chunk = 1
            continue

        offset = 0
        while True:
            try:
                pmids_page, total = esearch_page(query, retmax=MAX_RECORDS,
                                                 retstart=offset, log_fh=log_fh)
            except RuntimeError as e:
                log(f"  [{arm_name}] esearch page failed offset {offset}: {e}", log_fh)
                break

            if not pmids_page:
                break

            new_pmids = [p for p in pmids_page if p not in seen_pmids]

            for i in range(0, len(new_pmids), BATCH_SIZE):
                batch = new_pmids[i:i + BATCH_SIZE]
                try:
                    xml_text = efetch_xml(batch, log_fh=log_fh)
                    records  = parse_xml_records(xml_text)
                    for rec in records:
                        if rec["pmid"] not in seen_pmids:
                            rec["search_arm"] = arm_name
                            writer.writerow(rec)
                            seen_pmids.add(rec["pmid"])
                            total_new += 1
                    time.sleep(SLEEP_STD)
                except RuntimeError as e:
                    log(f"  [{arm_name}] efetch failed batch {i}: {e}", log_fh)
                    time.sleep(SLEEP_LONG)

            offset += len(pmids_page)
            if len(pmids_page) < MAX_RECORDS or offset >= total:
                break
            time.sleep(SLEEP_LONG)

        y    += chunk
        chunk = CHUNK_SIZE
        time.sleep(SLEEP_STD)

    return total_new


# ── Main (with resume) ─────────────────────────────────────────────────────────

FIELDNAMES = [
    "pmid", "title", "abstract", "journal", "pub_year",
    "authors", "n_authors", "affiliations",
    "first_author", "last_author",
    "first_author_affiliation", "last_author_affiliation",
    "mesh_terms", "doi", "publication_types", "search_arm",
]


def load_existing_pmids():
    seen = set()
    if not os.path.exists(RAW_CSV):
        return seen
    try:
        with open(RAW_CSV, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("pmid"):
                    seen.add(row["pmid"])
        print(f"Resume mode: {len(seen)} existing PMIDs loaded")
    except Exception as e:
        print(f"Warning: could not read existing CSV ({e}) — starting fresh")
    return seen


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    seen_pmids = load_existing_pmids()
    resume     = len(seen_pmids) > 0
    csv_mode   = "a" if resume else "w"

    with open(RAW_CSV, csv_mode, newline="", encoding="utf-8") as csvf, \
         open(LOG_FILE, "a", encoding="utf-8") as log_fh:

        writer = csv.DictWriter(csvf, fieldnames=FIELDNAMES, extrasaction="ignore")
        if not resume:
            writer.writeheader()

        log("=== Study 2 Pipeline Start (v2) ===", log_fh)
        if resume:
            log(f"Resuming — {len(seen_pmids)} PMIDs already saved", log_fh)

        log("\n--- ARM 1: Core Pediatric Surgery Journals ---", log_fh)
        n1 = fetch_arm("arm1_core", build_arm1_query,
                       START_YEAR, END_YEAR, writer, seen_pmids, log_fh)
        log(f"Arm 1 complete: {n1} new records added", log_fh)

        log("\n--- ARM 2: General Journals + Pediatric MeSH ---", log_fh)
        n2 = fetch_arm("arm2_general", build_arm2_query,
                       START_YEAR, END_YEAR, writer, seen_pmids, log_fh)
        log(f"Arm 2 complete: {n2} new records added", log_fh)

        log(f"\n=== TOTAL UNIQUE RECORDS IN FILE: {len(seen_pmids)} ===", log_fh)
        log("=== Pipeline complete ===", log_fh)


if __name__ == "__main__":
    main()

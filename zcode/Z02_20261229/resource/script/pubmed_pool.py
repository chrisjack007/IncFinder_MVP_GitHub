"""Z02 文献线索池：PubMed esearch -> esummary -> efetch(abstract)。只取题录与摘要，不取全文。
用法: python -I pubmed_pool.py <Z02_batch_dir>
"""
import json, sys, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path

B = Path(sys.argv[1]); META = B / "01_metadata"; RAW = B / "00_raw_original" / "Z02-LIT"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
COMMON = dict(tool="incfinder_reliability", email="research@localhost")
BJ = timezone(timedelta(hours=8))
TYPING = '(MOB-SUITE[tiab] OR PlasmidFinder[tiab] OR "replicon typing"[tiab] OR "incompatibility group"[tiab] OR "Inc typing"[tiab] OR "plasmid typing"[tiab] OR "replicon type"[tiab])'
ENV = '(wastewater[tiab] OR sewage[tiab] OR sludge[tiab] OR soil[tiab] OR sediments[tiab] OR rhizosphere[tiab] OR manure[tiab] OR compost[tiab] OR environmental[tiab] OR river[tiab] OR lake[tiab] OR marine[tiab] OR estuar*[tiab] OR groundwater[tiab] OR freshwater[tiab] OR agricultur*[tiab] OR aquaculture[tiab] OR livestock[tiab] OR "animal waste"[tiab] OR "drinking water"[tiab] OR irrigation[tiab] OR phyllosphere[tiab] OR wetland[tiab] OR landfill[tiab] OR bioreactor[tiab] OR "organic fertilizer"[tiab])'
PLA = '(plasmid[ti] OR plasmids[ti] OR plasmidome[ti] OR "plasmidome"[tiab] OR "conjugative plasmid*"[tiab])'
QUERIES = {
    "P1_env_typing_2025": f"{PLA} AND {TYPING} AND {ENV} AND 2025:2026[dp]",
    "P2_plasmidome_env_2025": f"(plasmidome[tiab] OR \"plasmidome\"[ti]) AND {ENV} AND 2025:2026[dp]",
    "P3_complete_plasmid_sequences_env_2025": f"plasmid*[ti] AND (\"complete sequence*\"[tiab] OR \"long-read\"[tiab] OR \"long read\"[tiab] OR Nanopore[tiab] OR PacBio[tiab]) AND {ENV} AND 2025:2026[dp]",
}


def get(endpoint, params, post=False, retmode="xml"):
    url = BASE + endpoint + ".fcgi"
    q = {**params, **COMMON, **({} if retmode is None else {"retmode": retmode})}
    full = url + "?" + urllib.parse.urlencode(q) if not post else url
    for a in range(3):
        try:
            req = urllib.request.Request(full, data=urllib.parse.urlencode(q).encode() if post else None)
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:
            if a == 2: raise
            time.sleep(3 * (a + 1))


def now(): return datetime.now(BJ).isoformat(timespec="seconds")


ids = {}
ledger = []
for key, term in QUERIES.items():
    t0 = now()
    x = get("esearch", dict(db="pubmed", term=term, retmax=500, retmode="xml"))
    root = ET.fromstring(x)
    got = [e.text for e in root.iter("Id")]
    (RAW / f"esearch_{key}.xml").write_bytes(x)
    ids[key] = got
    ledger.append(dict(dataset="Z02-LIT", name=f"esearch_{key}.xml", endpoint="esearch db=pubmed", begin=t0, finished=now(),
                       status="saved", bytes=len(x), note=f"count={root.findtext('Count')} ids={len(got)} | {term[:400]}"))
    print(f"{key}: {root.findtext('Count')} hits, {len(got)} ids", flush=True)
    time.sleep(0.4)

union = sorted({i for v in ids.values() for i in v})
(RAW / "union_pmids.txt").write_text("\n".join(union) + "\n")
print("union pmids:", len(union), flush=True)

summ = {}
for i in range(0, len(union), 100):
    part = union[i:i + 100]
    t0 = now()
    x = get("esummary", dict(db="pubmed", id=",".join(part)), post=True)
    (RAW / f"esummary_{i // 100 + 1:02d}.xml").write_bytes(x)
    ledger.append(dict(dataset="Z02-LIT", name=f"esummary_{i // 100 + 1:02d}.xml", endpoint="esummary db=pubmed", begin=t0, finished=now(), status="saved", bytes=len(x), note=f"pmids {i + 1}-{i + len(part)}"))
    root = ET.fromstring(x)
    for d in root.iter("DocumentSummary"):
        pm = d.findtext("Id")
        art = [a for a in d.iter("ArticleId") if a.get("IdType") in ("doi", "pmc")]
        summ[pm] = dict(pmid=pm, title=" ".join((d.findtext("Title") or "").split()), journal=d.findtext("Source") or "",
                        pubdate=d.findtext("PubDate") or "", doi=next((a.text for a in art if a.get("IdType") == "doi"), ""),
                        pmcid=next((a.text for a in art if a.get("IdType") == "pmc"), ""),
                        authors=(d.findtext("AuthorList/Author/Name") or ""), hits=[k for k, v in ids.items() if pm in v])
    print(f"  esummary {i + 1}-{i + len(part)}: {len(list(root.iter('DocumentSummary')))} docs", flush=True)
    time.sleep(0.4)

absx = {}
for i in range(0, len(union), 100):
    part = union[i:i + 100]
    t0 = now()
    x = get("efetch", dict(db="pubmed", id=",".join(part), rettype="abstract", retmode="xml"), post=True)
    (RAW / f"abstracts_{i // 100 + 1:02d}.xml").write_bytes(x)
    ledger.append(dict(dataset="Z02-LIT", name=f"abstracts_{i // 100 + 1:02d}.xml", endpoint="efetch db=pubmed rettype=abstract", begin=t0, finished=now(), status="saved", bytes=len(x), note=f"pmids {i + 1}-{i + len(part)}"))
    root = ET.fromstring(x)
    for art in root.iter("PubmedArticle"):
        pm = art.findtext("MedlineCitation/PMID")
        parts = []
        for ab in art.iter("AbstractText"):
            lab = ab.get("Label")
            parts.append((f"[{lab}] " if lab else "") + "".join(ab.itertext()))
        absx[pm] = " ".join(" ".join(parts).split())
    print(f"  abstracts {i + 1}-{i + len(part)}", flush=True)
    time.sleep(0.4)

for pm, s in summ.items():
    s["abstract"] = absx.get(pm, "")
    s["has_pmc"] = bool(s["pmcid"])
json.dump(summ, open(B / "02_tables" / "pubmed_pool.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
with open(META / "transfer.jsonl", "a", encoding="utf-8") as f:
    for e in ledger: f.write(json.dumps(e, ensure_ascii=False) + "\n")
with open(META / "attempts.csv", "a", encoding="utf-8") as f:
    for e in ledger: f.write(",".join(json.dumps(str(e.get(k, "")), ensure_ascii=False) for k in ("dataset", "name", "begin", "endpoint", "status", "bytes", "note")) + "\n")
print("done; pool size", len(summ), "| with abstract", sum(1 for s in summ.values() if s["abstract"]), "| with PMC", sum(1 for s in summ.values() if s["has_pmc"]))

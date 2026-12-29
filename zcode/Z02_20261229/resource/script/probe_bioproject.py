"""对 paper_data_accessions.csv 提取到的每个 BioProject（PRJNA/PRJEB/PRJDB）与 ENA/SRA
（SRP/ERP/DRP）编号做 NCBI nuccore 计数探针（只 esearch，不取件）：
  1) <编号>[BioProject] 的总记录数；2) 再 AND plasmid[Title] 的记录数。
请求间隔 >=1.5 秒（NCBI 与 Europe PMC 合计每秒不超过 1 次）；每次请求追加一行
01_metadata/transfer.jsonl（dataset="Z02-PROBE"，bytes 为响应字节数）。
结果写 02_tables/bioproject_probe.csv。
用法: python -I probe_bioproject.py <Z02_batch_dir>
"""
import csv, hashlib, json, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

B = Path(sys.argv[1])
META = B / "01_metadata"
BJ = timezone(timedelta(hours=8))
now = lambda: datetime.now(BJ).isoformat(timespec="seconds")
INTERVAL = 1.6

def esearch(term):
    url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode(
        dict(db="nuccore", term=term, retmode="json", retmax=0,
             tool="incfinder_reliability", email="research@localhost"))
    t0m = time.monotonic()
    e = dict(dataset="Z02-PROBE", name=f"esearch_{re.sub(r'[^A-Za-z0-9]+', '_', term)[:60]}.json",
             source=url, endpoint="esearch db=nuccore", begin=now(), status="failed", code=0, bytes=0)
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            x = r.read(); code = r.status; ct = r.headers.get("Content-Type", "")
        d = json.loads(x)["esearchresult"]
        n = int(d.get("count", "0"))
        e.update(status="saved", code=code, bytes=len(x), sha256=hashlib.sha256(x).hexdigest(),
                 content_type=ct, finished=now(), seconds=round(time.monotonic() - t0m, 3), note=term)
        return n, e
    except Exception as ex:
        e.update(error=f"{type(ex).__name__}: {ex}"[:200], finished=now(), seconds=round(time.monotonic() - t0m, 3), note=term)
        return None, e

def log(e):
    with open(META / "transfer.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")

# 收集编号 → 来源论文
rows = list(csv.DictReader(open(B / "02_tables" / "paper_data_accessions.csv", encoding="utf-8-sig")))
found = {}   # acc -> set(pmid)
for r in rows:
    pm = r["pmid"]
    for m in re.finditer(r"\bPRJ(?:NA|EB|DB|CA|DA|EJ)\d{4,}|\b(?:SRP|ERP|DRP)\d{5,}", r["data_accessions"]):
        found.setdefault(m.group(0), set()).add(pm)
print(f"待探针编号 {len(found)} 个", flush=True)

out = []
for i, (acc, pmids) in enumerate(sorted(found.items()), 1):
    term1 = f"{acc}[BioProject]"
    term2 = f"{acc}[BioProject] AND plasmid[Title]"
    n1, e1 = esearch(term1); log(e1); time.sleep(INTERVAL)
    n2, e2 = esearch(term2); log(e2); time.sleep(INTERVAL)
    if n1 is None or n2 is None:
        verdict = "查询失败"
    elif n1 == 0:
        verdict = "空"
    elif n2 > 0:
        verdict = "有带质粒记录可反查"
    else:
        verdict = "只有宏基因组读段"
    out.append(dict(accession=acc, source_pmids=";".join(sorted(pmids)),
                    nuccore_total=n1 if n1 is not None else "", plasmid_title=n2 if n2 is not None else "",
                    verdict=verdict))
    print(f"[{i}/{len(found)}] {acc} total={n1} plasmid={n2} -> {verdict} | PMID {';'.join(sorted(pmids))}", flush=True)

with open(B / "02_tables" / "bioproject_probe.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["accession", "source_pmids", "nuccore_total", "plasmid_title", "verdict"])
    w.writeheader(); w.writerows(out)
print(f"done bioproject_probe.csv {len(out)} 行", flush=True)

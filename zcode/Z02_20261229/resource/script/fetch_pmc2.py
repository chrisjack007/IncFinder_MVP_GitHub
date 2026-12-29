"""Z02 文献全文（第二次）：按 Europe PMC 核对后的 PMCID 取 fullTextXML，逐篇记账并扫描分型工具、数据编号、补充材料。
用法: python -I fetch_pmc2.py <Z02_batch_dir>
"""
import csv, hashlib, html, json, re, sys, time, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

B = Path(sys.argv[1]); META = B / "01_metadata"; RAW = B / "00_raw_original" / "Z02-LIT" / "PMC_epmc"; RAW.mkdir(parents=True, exist_ok=True)
BJ = timezone(timedelta(hours=8))
now = lambda: datetime.now(BJ).isoformat(timespec="seconds")
pool = json.load(open(B / "02_tables/pubmed_pool.json", encoding="utf-8"))
TOOLS = r"MOB-?SUITE|MOB-?typer|MOB-?recon|PlasmidFinder|COPLA|plasmidVerify|Plaspline|mlplasmids|PlasmidDRA|geNomad|PlasFlow|SCAPP|PlasME|PlasClass|PlasForest|metaPLASMID|metaSPAdes|Recall|Centrifuge|PlaScope|PPR-Meta|DeepPlasmid|Platon|VirSorter|Seeker"
TOOLS_RE = re.compile(TOOLS, re.I)
DATA_RE = re.compile(r"\b(PRJ[NED][A-Z]\d{4,}|PRJDB\d{4,}|ERP\d{6,}|SRP\d{6,}|DRP\d{6,}|10\.5281/zenodo\.\d+|10\.6084/m9\.figshare\.\d+(?:\.v\d+)?|10\.1016/j\.datax\.20\d\d\.\d+)")
rows = []
for pm, p in sorted(pool.items(), key=lambda x: x[1].get("pmcid_epmc", "")):
    pmc = p.get("pmcid_epmc", "")
    if not pmc:
        continue
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML"
    t0 = now(); e = dict(dataset="Z02-LIT", name=f"{pmc}_PMID{pm}.xml", source=url, endpoint="EuropePMC fullTextXML (verified PMCID)", begin=t0, status="failed", bytes=0)
    out = dict(pmid=pm, pmcid=pmc, doi=p["doi"], title=p["title"][:160], year=p["year"], journal=p["journal"][:50], hits=";".join(p["hits"]))
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            x = r.read()
        (RAW / e["name"]).write_bytes(x)
        txt = x.decode("utf-8", "replace")
        body_noref = re.sub(r"<ref-list.*?</ref-list>", " ", txt, flags=re.S)
        body = html.unescape(re.sub(r"<[^>]+>", " ", body_noref))
        # 正文里的工具名（排除参考文献）
        tools = sorted(set(m.group(0) for m in TOOLS_RE.finditer(body)))
        # 只在 Methods/Journal-info 之外的正文里找数据编号
        dataids = sorted(set(m if m.startswith("10.") else m for m in DATA_RE.findall(body)))
        supp = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())[:200] for s in re.findall(r"<supplementary-material.*?</supplementary-material>", txt, re.S)]
        lic = re.search(r"<license-p>(.*?)</license-p>", txt, re.S)
        mobsuite_typing = bool(re.search(r"MOB-?typer|replicon (?:family|type)s? (?:were|was) (?:determined|assigned|predicted)|PlasmidFinder", body))
        inc_terms = sorted(set(re.findall(r"\bInc[A-Z]{1,3}\d{0,2}\b", body)))
        e.update(status="saved", bytes=len(x), sha256=hashlib.sha256(x).hexdigest(), finished=now(), note=f"tools={'|'.join(tools)[:160]} dataids={len(dataids)} typing={int(mobsuite_typing)}")
        out.update(bytes=len(x), tools=tools, dataids=dataids[:10], n_dataids=len(dataids), supplementary=supp[:5], n_supp=len(supp),
                   license=html.unescape(re.sub(r"<[^>]+>", " ", lic.group(1))).strip()[:100] if lic else "",
                   has_replicon_typing=mobsuite_typing, inc_terms=inc_terms[:30], n_inc_terms=len(inc_terms),
                   n_tables=len(re.findall(r"<table-wrap", txt)), n_plasmid_mentions=len(re.findall(r"plasmid", body, re.I)),
                   title_epmc=" ".join(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).split())[:160] if (m := re.search(r"<article-title>(.*?)</article-title>", txt, re.S)) else "")
        print(f"{pmc} {len(x):>8,d} B typing={int(mobsuite_typing)} incs={len(inc_terms):2d} data={len(dataids):2d} supp={len(supp)} | {p['first_author'][:12]} {p['year']} {p['title'][:70]}", flush=True)
    except Exception as ex:
        e.update(error=f"{type(ex).__name__}: {ex}"[:200], finished=now())
        print(f"{pmc} FAILED {e['error'][:80]} | {p['title'][:60]}", flush=True)
    rows.append(out)
    with open(META / "transfer.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(META / "attempts.csv", "a", encoding="utf-8") as f: f.write(",".join(json.dumps(str(e.get(k, "")), ensure_ascii=False) for k in ("dataset", "name", "begin", "endpoint", "status", "bytes", "note")) + "\n")
    time.sleep(0.25)
json.dump(rows, open(B / "02_tables" / "pmc_fulltext_scan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
with open(B / "02_tables" / "pmc_fulltext_scan.csv", "w", encoding="utf-8-sig", newline="") as f:
    keys = ["pmid", "pmcid", "doi", "year", "journal", "title", "bytes", "has_replicon_typing", "tools", "n_inc_terms", "n_dataids", "dataids", "n_supp", "n_tables", "license", "hits"]
    w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader()
    for r in rows: w.writerow({**r, "tools": "|".join(r.get("tools", [])), "dataids": "|".join(r.get("dataids", []))})
print("done", len(rows))

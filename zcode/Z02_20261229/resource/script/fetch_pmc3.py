"""Z02 文献全文（第三次）：只续取 pubmed_pool.json 中有核对后 PMCID（pmcid_epmc）而
PMC_epmc 目录尚缺对应文件的全文；已有文件只从磁盘读取、不重取。
- URL: https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML
- 请求间隔 >=3 秒；遇 429 或 5xx（以及网络异常）退避后重试，单篇最多重试 3 次（即最多 4 次尝试）；
- 每次请求（含失败）追加一行到 01_metadata/transfer.jsonl，schema 与 fetch_pmc2 相同
  （dataset="Z02-LIT"，endpoint="EuropePMC fullTextXML (verified PMCID)"，bytes/sha256 成功时必填）；
- 扫描逻辑沿用 fetch_pmc2.py（正文去掉 ref-list 后找分型工具名与数据编号），
  重写 02_tables/pmc_scan.csv（14 列旧列名不变）与 pmc_fulltext_scan.json（保留旧键并扩充），
  覆盖全部已取全文。
用法: python -I fetch_pmc3.py <Z02_batch_dir>
"""
import csv, hashlib, html, json, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path

B = Path(sys.argv[1])
META = B / "01_metadata"
RAW = B / "00_raw_original" / "Z02-LIT" / "PMC_epmc"
RAW.mkdir(parents=True, exist_ok=True)
BJ = timezone(timedelta(hours=8))
now = lambda: datetime.now(BJ).isoformat(timespec="seconds")
pool = json.load(open(B / "02_tables/pubmed_pool.json", encoding="utf-8"))

TOOLS = r"MOB-?SUITE|MOB-?typer|MOB-?recon|PlasmidFinder|COPLA|plasmidVerify|Plaspline|mlplasmids|PlasmidDRA|geNomad|PlasFlow|SCAPP|PlasME|PlasClass|PlasForest|metaPLASMID|metaSPAdes|Recall|Centrifuge|PlaScope|PPR-Meta|DeepPlasmid|Platon|VirSorter|Seeker"
TOOLS_RE = re.compile(TOOLS, re.I)
DATA_RE = re.compile(r"\b(PRJ[NED][A-Z]\d{4,}|PRJDB\d{4,}|ERP\d{6,}|SRP\d{6,}|DRP\d{6,}|10\.5281/zenodo\.\d+|10\.6084/m9\.figshare\.\d+(?:\.v\d+)?|10\.1016/j\.datax\.20\d\d\.\d+)")
# 生境短标签（沿用旧 pmc_scan.csv 的 soil/ww/fresh/... 风格，略作扩充）
HABITATS = [("ww", r"wastewater|sewage|WWTP|influent|effluent|activated sludge|\bsludge"),
            ("soil", r"\bsoil\b|rhizosphere|\bsoil-"),
            ("sediment", r"sediment"),
            ("fresh", r"\briver|\blake\b|freshwater|stream\b|\bpond\b"),
            ("marine", r"marine|seawater|ocean\b|estuar|coastal water"),
            ("ground", r"groundwater|drinking water"),
            ("plant", r"\bplant\b|phyllosphere|vegetable|\bcrop\b|\broot\b"),
            ("gut", r"\bgut\b|intestinal|faecal|fecal"),
            ("clinical", r"clinical|hospital|\bpatient\b|ICU\b"),
            ("animal", r"livestock|swine|pig\b|poultry|chicken|cattle|\bcalf|manure|farm\b|aquaculture|animal"),
            ("food", r"\bfood\b"),
            ("air", r"\bair\b|aerosol|atmospher")]

INTERVAL = 3.2      # 两次 Europe PMC 请求之间的最小间隔（秒）
MAX_RETRIES = 3     # 429/5xx/网络异常时最多重试次数（不含首次）
BACKOFF = [20, 40, 60]

def append_ledger(e):
    with open(META / "transfer.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")

def scan_fulltext(x, p, pm, pmc):
    """沿用 fetch_pmc2.py 的扫描口径：去掉 ref-list 后找工具名与数据编号。"""
    txt = x.decode("utf-8", "replace")
    body_noref = re.sub(r"<ref-list.*?</ref-list>", " ", txt, flags=re.S)
    body = html.unescape(re.sub(r"<[^>]+>", " ", body_noref))
    tools = sorted(set(m.group(0) for m in TOOLS_RE.finditer(body)))
    dataids = sorted(set(DATA_RE.findall(body)))
    supp = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())[:200]
            for s in re.findall(r"<supplementary-material.*?</supplementary-material>", txt, re.S)]
    lic = re.search(r"<license-p>(.*?)</license-p>", txt, re.S)
    typing = bool(re.search(r"MOB-?typer|replicon (?:family|type)s? (?:were|was) (?:determined|assigned|predicted)|PlasmidFinder", body))
    inc_terms = sorted(set(re.findall(r"\bInc[A-Z]{1,3}\d{0,2}\b", body)))
    habitats = [t for t, pat in HABITATS if re.search(pat, body, re.I)]
    title_epmc = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).split())[:200] if (m := re.search(r"<article-title>(.*?)</article-title>", txt, re.S)) else ""
    info = dict(tools=tools, dataids=dataids, supp=supp, typing=typing, inc_terms=inc_terms,
                habitats=habitats, title_epmc=title_epmc,
                license=html.unescape(re.sub(r"<[^>]+>", " ", lic.group(1))).strip()[:120] if lic else "",
                n_tables=len(re.findall(r"<table-wrap", txt)),
                n_plasmid=len(re.findall(r"plasmid", body, re.I)),
                supp_mentions=len(re.findall(r"supplement|Table S\d", body, re.I)))
    return info, txt

# ---------- 第 1 步：确定待取清单 ----------
todo, have = [], []
for pm, p in sorted(pool.items()):
    pmc = p.get("pmcid_epmc", "")
    if not pmc:
        continue
    files = list(RAW.glob(f"{pmc}_*.xml"))
    (have if files else todo).append((pm, pmc, p))
print(f"pool={len(pool)} 有核对PMCID={len(todo)+len(have)} 已有文件={len(have)} 待取={len(todo)}", flush=True)
for pm, pmc, p in todo:
    print(f"  TOFETCH {pmc} PMID{pm} | {p['first_author']} {p['year']} {p['title'][:60]}", flush=True)

# ---------- 第 2 步：逐篇续取 ----------
for i, (pm, pmc, p) in enumerate(todo, 1):
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML"
    name = f"{pmc}_PMID{pm}.xml"
    got = None
    for attempt in range(1, MAX_RETRIES + 2):
        t0m = time.monotonic()
        e = dict(dataset="Z02-LIT", name=name, source=url, endpoint="EuropePMC fullTextXML (verified PMCID)",
                 begin=now(), status="failed", code=0, bytes=0, note=f"attempt {attempt}/{MAX_RETRIES+1}")
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                x = r.read(); code = r.status; ct = r.headers.get("Content-Type", "")
            info, _ = scan_fulltext(x, p, pm, pmc)
            (RAW / name).write_bytes(x)
            e.update(status="saved", code=code, bytes=len(x),
                     sha256=hashlib.sha256(x).hexdigest(),
                     saved_path=f"00_raw_original/Z02-LIT/PMC_epmc/{name}", content_type=ct,
                     finished=now(), seconds=round(time.monotonic() - t0m, 3),
                     note=f"attempt {attempt}; tools={'|'.join(info['tools'])[:120] or 'none'}; dataids={len(info['dataids'])}; typing={int(info['typing'])}")
            append_ledger(e)
            got = x
            print(f"[{i}/{len(todo)}] {pmc} {len(x):>8,d} B typing={int(info['typing'])} incs={len(info['inc_terms']):2d} data={len(info['dataids']):2d} | {p['first_author'][:14]} {p['year']} {p['title'][:60]}", flush=True)
            break
        except urllib.error.HTTPError as ex:
            e.update(code=ex.code, error=f"HTTPError {ex.code}: {ex.reason}", finished=now(), seconds=round(time.monotonic() - t0m, 3))
            append_ledger(e)
            print(f"[{i}/{len(todo)}] {pmc} HTTP {ex.code} (attempt {attempt})", flush=True)
            if ex.code == 429 or 500 <= ex.code < 600:
                if attempt <= MAX_RETRIES:
                    time.sleep(BACKOFF[min(attempt, len(BACKOFF)) - 1])
                    continue
            break  # 404 等其它状态码不重试
        except Exception as ex:
            e.update(code=0, error=f"{type(ex).__name__}: {ex}"[:200], finished=now(), seconds=round(time.monotonic() - t0m, 3))
            append_ledger(e)
            print(f"[{i}/{len(todo)}] {pmc} {type(ex).__name__} (attempt {attempt})", flush=True)
            if attempt <= MAX_RETRIES:
                time.sleep(BACKOFF[min(attempt, len(BACKOFF)) - 1])
    if got is None:
        print(f"[{i}/{len(todo)}] {pmc} FAILED 放弃（已记账）| {p['title'][:60]}", flush=True)
    if i < len(todo):
        time.sleep(INTERVAL)

# ---------- 第 3 步：从磁盘统一重扫全部已取全文 ----------
rows, json_rows = [], []
for pm, p in sorted(pool.items()):
    pmc = p.get("pmcid_epmc", "")
    if not pmc:
        continue
    files = list(RAW.glob(f"{pmc}_*.xml"))
    if not files:
        continue
    x = files[0].read_bytes()
    info, _ = scan_fulltext(x, p, pm, pmc)
    rows.append(dict(pmid=pm, pmcid=pmc, doi=p["doi"], title=p["title"][:200], year=p["year"],
                     journal=p["journal"][:60], hits=";".join(p.get("hits", [])), bytes=len(x),
                     has_replicon_typing=info["typing"], tools=info["tools"], dataids=info["dataids"],
                     n_dataids=len(info["dataids"]), supplementary=info["supp"], n_supp=len(info["supp"]),
                     license=info["license"], inc_terms=info["inc_terms"], n_inc_terms=len(info["inc_terms"]),
                     n_tables=info["n_tables"], n_plasmid_mentions=info["n_plasmid"], habitats=info["habitats"],
                     title_epmc=info["title_epmc"]))
    json_rows.append(dict(tag=f"{p['first_author'].replace('-', '')}{p['year']}_{pm}", pmc=pmc, pmid=pm,
                          year=p["year"], first_author=p["first_author"], bytes=len(x), tools=info["tools"],
                          dataids=info["dataids"], n_dataids=len(info["dataids"]), inc_terms=info["inc_terms"][:30],
                          n_inc_terms=len(info["inc_terms"]), supp_mentions=info["supp_mentions"],
                          n_supp=len(info["supp"]), supplementary=info["supp"][:6], doi=p["doi"],
                          title=info["title_epmc"] or p["title"][:160], license=info["license"],
                          has_replicon_typing=info["typing"], n_tables=info["n_tables"],
                          n_plasmid_mentions=info["n_plasmid"], habitats=info["habitats"]))

json.dump(json_rows, open(B / "02_tables" / "pmc_fulltext_scan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
keys14 = ["pmid", "pmcid", "title", "journal", "year", "typing", "tools", "incs", "dataids", "n_data", "n_supp", "habitats", "n_plasmid", "bytes"]
with open(B / "02_tables" / "pmc_scan.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=keys14, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({**r, "typing": r["has_replicon_typing"], "tools": "|".join(r["tools"]),
                    "incs": r["n_inc_terms"], "dataids": "|".join(r["dataids"]), "n_data": r["n_dataids"],
                    "n_supp": r["n_supp"], "habitats": "/".join(r["habitats"]),
                    "n_plasmid": r["n_plasmid_mentions"]})
print(f"done 全文覆盖 {len(rows)} 篇；pmc_scan.csv 与 pmc_fulltext_scan.json 已重写", flush=True)

"""Z02: 把严格分型记录追到原始 GenBank 记录（RefSeq NZ_ 的 COMMENT 跨行给出原始 accession），
取原始记录的 DBLINK BioProject、提交者、日期、PMID，再按原始 BioProject 分组。
用法: python -I trace_origin.py <Z02_batch_dir>
"""
import collections, csv, json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

B = Path(sys.argv[1]); RAW = B / "00_raw_original" / "Z02-GBK-IE" / "NCBI"; TAB = B / "02_tables"
rows = list(csv.DictReader(open(TAB / "metadata_IE.csv", encoding="utf-8-sig")))
strict = [r for r in rows if int(r["strict_n"]) > 0]
raw = "".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(RAW.glob("gb_chunk*.gb")))
recs = {}
for rec in raw.split("\n//\n"):
    m = re.search(r"\nVERSION\s+(\S+)", rec)
    if m: recs[m.group(1)] = rec


def info(rec):
    db = rec[rec.find("\nDBLINK"):rec.find("\nDBLINK") + 200] if "\nDBLINK" in rec else ""
    sub = re.search(r"JOURNAL\s+Submitted \(([^)]+)\)\s*(.{0,160})", rec, re.S)
    pm = re.search(r"\n\s+PUBMED\s+(\d+)", rec)
    same = re.search(r"identical to\s+(\S+?)\.?\s", rec)
    return dict(dblink=" ".join(db.split())[:140], submitted=sub.group(1) if sub else "",
                submitter=" ".join(sub.group(2).split())[:120] if sub else "", pubmed=pm.group(1) if pm else "",
                orig=same.group(1).rstrip(".") if same else "")


info_ = {}
for r in strict:
    info_[r["accession"]] = info(recs.get(r["accession"], ""))
need = sorted({v["orig"] for v in info_.values() if v["orig"]})
print(f"严格分型 {len(strict)} 条；RefSeq 副本 {len(need)} 条，需取原始记录")
if need:
    cache = RAW / "orig_records_gb.gb"
    if cache.exists():
        x = cache.read_text(encoding="utf-8")
    else:
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
        data = urllib.parse.urlencode(dict(db="nuccore", id=",".join(need), rettype="gb", retmode="text",
                                          tool="incfinder_reliability", email="research@localhost")).encode()
        x = urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=180).read().decode("utf-8", "replace")
        cache.write_text(x, encoding="utf-8")
        with open(B / "01_metadata" / "transfer.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(dataset="Z02-GBK-IE", name="orig_records_gb.gb", endpoint="efetch db=nuccore rettype=gb",
                                     source=url, status="saved", bytes=len(x.encode()), note=f"{len(need)} original accessions of RefSeq copies"), ensure_ascii=False) + "\n")
    orecs = {}
    for rec in x.split("\n//\n"):
        m = re.search(r"\nVERSION\s+(\S+)", rec)
        if m: orecs[m.group(1)] = rec
    for acc, v in info_.items():
        if v["orig"] in orecs:
            o = info(orecs[v["orig"]])
            v.update(orig_dblink=o["dblink"], orig_submitted=o["submitted"], orig_submitter=o["submitter"], orig_pubmed=o["pubmed"],
                     orig_bioproject=";".join(re.findall(r"BioProject:\s*(\S+)", o["dblink"])), orig_biosample=";".join(re.findall(r"BioSample:\s*(\S+)", o["dblink"])),
                     orig_length=int(re.search(r"(\d+) bp", orecs[v["orig"]].lstrip().splitlines()[0]).group(1)),
                     orig_definition=" ".join(l[12:].strip() for l in orecs[v["orig"]][orecs[v["orig"]].find("\nDEFINITION"):orecs[v["orig"]].find("\nACCESSION")].splitlines()[1:]))
        else:
            v.update(orig_bioproject="", orig_submitter=v["submitter"], orig_submitted=v["submitted"], orig_pubmed=v["pubmed"], orig_dblink="", orig_biosample="",
                     orig_length=int(r_["length_bp"]) if (r_ := next((q for q in strict if q["accession"] == acc), None)) else 0, orig_definition=r_["definition"] if r_ else "")
        r_ = next(q for q in strict if q["accession"] == acc)
        v.update(accession=acc, inc=r_["inc_strict"], iso=r_["isolation_source"], geo=r_["geo_loc_name"], org=r_["organism"],
                 date=r_["collection_date"], host=r_["host"], bp=int(r_["length_bp"]), definition=r_["definition"], plasmid=r_["plasmid"])

groups = collections.defaultdict(list)
for acc, v in info_.items():
    for bp in (v["orig_bioproject"].split(";") if v["orig_bioproject"] else ["(原始记录无 BioProject)"]):
        groups[bp].append(v)
out = []
for bp, vs in sorted(groups.items(), key=lambda x: -len(x[1])):
    g = dict(bioproject=bp, n_records=len(vs), total_bp=sum(v["bp"] for v in vs),
             submitters=sorted(set(v["orig_submitter"][:80] for v in vs)), submitted=sorted(set(v["orig_submitted"][:11] for v in vs)),
             pubmed=sorted(set(v["orig_pubmed"] for v in vs if v["orig_pubmed"])),
             inc_types=sorted(set(t for v in vs for t in v["inc"].split("; "))), n_inc_types=len(set(t for v in vs for t in v["inc"].split("; "))),
             isolation=dict(collections.Counter(v["iso"] or "(空)" for v in vs)), geo=sorted(set(v["geo"][:30] for v in vs if v["geo"])),
             dates=sorted(set(v["date"][:7] for v in vs if v["date"])), hosts=sorted(set(v["org"][:35] for v in vs)),
             accessions=sorted(v["orig"] or v["accession"] for v in vs))
    out.append(g)
    print(f"\n[{bp}] {len(vs)} 条 | {g['total_bp']:,} bp | Inc 类型 {g['n_inc_types']}")
    print(f"   提交者: {g['submitters'][:3]}")
    print(f"   提交日期: {g['submitted'][:5]}  PMID: {g['pubmed']}")
    print(f"   Inc: {g['inc_types']}")
    print(f"   来源: {g['isolation']}")
    print(f"   地点: {g['geo'][:6]}  采样: {g['dates'][:6]}")
    print(f"   宿主: {g['hosts'][:5]}")
    print(f"   示例: {g['accessions'][0]} {vs[0]['definition'][:110]}")
json.dump(out, open(TAB / "strict_by_origin_bioproject.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(info_, open(TAB / "strict_records_origin.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
with (TAB / "strict_by_origin_bioproject.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(["bioproject", "n_records", "total_bp", "n_inc_types", "inc_types", "n_isolation_sources", "isolation_sources", "geo", "submitted", "pubmed", "submitters", "accessions"])
    for g in out: w.writerow([g["bioproject"], g["n_records"], g["total_bp"], g["n_inc_types"], "; ".join(g["inc_types"]), len(g["isolation"]), "; ".join(f"{k}({v})" for k, v in g["isolation"].items()), "; ".join(g["geo"]), "; ".join(g["submitted"]), "; ".join(g["pubmed"]), " | ".join(g["submitters"]), ",".join(g["accessions"])])

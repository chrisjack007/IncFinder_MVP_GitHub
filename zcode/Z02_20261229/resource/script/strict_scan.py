"""Z02-GBK-IE 严格扫描：按字段段切分 GenBank 记录，只认 DEFINITION / note / COMMENT 里的显式分型标注。
/product 里的 "IncF plasmid ... protein" 是基因产物通用名，单独记录、不计入分型。
用法: python -I strict_scan.py <Z02_batch_dir>
"""
import collections, csv, json, re, sys
from pathlib import Path

B = Path(sys.argv[1]); RAW = B / "00_raw_original" / "Z02-GBK-IE" / "NCBI"; TAB = B / "02_tables"
INCT = r"(Inc[A-Z]{1,3}\d{0,2}(?:\([^)\s]{1,12}\))?(?:/[A-Z]{1,3}\d{0,2})?)"
DEF_RE = re.compile(r"(?<![A-Za-z])" + INCT + r"(?![A-Za-z0-9])")
NOTE_RE = re.compile(r"(?:incompatibilit\w*|\binc(?:\s*group)?\b|replicon|relaxase|\bmob\b)\D{0,30}?" + INCT + r"(?![A-Za-z0-9])", re.I)
TOOLS_RE = re.compile(r"MOB-?SUITE|PlasmidFinder|COPLA|plasmidVerify|mlplasmids|MOB-?recon|PlasmidDRA", re.I)


def seg(rec, start, ends):
    i = rec.find("\n" + start)
    if i < 0:
        return ""
    cands = [rec.find("\n" + e, i + 1) for e in ends]
    j = min([c for c in cands if c > 0] + [len(rec)])
    return rec[i:j]


def joined(s):
    return " ".join(l[12:].strip() for l in s.splitlines()[1:])


rows = []
for p in sorted(RAW.glob("gb_chunk*.gb")):
    for rec in p.read_text(encoding="utf-8", errors="replace").split("\n//\n"):
        if not rec.lstrip().startswith("LOCUS"):
            continue
        first = rec.lstrip().splitlines()[0]
        definition = joined(seg(rec, "DEFINITION", ["ACCESSION"]))
        comment = joined(seg(rec, "COMMENT", ["FEATURES", "PRIMARY", "CONTIG", "ORIGIN"]))
        feat = seg(rec, "FEATURES", ["ORIGIN"])
        db = seg(rec, "DBLINK", ["KEYWORDS", "Keywords", "REFERENCE", "COMMENT", "FEATURES", "PRIMARY"])
        notes = re.findall(r'/note="((?:[^"]|"")*)"', feat)
        products = re.findall(r'/product="((?:[^"]|"")*)"', feat)
        org = re.search(r"\n\s+ORGANISM\s+(.*)", rec)
        acc = re.search(r"\nVERSION\s+(\S+)", rec)
        ln = re.search(r"(\d+) bp", first)
        d = set(DEF_RE.findall(definition))
        n = set()
        for x in notes:
            n |= set(NOTE_RE.findall(x))
        c = set(DEF_RE.findall(comment))
        prod = set()
        for x in products:
            prod |= set(DEF_RE.findall(x))
        rows.append(dict(
            accession=acc.group(1) if acc else "", length_bp=int(ln.group(1)) if ln else 0,
            definition=definition, organism=org.group(1).strip() if org else "",
            isolation_source="; ".join(dict.fromkeys(re.findall(r'/isolation_source="([^"]*)"', feat))),
            geo_loc_name="; ".join(dict.fromkeys(re.findall(r'/geo_loc_name="([^"]*)"', feat))),
            host="; ".join(dict.fromkeys(re.findall(r'/host="([^"]*)"', feat))),
            collection_date="; ".join(dict.fromkeys(re.findall(r'/collection_date="([^"]*)"', feat))),
            strain="; ".join(dict.fromkeys(re.findall(r'/(?:strain|isolate)="([^"]*)"', feat))),
            plasmid="; ".join(dict.fromkeys(re.findall(r'/plasmid="([^"]*)"', feat))),
            bioproject="; ".join(dict.fromkeys(re.findall(r"BioProject:\s*(\S+)", db))),
            biosample="; ".join(dict.fromkeys(re.findall(r"BioSample:\s*(\S+)", db))),
            pubmed="; ".join(dict.fromkeys(re.findall(r"\n\s+PUBMED\s+(\d+)", rec))),
            inc_def="; ".join(sorted(d)), inc_note="; ".join(sorted(n)), inc_comment="; ".join(sorted(c)),
            inc_strict="; ".join(sorted(d | n | c)), strict_n=len(d | n | c),
            inc_product_only="; ".join(sorted(prod - d - n - c)),
            has_tool_comment=bool(TOOLS_RE.search(comment)),
            note_inc_examples=" || ".join(x for x in notes if NOTE_RE.search(x))[:500],
            comment_head=comment[:300], n_notes=len(notes),
        ))

strict = [r for r in rows if r["strict_n"]]
out = dict(records=len(rows), strict_n=len(strict),
           inc_def_n=sum(1 for r in rows if r["inc_def"]), inc_note_n=sum(1 for r in rows if r["inc_note"]),
           inc_comment_n=sum(1 for r in rows if r["inc_comment"]), tool_comment_n=sum(1 for r in rows if r["has_tool_comment"]),
           product_only_n=sum(1 for r in rows if r["inc_product_only"] and not r["strict_n"]),
           bioproject_n=sum(1 for r in rows if r["bioproject"]), pubmed_n=sum(1 for r in rows if r["pubmed"]),
           strict_with_bioproject=sum(1 for r in strict if r["bioproject"]), strict_with_pubmed=sum(1 for r in strict if r["pubmed"]))
cols = list(rows[0].keys())
with (TAB / "metadata_IE.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)

# by BioProject（全部 + 严格）
for tag, subset in (("all", rows), ("strict", strict)):
    proj = collections.defaultdict(list)
    for r in subset:
        proj[r["bioproject"] or "(no BioProject)"].append(r)
    prow = []
    for key, rs in proj.items():
        incs = collections.Counter(t for r in rs for t in r["inc_strict"].split("; ") if t)
        srcs = collections.Counter(r["isolation_source"] for r in rs if r["isolation_source"])
        prow.append(dict(bioproject=key, n_records=len(rs), total_bp=sum(r["length_bp"] for r in rs),
                         n_complete=sum(1 for r in rs if "complete sequence" in r["definition"].lower()),
                         organisms=" | ".join(f"{k[:50]}({v})" for k, v in collections.Counter(r["organism"] for r in rs).most_common(3)),
                         inc_types=" | ".join(f"{k}({v})" for k, v in incs.most_common(8)), n_inc_types=len(incs),
                         isolation_sources=" | ".join(f"{k[:40]}({v})" for k, v in srcs.most_common(6)), n_isolation_sources=len(srcs),
                         geo=" | ".join(f"{k[:30]}({v})" for k, v in collections.Counter(r["geo_loc_name"] for r in rs if r["geo_loc_name"]).most_common(4)),
                         pubmed="; ".join(dict.fromkeys(p for r in rs for p in r["pubmed"].split("; ") if p)),
                         tool_comment=sum(1 for r in rs if r["has_tool_comment"])))
    prow.sort(key=lambda x: (-x["n_records"], x["bioproject"]))
    with (TAB / f"projects_IE_{tag}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(prow[0].keys())); w.writeheader(); w.writerows(prow)
    out[f"{tag}_n_bioprojects"] = len([p for p in prow if p["bioproject"] != "(no BioProject)"])
    out[f"{tag}_bioprojects_ge5"] = sum(1 for p in prow if p["n_records"] >= 5)
    out[f"{tag}_bioprojects_ge5_multi_inc"] = sum(1 for p in prow if p["n_records"] >= 5 and p["n_inc_types"] >= 2)
    out[f"{tag}_bioprojects_ge5_multi_src"] = sum(1 for p in prow if p["n_records"] >= 5 and p["n_isolation_sources"] >= 2)
json.dump(out, open(TAB / "strict_scan_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
print("\n=== 严格口径 inc 类型分布 ===")
for k, v in collections.Counter(t for r in strict for t in r["inc_strict"].split("; ")).most_common(25): print(f"  {v:3d}  {k}")
print("\n=== 严格口径 isolation_source ===")
for k, v in collections.Counter(r["isolation_source"][:45] or "(空)" for r in strict).most_common(20): print(f"  {v:3d}  {k}")
print("\n=== 严格口径 BioProject（前 20）===")
for p in [x for x in prow][:0]: pass
import csv as _c
for p in list(_c.DictReader(open(TAB / "projects_IE_strict.csv", encoding="utf-8-sig")))[:20]:
    print(f"  {p['n_records']:3d} rec  inc={p['n_inc_types']:2d} src={p['n_isolation_sources']:2d} PMID={p['pubmed'] or '-':14s} {p['bioproject']:14s} {p['organisms'][:60]}")
print("\n=== 全部 BioProject（前 15）===")
for p in list(_c.DictReader(open(TAB / "projects_IE_all.csv", encoding="utf-8-sig")))[:15]:
    print(f"  {p['n_records']:3d} rec  inc={p['n_inc_types']:2d} src={p['n_isolation_sources']:2d} PMID={p['pubmed'] or '-':14s} {p['bioproject']:14s} {p['organisms'][:55]}")
print("\n=== note 分型标注示例 ===")
for r in [x for x in rows if x["inc_note"]][:8]: print(f"  [{r['accession']}] {r['inc_note']} <- {r['note_inc_examples'][:150]}")
print("\n=== COMMENT 含工具名的示例 ===")
for r in [x for x in rows if x["has_tool_comment"]][:5]: print(f"  [{r['accession']}] {r['comment_head'][:220]}")

"""Z02-GBK-IE 解析：GenBank flat file -> 记录级元数据、按 BioProject 分组、与 Z01 查重。
用法: python -I parse_gbk.py <Z02_batch_dir> <Z01_metadata_E.csv>
"""
import collections, csv, hashlib, json, re, statistics, sys
from pathlib import Path

B = Path(sys.argv[1]); Z01 = Path(sys.argv[2])
RAW = B / "00_raw_original" / "Z02-GBK-IE" / "NCBI"
TAB = B / "02_tables"; TAB.mkdir(exist_ok=True)

INC_RE = re.compile(r"\bInc[- ]?([A-Z]{1,3}\d{0,2}(?:/[A-Z]{1,3})?(?:\s*\([^)\s]{1,12}\))?)")
MOB_RE = re.compile(r"\bMOB(?:-SUITE)?\s*([A-Z]{1,2})\b", re.I)


def parse_gb(path):
    rec, feat, qual, in_feat, in_comment, in_ref = None, None, None, False, False, False
    recs = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("LOCUS"):
            rec = dict(locus=line, quals=collections.defaultdict(list), features=[], pubmed=[], comments=[], refs=[], definition=[], source=[], in_origin=False)
            recs.append(rec); in_feat = in_comment = False; feat = qual = None
            continue
        if rec is None:
            continue
        if line.startswith("        1 ") or (line.startswith("ORIGIN")):
            in_origin = True; in_feat = in_comment = False; continue
        if line.startswith("//"):
            rec = None; continue
        if line.startswith("DEFINITION"):
            in_origin = False; rec["definition"].append(line[12:].strip()); continue
        if line[:11].strip() == "" and rec["definition"] and not in_feat and not in_comment and not in_origin and line.startswith("            ") and not rec.get("_def_done"):
            rec["definition"].append(line[12:].strip()); continue
        if line.startswith("ACCESSION"):
            rec["_def_done"] = True; rec["accession"] = line[12:].strip(); continue
        if line.startswith("VERSION"):
            rec["version"] = line[12:].split()[0]; continue
        if line.startswith("SOURCE"):
            rec["source"].append(line[12:].strip()); continue
        if line.startswith("  ORGANISM"):
            rec["organism"] = line[12:].strip(); rec["_in_org"] = True; continue
        if rec.get("_in_org") and line.startswith("            "):
            rec["source"].append(line[12:].strip()); continue
        if line.startswith("REFERENCE"):
            rec["_in_org"] = False; in_ref = True; rec["refs"].append(line[12:].strip()); continue
        if in_ref and line.startswith("  PUBMED"):
            rec["pubmed"].append(line[12:].strip()); continue
        if line.startswith("COMMENT"):
            in_ref = False; in_comment = True; rec["comments"].append(line[12:].strip()); continue
        if in_comment and line.startswith("            "):
            rec["comments"].append(line[12:].strip()); continue
        if line.startswith("FEATURES"):
            in_comment = False; in_feat = True; continue
        if in_feat:
            if line.startswith("     ") and not line.startswith("                     ") and line.strip():
                feat = line[5:21].strip(); rec["features"].append(feat); qual = None
                continue
            if line.startswith("                     ") and line.strip():
                body = line[21:]
                if body.startswith("/"):
                    qual = body[1:]
                    rec["quals"][feat].append(qual)
                elif qual is not None:
                    rec["quals"][feat][-1] = rec["quals"][feat][-1] + " " + body.strip()
    return recs


def qval(quals, feat, key):
    out = []
    for f, lst in quals.items():
        for q in lst:
            k, _, v = q.partition("=")
            if k.strip() == key:
                v = v.strip()
                if v.startswith('"') and v.endswith('"'):
                    v = v[1:-1]
                out.append(v)
    return out


def first(quals, key):
    v = qval(quals, None, key)
    return v[0] if v else ""


rows = []
for p in sorted(RAW.glob("gb_chunk*.gb")):
    for r in parse_gb(p):
        quals = r["quals"]
        m = re.search(r"(\d+) bp\s+(DNA|RNA)\s+(\w+)\s+(\w{3})\s+(\d{2}-\w{3}-\d{4})", r["locus"])
        allq = " | ".join(q for lst in quals.values() for q in lst)
        inc = sorted(set(INC_RE.findall(allq)), key=lambda s: (len(s), s))
        inc_full = sorted(set(m.group(0) for m in INC_RE.finditer(allq)))
        mob = sorted(set(x.upper() for x in MOB_RE.findall(allq)))
        ev = [q for lst in quals.values() for q in lst if INC_RE.search(q) or re.search(r"replicon|relaxase|incompatib|MOB-?SUITE|PlasmidFinder", q, re.I)]
        bp = [v.split(":")[1] for v in qval(quals, None, "db_xref") if v.startswith("BioProject:")]
        bs = [v.split(":")[1] for v in qval(quals, None, "db_xref") if v.startswith("BioSample:")]
        rows.append(dict(
            accession=r.get("version", ""), length_bp=int(m.group(1)) if m else "", topology=m.group(3) if m else "",
            division=m.group(4) if m else "", release_date=m.group(5) if m else "",
            definition=" ".join(r["definition"]), organism=r.get("organism", ""),
            plasmid="; ".join(dict.fromkeys(qval(quals, None, "plasmid"))) or first(quals, "plasmid"),
            isolate="; ".join(dict.fromkeys(qval(quals, None, "isolate"))),
            strain="; ".join(dict.fromkeys(qval(quals, None, "strain"))),
            isolation_source="; ".join(dict.fromkeys(qval(quals, None, "isolation_source"))),
            geo_loc_name="; ".join(dict.fromkeys(qval(quals, None, "geo_loc_name"))),
            host="; ".join(dict.fromkeys(qval(quals, None, "host"))),
            collection_date="; ".join(dict.fromkeys(qval(quals, None, "collection_date"))),
            environmental_sample_flag=int(any(k.strip() == "environmental_sample" for lst in quals.values() for q in lst for k in [q.partition("=")[0]])),
            bioproject="; ".join(dict.fromkeys(bp)), biosample="; ".join(dict.fromkeys(bs)),
            pubmed="; ".join(dict.fromkeys(r["pubmed"])),
            inc_types="; ".join(inc_full), inc_count=len(inc_full), mob_types="; ".join(mob),
            inc_evidence=" || ".join(ev)[:600], n_features=len(r["features"]),
            journal="; ".join(x for x in r["refs"] if x)[:200],
            comment=" ".join(r["comments"])[:300],
        ))

# FASTA side
fa = {}
hdr = None
for p in sorted(RAW.glob("fasta_chunk*.fasta")):
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(">"):
            hdr = line[1:].split()[0]; fa[hdr] = [line[1:], hashlib.md5(), 0]
        elif hdr:
            s = line.strip(); fa[hdr][1].update(s.encode()); fa[hdr][2] += len(s)
acc = {r["accession"] for r in rows}
md5g = collections.defaultdict(list)
for k, v in fa.items():
    md5g[v[1].hexdigest()].append(k)
dups = {k: v[0] for v in md5g.values() if len(v) > 1 for k in v[1:]}

val = dict(records_gb=len(rows), records_fasta=len(fa), records_esearch_union=525,
           records_matched=len(acc & set(fa)), gb_only=sorted(acc - set(fa)), fasta_only=sorted(set(fa) - acc),
           problems=[], duplicate_sequence_md5_groups=sum(1 for v in md5g.values() if len(v) > 1),
           duplicate_records=len(dups), total_bases=sum(v[2] for v in fa.values()),
           with_inc_annotation=sum(1 for r in rows if r["inc_count"]), with_bioproject=sum(1 for r in rows if r["bioproject"]),
           with_pubmed=sum(1 for r in rows if r["pubmed"]), with_isolation_source=sum(1 for r in rows if r["isolation_source"]),
           with_geo=sum(1 for r in rows if r["geo_loc_name"]), min_bp=min(r["length_bp"] for r in rows),
           max_bp=max(r["length_bp"] for r in rows), le_10kb=sum(1 for r in rows if r["length_bp"] <= 10000))
if val["records_matched"] != 525: val["problems"].append("record count mismatch gb/fasta/esearch")

cols = list(rows[0].keys())
with (TAB / "metadata_IE.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
with (TAB / "duplicates_IE.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(["duplicate_accession", "kept_accession", "seq_md5"])
    for k, v in sorted(dups.items()): w.writerow([k, v, fa[k][1].hexdigest()])

# Z01 overlap
z01acc = set()
try:
    for r in csv.DictReader(Z01.open(encoding="utf-8-sig")): z01acc.add(r["accession"])
except Exception as e:
    z01acc = None
overlap = sorted(acc & z01acc) if z01acc is not None else None
with (TAB / "overlap_Z01.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(["accession", "in_Z02", "in_Z01-NCBIP-E"])
    for a in (overlap or []): w.writerow([a, 1, 1])
val["z01_overlap"] = len(overlap) if overlap is not None else "Z01 metadata unavailable"

# by BioProject
proj = collections.defaultdict(list)
for r in rows:
    key = r["bioproject"] or "(no BioProject)"
    proj[key].append(r)
prow = []
for key, rs in proj.items():
    incs = collections.Counter(t for r in rs for t in r["inc_types"].split("; ") if t)
    srcs = collections.Counter(r["isolation_source"] for r in rs if r["isolation_source"])
    prow.append(dict(bioproject=key, n_records=len(rs), n_unique_seq=len({fa[r["accession"]][1].hexdigest() for r in rs if r["accession"] in fa}),
                     total_bp=sum(r["length_bp"] for r in rs), median_bp=int(statistics.median(r["length_bp"] for r in rs)),
                     n_complete=sum(1 for r in rs if "complete sequence" in r["definition"].lower()),
                     organisms=" | ".join(f"{k[:60]}({v})" for k, v in collections.Counter(r["organism"] for r in rs).most_common(3)),
                     inc_types=" | ".join(f"{k}({v})" for k, v in incs.most_common(8)), n_inc_types=len(incs),
                     isolation_sources=" | ".join(f"{k[:50]}({v})" for k, v in srcs.most_common(6)), n_isolation_sources=len(srcs),
                     geo=" | ".join(f"{k[:40]}({v})" for k, v in collections.Counter(r["geo_loc_name"] for r in rs if r["geo_loc_name"]).most_common(5)),
                     pubmed="; ".join(dict.fromkeys(p for r in rs for p in r["pubmed"].split("; ") if p)),
                     divisions="; ".join(dict.fromkeys(r["division"] for r in rs)),
                     dates=f"{min(r['release_date'] for r in rs)}..{max(r['release_date'] for r in rs)}"))
prow.sort(key=lambda x: (-x["n_records"], x["bioproject"]))
with (TAB / "projects_IE.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(prow[0].keys())); w.writeheader(); w.writerows(prow)
val["n_bioprojects"] = len([p for p in prow if p["bioproject"] != "(no BioProject)"])
val["bioprojects_ge5"] = sum(1 for p in prow if p["n_records"] >= 5)
val["bioprojects_ge5_multi_inc"] = sum(1 for p in prow if p["n_records"] >= 5 and p["n_inc_types"] >= 2)
json.dump(val, open(TAB / "validation_IE.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(val, ensure_ascii=False, indent=1))
print("\n=== BioProject 分组（前 25）===")
for p in prow[:25]:
    print(f"{p['n_records']:3d} rec  {p['bioproject']:14s} inc={p['n_inc_types']:2d} src={p['n_isolation_sources']:2d} PMID={p['pubmed'] or '-':12s} {p['organisms'][:70]}")

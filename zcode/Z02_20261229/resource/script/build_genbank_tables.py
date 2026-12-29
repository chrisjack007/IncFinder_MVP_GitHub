"""Z02 GenBank 线成果表：严格分型记录逐条表 + 按真实 BioProject 的候选表。
用法: python -I build_genbank_tables.py <Z02_batch_dir>
"""
import csv, json, re, sys
from pathlib import Path

B = Path(sys.argv[1]); TAB = B / "02_tables"
orig = json.load(open(TAB / "strict_records_origin.json", encoding="utf-8"))
summ = json.load(open(TAB / "esummary_dates.json", encoding="utf-8"))
meta = {r["accession"]: r for r in csv.DictReader(open(TAB / "metadata_IE.csv", encoding="utf-8-sig"))}


def created(a):
    a = a.split(".")[0]
    for k in (a, "NZ_" + a, a.replace("NZ_", "")):
        if k in summ and summ[k].get("createdate"):
            return summ[k]["createdate"]
    return "?"


# IncFinder 21 类标签映射：把作者写法归到 IncFinder 类别（括号亚型归父类）
MAP = {"IncFII": "IncFII", "IncFIB": "IncFIB", "IncFIA": "IncFIA", "IncFIC": "IncFIC", "IncX3": "IncX3", "IncX1": "IncX1",
       "IncN": "IncN", "IncHI2": "IncHI2", "IncHI1": "IncHI1", "IncI": "IncI", "IncP": "IncP", "IncK": "IncK", "IncQ": "IncQ",
       "IncL": "IncL", "IncR": "IncR", "IncU": "IncU", "IncY": "IncY", "IncC": "IncC", "Inc18": "Inc18", "IncX_other": "IncX_other"}


def to_incfinder(inc_types):
    out = []
    for t in inc_types.split("; "):
        if not t:
            continue
        base = re.match(r"(Inc[A-Z]{1,3}\d{0,2})", t)
        if not base:
            continue
        b = base.group(1)
        if b in MAP:
            out.append(MAP[b])
        elif re.match(r"IncX(?!1|3)", b):
            out.append("IncX_other")
        else:
            out.append("Inc_other")
    return ";".join(sorted(set(out)))


rows = []
for k, v in orig.items():
    acc = v["orig"] or k
    m = meta.get(k, {})
    rows.append({
        "Z02记录ID": f"Z02-GBK-{k.split('.')[0]}", "GenBank原始accession": acc, "RefSeq副本accession": k if k != acc else "",
        "首次公开日期": created(acc), "长度bp": v["bp"], "序列状态": "complete" if "complete sequence" in v["definition"].lower() else ("WGS contig/draft" if "map unlocalized" in v["definition"].lower() or "contig" in v["definition"].lower() else "other"),
        "宿主organism": v["org"], "plasmid名": v["plasmid"], "isolation_source": v["iso"], "geo_loc_name": v["geo"], "collection_date": v["date"],
        "真实BioProject": v.get("orig_bioproject") or "", "BioSample": v.get("orig_biosample") or m.get("biosample", ""),
        "作者原分型_DEFINITION": ";".join(sorted(set(re.findall(r"Inc[A-Z]{1,3}\d{0,2}(?:\([^)\s]{1,12}\))?", v["definition"])))),
        "作者原分型_全部字段": v["inc"], "映射到IncFinder21类": to_incfinder(v["inc"]),
        "分型标注位置": ";".join(x for x, f in (("DEFINITION", m.get("inc_def")), ("COMMENT", m.get("inc_comment"))) if f),
        "分型工具推断": "PlasmidFinder（按 DEFINITION 中带括号亚型的 replicon 命名格式推断）" if re.search(r"\([^)]+\)", v["inc"]) else "未知（DEFINITION 只写 Inc 父类名）",
        "提交者": v.get("orig_submitter") or v.get("submitter", ""), "提交日期": v.get("orig_submitted") or v.get("submitted", ""),
        "关联PMID": v.get("orig_pubmed", ""), "DEFINITION": v["definition"][:200],
        "独立性依据": "首次公开 ≥2025，晚于训练集截止（2024）" if created(acc)[:4] >= "2025" else "首次公开 ≤2024，可能在训练集，剔除",
        "备注": "",
    })
rows.sort(key=lambda r: (r["真实BioProject"] or "zzz", r["GenBank原始accession"]))
with open(TAB / "genbank_strict_96.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

# 项目候选表
groups = json.load(open(TAB / "strict_by_origin_bioproject.json", encoding="utf-8"))
inc_finder_types = set(MAP.values()) | {"Inc_other"}
cand = []
for g in groups:
    bp = g["bioproject"]
    accs = g["accessions"]
    complete = sum(1 for r in rows if (r["真实BioProject"] == bp or (bp.startswith("(") and not r["真实BioProject"])) and r["序列状态"] == "complete")
    mapped = set()
    for r in rows:
        if (r["真实BioProject"] == bp or (bp.startswith("(") and not r["真实BioProject"])):
            mapped |= set(r["映射到IncFinder21类"].split(";"))
    mapped.discard("")
    srcs = {k: v for k, v in g["isolation"].items()}
    env_srcs = {k: v for k, v in srcs.items() if re.search(r"wastewater|sewage|sludge|soil|water|river|lake|sediment", k, re.I)}
    n_env = sum(env_srcs.values())
    if bp.startswith("("):
        grade, reason = "散装单菌株提交（64 条无 BioProject，提交者各异），不构成调查组；其中 complete 的可单独作为带标签的独立质粒证据", ""
        title, ident = "", ""
    elif bp == "PRJNA1150219":
        grade, reason = "A 级候选：同团队同城市两生境对照之一（医院原污水）", "Zagui 等 2026 IJAA（DOI 10.1016/j.ijantimicag.2026.107914）"
        title = "K. pneumoniae GKPN0133 from raw hospital wastewater"
    elif bp == "PRJNA1150201":
        grade, reason = "A 级候选：同团队同城市两生境对照之二（污水处理厂）", "Zagui 等 2026 IJAA（DOI 10.1016/j.ijantimicag.2026.107914）"
        title = "K. pneumoniae GKPN0132 from wastewater treatment plant"
    elif bp == "PRJNA1283607":
        grade, reason = "A 级候选：长读 11 质粒全闭合，4 个带类型（含 IncP6，关键词初筛漏掉）", "论文待核"
        title = "K. ornithinolytica RO18432_P6 from urban sewage, 2018-11, China CDC"
    elif bp == "PRJNA1289657":
        grade, reason = "B 级候选：APHA UK E. coli，来源字段空，质粒为 WGS contig", "论文待核"
        title = "E. coli LREC4557 等，UK, 2017-2020"
    elif bp == "PRJNA273513":
        grade, reason = "不适用：E. coli O157 粪便 2002-2003，单一宿主来源，2017 提交后重注释", ""
        title = "E. coli O157:H7 from feces, Canada"
    else:
        grade, reason = "C 级：单条记录", "论文待核"
        title = ""
    cand.append({
        "候选编号": "Z02-C" + re.sub(r"\D", "", bp)[-3:].rjust(3, "0") if bp.startswith("PRJ") else "Z02-C000",
        "真实BioProject": bp, "项目标题": title, "记录数": g["n_records"], "complete序列数": complete, "总长bp": g["total_bp"],
        "作者分型数（写法）": g["n_inc_types"], "映射IncFinder类别数": len(mapped), "映射IncFinder类别": ";".join(sorted(mapped)),
        "覆盖IncFinder21类": f"{len([x for x in mapped if x in MAP.values()])}/21",
        "来源分布": "; ".join(f"{k}({v})" for k, v in srcs.items()), "环境来源记录数": n_env,
        "地点": ";".join(g["geo"][:5]), "采样日期": ";".join(g["dates"][:5]), "宿主": ";".join(g["hosts"][:4]),
        "首次公开": ";".join(sorted(set(created(a)[:10] for a in accs))), "关联论文": ident if not bp.startswith("(") else "",
        "分级与理由": grade + (("；" + reason) if reason else ""),
        "accessions": ",".join(accs),
    })
cand.sort(key=lambda c: (c["分级与理由"][:1], -c["记录数"]))
with open(TAB / "genbank_project_candidates.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cand[0].keys())); w.writeheader(); w.writerows(cand)
print(f"strict rows: {len(rows)} | 首次公开≥2025: {sum(1 for r in rows if r['独立性依据'].startswith('首次公开 ≥2025'))} | complete: {sum(1 for r in rows if r['序列状态']=='complete')} | WGS contig: {sum(1 for r in rows if r['序列状态'].startswith('WGS'))}")
print("映射到 IncFinder 21 类的类别:", sorted(set(x for r in rows for x in r['映射到IncFinder21类'].split(';') if x)))
for c in cand: print(f"  {c['分级与理由'][:1]}  {c['真实BioProject']:18s} n={c['记录数']:2d} complete={c['complete序列数']:2d} inc={c['作者分型数（写法）']:2d}→{c['映射IncFinder类别数']:2d} env={c['环境来源记录数']:2d} | {c['项目标题'][:60]}")

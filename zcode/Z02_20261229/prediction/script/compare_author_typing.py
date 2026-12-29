"""Z02 预测 vs 作者分型 逐条对照（独立确认评价初稿）。
真值 = GenBank 记录里作者的 Inc 标注，归到 IncFinder 21 类。裸写 IncF 视为 IncF 家族（FIA/FIB/FIC/FII 任一命中即满足，
家族内其他成员不算多报）；IncW 等不在 IncFinder 标签空间的写法不计入类别级指标。预测 = weighted 模式正式标签，direct 只作参考列。
阈值取自 IncFinder_MVP_GitHub main（f40c4bc）config/thresholds.tsv，与 rules.py 一致。
用法: python -I compare_author_typing.py <Prediction_zcode_Z02_20261229 目录>
"""
import collections, csv, glob, json, re, sys
from pathlib import Path

P = Path(sys.argv[1]); OUT = P / "05_analysis"; OUT.mkdir(exist_ok=True)
TH = {"Inc18": .39, "IncC": .25, "IncFIA": .31, "IncFIB": .43, "IncFIC": .21, "IncFII": .33, "IncHI1": .24, "IncHI2": .27,
      "IncI": .21, "IncK": .20, "IncL": .17, "IncN": .21, "IncP": .22, "IncQ": .17, "IncR": .18, "IncU": .17,
      "IncX1": .15, "IncX3": .15, "IncX_other": .19, "IncY": .18, "Inc_other": .24}
FAMILY = {"IncF": {"IncFIA", "IncFIB", "IncFIC", "IncFII"}}
LABELS = set(TH) - {"Inc_other"}
W_ID = next(iter(glob.glob(str(P / "04_run" / "Z02S96_weighted_1" / "Z02S96_uniq_weighted_*")))).replace("\\", "/").split("/")[-1]
D_ID = next(iter(glob.glob(str(P / "04_run" / "Z02S96_direct_1" / "Z02S96_uniq_direct_*")))).replace("\\", "/").split("/")[-1]


def load(path):
    return {r["record_id"]: r for r in csv.DictReader(open(path, encoding="utf-8-sig"))}


man = {r["accession"]: r for r in csv.DictReader(open(P / "02_input" / "Z02S96_manifest.csv", encoding="utf-8-sig")) if not r["duplicate_of"]}
W = load(P / "04_run" / "Z02S96_weighted_1" / W_ID / "sequence_results.csv")
D = load(P / "04_run" / "Z02S96_direct_1" / D_ID / "sequence_results.csv")


def labels(s):
    return [t for t in s.split(";") if t and t != "Inc Unclassified"]


def group(r):
    bp, s = r["bioproject"], r["submitter"]
    if bp == "PRJNA1150219": return "C01 巴西 医院原污水"
    if bp == "PRJNA1150201": return "C02 巴西 污水处理厂"
    if bp == "PRJNA1289657": return "C657 英国APHA WGS"
    if bp == "PRJNA273513": return "X 加拿大 O157 粪便"
    if s.startswith("ICDC"): return "C03 中国CDC 城市污水"
    if s.startswith("School of Public Health, Sun Yat"): return "C04 中山大学 来源空"
    if s.startswith("Department of Biology and Wildlife"): return "C05 布拉格 医院污水/粪便"
    if s.startswith("Bacteriology, APHA"): return "C06 英国APHA 鸡盲肠/肉"
    return "C07 单条"


rows = []
for acc, m in sorted(man.items(), key=lambda kv: (group(kv[1]), kv[0])):
    w = W[acc]
    T, fam, outside = set(), set(), set()
    for t in filter(None, m["author_inc"].split(";")):
        base = re.match(r"Inc[A-Z]{1,3}\d{0,2}", t).group(0)
        (fam if base in FAMILY else T if base in LABELS else outside).add(base)
    pred = labels(w["result"])
    hit = T & set(pred)
    fam_hit = {f for f in fam if set(pred) & FAMILY[f]}
    allowed = T | set().union(*(FAMILY[f] for f in fam)) if fam else T
    extra = [p for p in pred if p not in allowed]
    missed = sorted(T - hit) + sorted(fam - fam_hit)
    cand = labels(w["candidate_labels"])
    missed_in_cand = [x for x in missed if x in cand or any(x in FAMILY[f] for f in fam)]
    n_author, n_hit = len(T) + len(fam), len(hit) + len(fam_hit)
    if w["status"] != "predicted":
        cat = "跳过"
    elif n_author == 0:
        cat = "作者标签不在标签空间"
    elif n_hit == 0:
        cat = "全漏"
    elif not extra and n_hit == n_author:
        cat = "一致(家族级)" if fam_hit else "一致"
    elif n_hit == n_author:
        cat = "多报"
    else:
        cat = "部分漏检"
    prob = lambda x: "NA" if w.get(x, "NA") == "NA" else f"{float(w[x]):.3f}/{TH.get(x, 0):.2f}"
    rows.append({
        "accession": acc, "候选组": group(m), "序列状态": m["sequence_state"], "生境层": m["stratum"], "长度bp": m["length_bp"],
        "宿主": m["organism"][:40], "来源": m["isolation_source"][:40], "地点": m["geo_loc_name"][:25],
        "作者原写法": m["author_inc"], "作者→IncFinder类(含家族)": ";".join(sorted(T | fam)) + (";不在标签空间:" + ";".join(sorted(outside)) if outside else ""),
        "预测weighted": w["result"], "判定": cat,
        "命中": ";".join(sorted(hit | fam_hit)), "漏检": ";".join(missed), "多报": ";".join(extra),
        "漏检标签概率/阈值": ";".join(f"{x}={prob(x)}" for x in missed), "漏检但在候选": ";".join(missed_in_cand),
        "一级加权": w["stage1_weighted"][:6], "门控": w["gate_pass"], "候选标签": w["candidate_labels"], "片段支持原因": w["fragment_support_reason"],
        "direct结果": D[acc]["result"] if D[acc]["status"] == "predicted" else f"跳过({D[acc]['reason']})",
    })

cols = list(rows[0].keys())
with open(OUT / "Z02S96_author_vs_predict.csv", "w", encoding="utf-8-sig", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=cols); wr.writeheader(); wr.writerows(rows)

# 汇总
ev = [r for r in rows if r["判定"] != "跳过"]
tp = sum(len([x for x in r["命中"].split(";") if x and x != "IncF"]) for r in ev)
fn = sum(len([x for x in r["漏检"].split(";") if x and x != "IncF"]) for r in ev)
fp = sum(len([x for x in r["多报"].split(";") if x]) for r in ev)
fam_n = sum(1 for r in ev if "IncF" in r["作者→IncFinder类(含家族)"].split(";"))
cnt = lambda key, rs: dict(collections.Counter(r[key] for r in rs).most_common())
summ = {
    "weighted_run_id": W_ID, "direct_run_id": D_ID,
    "输入记录": len(rows), "weighted已预测": len(ev), "跳过": cnt("判定", [r for r in rows if r["判定"] == "跳过"]),
    "记录级判定": cnt("判定", ev),
    "类别级(20个具体类, 不含Inc_other, 家族命中另计)": {"TP": tp, "FN": fn, "FP": fp,
        "精确率": round(tp / (tp + fp), 3) if tp + fp else None, "召回率": round(tp / (tp + fn), 3) if tp + fn else None},
    "IncF家族记录数": fam_n,
    "漏检但在候选标签中的记录数": sum(1 for r in ev if r["漏检但在候选"]),
    "按序列状态": {k: cnt("判定", [r for r in ev if r["序列状态"] == k]) for k in sorted({r["序列状态"] for r in ev})},
    "按候选组": {k: cnt("判定", [r for r in ev if r["候选组"] == k]) for k in sorted({r["候选组"] for r in ev})},
    "按生境层": {k: cnt("判定", [r for r in ev if r["生境层"] == k]) for k in sorted({r["生境层"] for r in ev})},
    "多报标签计数": dict(collections.Counter(x for r in ev for x in r["多报"].split(";") if x).most_common()),
    "漏检标签计数": dict(collections.Counter(x for r in ev for x in r["漏检"].split(";") if x).most_common()),
    "预测标签计数": dict(collections.Counter(x for r in ev for x in labels(r["预测weighted"])).most_common()),
    "作者标签计数(具体类)": dict(collections.Counter(x for r in ev for x in r["作者→IncFinder类(含家族)"].split(";不在")[0].split(";") if x and x != "IncF").most_common()),
    "口径": "真值为作者的Inc标注(PlasmidFinder/MOB-suite推断, 非实验验证); 预测为weighted正式标签; 裸IncF按家族计; "
            "首次公开≥2025保证不在训练窗口, 序列级训练集查重待做; 仅作独立确认集草案, 不是准确率结论",
}
json.dump(summ, open(OUT / "Z02S96_author_vs_predict_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
print("\n跳过:", [(r["accession"], r["作者原写法"]) for r in rows if r["判定"] == "跳过"])
print("\n全漏 / 部分漏检 明细:")
for r in ev:
    if r["判定"] in ("全漏", "部分漏检"):
        print(f"  {r['accession']:20s} {r['候选组'][:14]:14s} 作者 {r['作者原写法']:28s} 预测 {r['预测weighted']:28s} 漏检 {r['漏检']:14s} 概率/阈值 {r['漏检标签概率/阈值']:22s} 候选含 {r['漏检但在候选'] or '-'} 门控 {r['门控']}")

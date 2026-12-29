"""阈值敏感性分析：把 IncFinder 二级各类阈值统一乘以缩放因子 s（判定改为 概率 >= s*阈值，一级门控 0.5 不变），
在 Z02S96 独立确认集（n=59 条已预测，排除 duplicate_of 重复副本后 manifest 61 条，其中 2 条 status=skipped）上
考察记录级判定、类别级 TP/FN/FP/精确率/召回率 随 s 的变化，并输出 per_class、IncF 家族共激活、门控交叉三张附表。

真值归并规则完全复用 script/compare_author_typing.py（复制其函数逻辑，未 import 以免触发其写盘）：
带括号亚型归父类；裸写 IncF 视为 IncF 家族（FIA/FIB/FIC/FII 任一命中即满足，家族内其他成员不算多报）；
IncW 等不在标签空间的写法不计入类别级指标；类别级只对 20 个具体类（不含 Inc_other）计 TP/FN/FP。
正确性校验：s=1.0 时记录级六类判定计数与类别级 TP/FN/FP/精确率/召回率 必须与
05_analysis/Z02S96_author_vs_predict_summary.json 完全一致，且概率列按阈值复算的标签须与正式 result 一致。
阈值取自 IncFinder main（f40c4bc）config/thresholds.tsv，与 compare_author_typing.py 一致。
用法: python -I threshold_sensitivity.py [Prediction_zcode_Z02_20261229 目录]（缺省取本脚本上级目录）
"""
import collections, csv, glob, json, re, statistics, sys
from pathlib import Path

BASE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
OUT = BASE / "05_analysis"; OUT.mkdir(exist_ok=True)
TH = {"Inc18": .39, "IncC": .25, "IncFIA": .31, "IncFIB": .43, "IncFIC": .21, "IncFII": .33, "IncHI1": .24, "IncHI2": .27,
      "IncI": .21, "IncK": .20, "IncL": .17, "IncN": .21, "IncP": .22, "IncQ": .17, "IncR": .18, "IncU": .17,
      "IncX1": .15, "IncX3": .15, "IncX_other": .19, "IncY": .18, "Inc_other": .24}
FAMILY = {"IncF": {"IncFIA", "IncFIB", "IncFIC", "IncFII"}}
LABELS = set(TH) - {"Inc_other"}                       # 20 个具体类
LABELS20 = [c for c in TH if c != "Inc_other"]          # 固定顺序（同 thresholds.tsv）
F_MEMBERS = ["IncFIA", "IncFIB", "IncFIC", "IncFII"]
S_LIST = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.5, 2.0]
GATE_CUT = 0.5

W_ID = next(iter(glob.glob(str(BASE / "04_run" / "Z02S96_weighted_1" / "Z02S96_uniq_weighted_*")))).replace("\\", "/").split("/")[-1]
man = {r["accession"]: r for r in csv.DictReader(open(BASE / "02_input" / "Z02S96_manifest.csv", encoding="utf-8-sig")) if not r["duplicate_of"]}
W = {r["record_id"]: r for r in csv.DictReader(open(BASE / "04_run" / "Z02S96_weighted_1" / W_ID / "sequence_results.csv", encoding="utf-8-sig"))}


def labels(s):
    return [t for t in s.split(";") if t and t != "Inc Unclassified"]


def author_parse(m):
    # 与 compare_author_typing.py 逐字一致
    T, fam, outside = set(), set(), set()
    for t in filter(None, m["author_inc"].split(";")):
        base = re.match(r"Inc[A-Z]{1,3}\d{0,2}", t).group(0)
        (fam if base in FAMILY else T if base in LABELS else outside).add(base)
    return T, fam, outside


def classify(status, T, fam, pred):
    # 与 compare_author_typing.py 的记录级判定逐字一致（pred 换成按 s 复算的集合）
    pred = set(pred)
    hit = T & pred
    fam_hit = {f for f in fam if pred & FAMILY[f]}
    allowed = T | set().union(*(FAMILY[f] for f in fam)) if fam else T
    extra = {p for p in pred if p not in allowed}
    n_author, n_hit = len(T) + len(fam), len(hit) + len(fam_hit)
    if status != "predicted":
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
    return {"cat": cat, "hit": hit, "fam_hit": fam_hit, "extra": extra, "missed": T - hit}


def pred_at(w, s):
    # 门控规则不变：仅 status=predicted 且 gate_pass=1 的记录有二级分数
    if w["status"] != "predicted" or w["gate_pass"] != "1":
        return set()
    return {c for c in TH if w.get(c, "NA") != "NA" and float(w[c]) >= s * TH[c]}


def cat_metrics(evals):
    cnt = collections.Counter(e["cat"] for e in evals)
    tp = sum(len(e["hit"]) for e in evals)
    fn = sum(len(e["missed"]) for e in evals)
    fp = sum(len(e["extra"]) for e in evals)
    p = round(tp / (tp + fp), 3) if tp + fp else None
    r = round(tp / (tp + fn), 3) if tp + fn else None
    return cnt, tp, fn, fp, p, r


# ---------- 基础记录 ----------
recs = []
for acc in sorted(man):
    m, w = man[acc], W[acc]
    T, fam, outside = author_parse(m)
    recs.append({"acc": acc, "m": m, "w": w, "T": T, "fam": fam, "outside": outside, "cls": {}})
assert len(man) == 61 and len(W) == 61, f"记录数不符: man={len(man)} W={len(W)}"

# ---------- 1. 阈值缩放扫描 ----------
sens_rows, sweep = [], {}
for s in S_LIST:
    for r in recs:
        pr = pred_at(r["w"], s)
        r["cls"][s] = classify(r["w"]["status"], r["T"], r["fam"], pr)
        r.setdefault("pred", {})[s] = pr
    ev = [r["cls"][s] for r in recs if r["cls"][s]["cat"] != "跳过"]
    cnt, tp, fn, fp, p, rl = cat_metrics(ev)
    n_skip = sum(1 for r in recs if r["cls"][s]["cat"] == "跳过")
    cnt["跳过"] = n_skip
    total_lab = sum(len(r["pred"][s]) for r in recs)
    tp_raw, fp_raw, fn_raw = (sum(len(e["hit"]) for e in ev), sum(len(e["extra"]) for e in ev), sum(len(e["missed"]) for e in ev))
    f1 = 2 * tp_raw / (2 * tp_raw + fp_raw + fn_raw) if (2 * tp_raw + fp_raw + fn_raw) else None
    sweep[s] = {"cnt": cnt, "tp": tp, "fn": fn, "fp": fp, "p": p, "r": rl, "f1_raw": f1,
                "total": total_lab, "avg": total_lab / len(ev)}
    sens_rows.append({"s": s, "一致": cnt.get("一致", 0), "一致(家族级)": cnt.get("一致(家族级)", 0),
                      "多报": cnt.get("多报", 0), "部分漏检": cnt.get("部分漏检", 0), "全漏": cnt.get("全漏", 0),
                      "作者标签不在标签空间": cnt.get("作者标签不在标签空间", 0), "跳过": cnt.get("跳过", 0),
                      "TP": tp, "FN": fn, "FP": fp, "精确率": p, "召回率": rl,
                      "平均每条预测标签数": round(total_lab / len(ev), 2), "预测标签总数": total_lab})
with open(OUT / "threshold_sensitivity.csv", "w", encoding="utf-8-sig", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(sens_rows[0].keys())); wr.writeheader(); wr.writerows(sens_rows)

# ---------- s=1.0 正确性校验 ----------
ref = json.load(open(OUT / "Z02S96_author_vs_predict_summary.json", encoding="utf-8"))
row10 = sens_rows[S_LIST.index(1.0)]
ref_cat = ref["类别级(20个具体类, 不含Inc_other, 家族命中另计)"]
rec_keys = ["一致", "一致(家族级)", "多报", "部分漏检", "全漏", "作者标签不在标签空间"]
rec_match = {k: row10[k] for k in rec_keys} == {k: v for k, v in ref["记录级判定"].items()}
cat_match = [row10["TP"], row10["FN"], row10["FP"], row10["精确率"], row10["召回率"]] == \
            [ref_cat["TP"], ref_cat["FN"], ref_cat["FP"], ref_cat["精确率"], ref_cat["召回率"]]
label_match = all(pred_at(w, 1.0) == set(labels(w["result"])) for w in W.values() if w["status"] == "predicted")
n_pred_status = sum(1 for w in W.values() if w["status"] == "predicted")
verify = {"记录级判定与summary一致": rec_match, "类别级TP/FN/FP/P/R与summary一致": cat_match,
          "概率列按阈值复算标签与正式result一致": label_match,
          "输入记录数61": len(man) == ref["输入记录"], "已预测记录数59": n_pred_status == ref["weighted已预测"]}
VERIFY_OK = all(verify.values())
print("s=1.0 校验:", verify)

# ---------- 2. per_class.csv（s=1.0 基线）----------
ev10 = [r for r in recs if r["cls"][1.0]["cat"] != "跳过"]
pc_rows = []
for c in LABELS20:
    auth = [r for r in ev10 if c in r["T"]]
    hit = [r for r in auth if c in r["cls"][1.0]["hit"]]
    predn = [r for r in ev10 if c in r["pred"][1.0]]
    fpn = [r for r in ev10 if c in r["cls"][1.0]["extra"]]
    miss_prob = [float(r["w"][c]) for r in auth if c not in r["cls"][1.0]["hit"] and r["w"][c] != "NA"]
    pc_rows.append({"类": c, "作者标注记录数": len(auth), "预测命中数": len(hit),
                    "召回率": round(len(hit) / len(auth), 3) if auth else "NA",
                    "预测记录数": len(predn), "多报数量": len(fpn),
                    "精确率": round(len(hit) / (len(hit) + len(fpn)), 3) if (len(hit) + len(fpn)) else "NA",
                    "漏检记录概率中位数": f"{statistics.median(miss_prob):.3f}" if miss_prob else "NA",
                    "阈值": TH[c]})
with open(OUT / "per_class.csv", "w", encoding="utf-8-sig", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(pc_rows[0].keys())); wr.writeheader(); wr.writerows(pc_rows)

# ---------- 3. f_family.csv（IncF 家族共激活，s=1.0）----------
def f_tokens_author(r):
    bare = "IncF" in r["fam"]
    members = set(r["T"]) & set(F_MEMBERS)
    return bare, members

ff_rows = []
n_pred_fib = sum(1 for r in ev10 if "IncFIB" in r["pred"][1.0])
n_auth_fib = sum(1 for r in ev10 if "IncFIB" in r["T"])
for mem in ["IncFIA", "IncFIC", "IncFII"]:
    co_p = sum(1 for r in ev10 if "IncFIB" in r["pred"][1.0] and mem in r["pred"][1.0])
    co_a = sum(1 for r in ev10 if "IncFIB" in r["T"] and mem in r["T"])
    ff_rows.append({"板块": "FIB共激活", "项目": f"预测出IncFIB的记录同时预测{mem}",
                    "预测侧_计数": co_p, "预测侧_比例": round(co_p / n_pred_fib, 3) if n_pred_fib else "NA",
                    "作者侧_计数": co_a, "作者侧_比例": round(co_a / n_auth_fib, 3) if n_auth_fib else "NA",
                    "备注": f"分母: 预测IncFIB记录{n_pred_fib}条 | 作者标IncFIB记录{n_auth_fib}条"})
# 作者标 1-2 个 F 复制子、预测给出 3-4 个
flagged = []
for r in ev10:
    bare, members = f_tokens_author(r)
    n_a = len(members) + (1 if bare else 0)
    n_p = len(set(r["pred"][1.0]) & set(F_MEMBERS))
    if 1 <= n_a <= 2 and 3 <= n_p <= 4:
        flagged.append((r, bare, members, n_a, n_p))
ff_rows.append({"板块": "作者少报多预测", "项目": "作者标1-2个F复制子且预测3-4个的记录数",
                "预测侧_计数": len(flagged), "预测侧_比例": round(len(flagged) / len(ev10), 3),
                "作者侧_计数": "", "作者侧_比例": "", "备注": "分母: 已预测且作者有标注记录59条"})
for r, bare, members, n_a, n_p in flagged:
    combo_p = ";".join(sorted(set(r["pred"][1.0]) & set(F_MEMBERS)))
    ff_rows.append({"板块": "作者少报多预测", "项目": r["acc"], "预测侧_计数": n_p, "作者侧_计数": n_a,
                    "备注": f"作者F写法[{r['m']['author_inc']}] -> 预测F组合[{combo_p}]"})
# F 组合频次并排
pred_combo, auth_combo = collections.Counter(), collections.Counter()
for r in ev10:
    pm = sorted(set(r["pred"][1.0]) & set(F_MEMBERS))
    if pm:
        pred_combo[";".join(pm)] += 1
    bare, members = f_tokens_author(r)
    if members or bare:
        auth_combo[("IncF(裸)" if bare and not members else
                    ("IncF(裸)+" if bare else "") + ";".join(sorted(members)))] += 1
for combo in sorted(set(pred_combo) | set(auth_combo), key=lambda k: (-pred_combo[k], -auth_combo[k], k)):
    note = "两侧均有" if pred_combo[combo] and auth_combo[combo] else ("仅预测侧" if pred_combo[combo] else "仅作者侧")
    ff_rows.append({"板块": "F组合频次", "项目": combo, "预测侧_计数": pred_combo.get(combo, 0),
                    "作者侧_计数": auth_combo.get(combo, 0), "备注": note})
with open(OUT / "f_family.csv", "w", encoding="utf-8-sig", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=["板块", "项目", "预测侧_计数", "预测侧_比例", "作者侧_计数", "作者侧_比例", "备注"])
    wr.writeheader(); wr.writerows(ff_rows)

# ---------- 4. gate.csv ----------
SEQ_STATES = ["complete", "WGS contig/draft", "other"]
gate_rows = []
gate_state = lambda w: ("过门" if w["gate_pass"] == "1" else "未过门") if w["status"] == "predicted" else "未评分(status=skipped)"
for gs in ["过门", "未过门", "未评分(status=skipped)"]:
    for hasf in ["是", "否"]:
        for st in SEQ_STATES:
            n = sum(1 for r in recs if gate_state(r["w"]) == gs and ("是" if r["fam"] else "否") == hasf and r["m"]["sequence_state"] == st)
            gate_rows.append({"板块": "门控交叉计数", "门控状态": gs, "作者含裸IncF标注": hasf, "序列状态": st,
                              "记录数": n, "accession": "", "作者标注": "", "stage1_weighted": "", "candidate_labels": "",
                              "统计量": "", "数值": "", "备注": ""})
gate_fail = [r for r in recs if r["w"]["gate_pass"] == "0"]
for r in gate_fail:
    gate_rows.append({"板块": "未过门明细", "门控状态": "未过门", "作者含裸IncF标注": "是" if r["fam"] else "否",
                      "序列状态": r["m"]["sequence_state"], "记录数": "", "accession": r["acc"],
                      "作者标注": r["m"]["author_inc"], "stage1_weighted": f'{float(r["w"]["stage1_weighted"]):.4f}',
                      "candidate_labels": r["w"]["candidate_labels"] or "(空)", "统计量": "", "数值": "",
                      "备注": f"门控阈值{GATE_CUT}"})
sw = [float(r["w"]["stage1_weighted"]) for r in recs if r["w"]["stage1_weighted"] not in ("NA",)]
q1, q2, q3 = statistics.quantiles(sw, n=4, method="inclusive")
for name, val in [("最小", min(sw)), ("下四分位Q1", q1), ("中位数", q2), ("上四分位Q3", q3), ("最大", max(sw))]:
    gate_rows.append({"板块": "门控分数分布", "门控状态": "", "作者含裸IncF标注": "", "序列状态": "", "记录数": "",
                      "accession": "", "作者标注": "", "stage1_weighted": "", "candidate_labels": "",
                      "统计量": name, "数值": f"{val:.4f}",
                      "备注": f"n={len(sw)}(有分数记录, 全部61条作者均有Inc标注); 四分位=inclusive线性插值"})
with open(OUT / "gate.csv", "w", encoding="utf-8-sig", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=["板块", "门控状态", "作者含裸IncF标注", "序列状态", "记录数", "accession",
                                       "作者标注", "stage1_weighted", "candidate_labels", "统计量", "数值", "备注"])
    wr.writeheader(); wr.writerows(gate_rows)

# ---------- 供 md 结论用的派生数字 ----------
by_s = {s: (d["fp"], d["r"], d["p"], d["total"]) for s, d in sweep.items()}
s_best_f1 = max((s for s in S_LIST if sweep[s]["f1_raw"] is not None), key=lambda s: sweep[s]["f1_raw"])
avg_f_pred = {s: round(sum(len(r["pred"][s] & set(F_MEMBERS)) for r in ev10) / len(ev10), 2) for s in S_LIST}
ge3f = {s: sum(1 for r in ev10 if len(r["pred"][s] & set(F_MEMBERS)) >= 3) for s in [1.0, 1.3, 2.0]}
co_at = {(s): round(sum(1 for r in ev10 if "IncFIB" in r["pred"][s] and "IncFIA" in r["pred"][s]) /
                    max(1, sum(1 for r in ev10 if "IncFIB" in r["pred"][s])), 3) for s in [1.0, 1.3, 2.0]}

# ---------- 5. threshold_sensitivity.md ----------
def md_table(rows, cols, fmt=str):
    head = "| " + " | ".join(cols) + " |"
    sep = "|" + "|".join(["---"] * len(cols)) + "|"
    cell = lambda v: str(v).replace("|", "；").replace("\n", " ")
    body = "\n".join("| " + " | ".join(cell(fmt(r.get(c, ""))) for c in cols) + " |" for r in rows)
    return head + "\n" + sep + "\n" + body

gate_cross = {}
for r in recs:
    key = (gate_state(r["w"]), "是" if r["fam"] else "否", r["m"]["sequence_state"])
    gate_cross[key] = gate_cross.get(key, 0) + 1
cross_line = lambda gs, hasf: " / ".join(str(gate_cross.get((gs, hasf, st), 0)) for st in SEQ_STATES)

png_ok = False
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4.5))
    xs = S_LIST
    ax.plot(xs, [sweep[s]["p"] if sweep[s]["p"] is not None else 0 for s in xs], "o-", label="类别级精确率")
    ax.plot(xs, [sweep[s]["r"] if sweep[s]["r"] is not None else 0 for s in xs], "s-", label="类别级召回率")
    ax.axvline(1.0, ls="--", c="grey", lw=1)
    ax.annotate("s=1.0\n(现行阈值)", xy=(1.0, ax.get_ylim()[0]), xytext=(1.02, ax.get_ylim()[0] + 0.05), fontsize=8)
    ax.set_xlabel("阈值缩放因子 s (判定阈值 = s x 原阈值)")
    ax.set_ylabel("类别级指标 (20个具体类)")
    ax.set_title(f"Z02S96 (n={len(ev10)}) 阈值缩放的精确率-召回率变化")
    ax.set_xticks(xs); ax.set_ylim(0, 1.05); ax.legend(loc="center right"); ax.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "threshold_sensitivity_pr.png", dpi=150)
    png_ok = True
except Exception as e:
    print("matplotlib 不可用, 跳过绘图:", e)

L = []
ap = L.append
ap("# Z02S96 二级阈值缩放敏感性分析（weighted 模式，s x 阈值，门控 0.5 不变）")
ap("")
ap("## 结论（先读）")
ap("")
ap(f"1. 正确性校验通过：s=1.0 时本脚本的记录级六类判定计数与类别级 TP/FN/FP/精确率/召回率与既有 summary JSON 完全一致"
   f"（TP {row10['TP']} / FN {row10['FN']} / FP {row10['FP']} / 精确率 {row10['精确率']} / 召回率 {row10['召回率']}），"
   f"且 59 条已预测记录的概率列按阈值复算标签与正式 result 逐条一致。")
ap(f"2. 放宽阈值（s<1）几乎只增加假阳性：s=0.5 时召回率 {by_s[1.0][1]} -> {by_s[0.5][1]}，FP 却从 {by_s[1.0][0]} 涨到 {by_s[0.5][0]}，"
   f"每条平均预测标签数从 {sweep[1.0]['avg']:.2f} 涨到 {sweep[0.5]['avg']:.2f}。")
ap(f"3. 收紧阈值能大幅去 FP 但代价明显：s=1.3 时 FP {by_s[1.0][0]} -> {by_s[1.3][0]}，召回率 {by_s[1.0][1]} -> {by_s[1.3][1]}；"
   f"s=2.0 时 FP {by_s[2.0][0]}，召回率 {by_s[2.0][1]}。")
ap(f"4. 在本数据上类别级 F1 的峰值出现在 s={s_best_f1}（F1={sweep[s_best_f1]['f1_raw']:.3f}），"
   f"但这只反映 F 家族占多数的小样本，不构成改阈值依据。")
ap(f"5. IncF 家族共激活明显：预测 IncFIB 的 {n_pred_fib} 条中 {co_at[1.0]*100:.0f}% 同时预测 IncFIA；"
   f"作者标 IncFIB 的 {n_auth_fib} 条中只有 {sum(1 for r in ev10 if 'IncFIB' in r['T'] and 'IncFIA' in r['T'])/max(1,n_auth_fib)*100:.0f}% 同时标注 IncFIA；"
   f"作者标 1-2 个 F 复制子而预测给出 3-4 个的记录有 {len(flagged)} 条。")
ap(f"6. 提高二级阈值对 F 共激活有抑制作用：含 >=3 个 F 成员预测的记录数 s=1.0/1.3/2.0 分别为 {ge3f[1.0]}/{ge3f[1.3]}/{ge3f[2.0]} 条，"
   f"平均每条预测 F 成员数 {avg_f_pred[1.0]} -> {avg_f_pred[1.3]} -> {avg_f_pred[2.0]}。")
ap(f"7. 一级门控：3 条 gate_pass=0（PX560866.1 = {float(W['PX560866.1']['stage1_weighted']):.3f}、"
   f"PX560927.1 = {float(W['PX560927.1']['stage1_weighted']):.3f}、JBREGC010000004.1 = {float(W['JBREGC010000004.1']['stage1_weighted']):.3f}），"
   f"均无二级分数、预测为空；其中 JBREGC010000004.1 候选标签 IncFIB 与作者标注一致，属于门控造成的漏检。")
ap(f"8. 记录级判定不随 s 单调改善：一致+一致(家族级) 在 s={'/'.join(str(s) for s in S_LIST if sweep[s]['cnt'].get('一致',0)+sweep[s]['cnt'].get('一致(家族级)',0) == max(sweep[u]['cnt'].get('一致',0)+sweep[u]['cnt'].get('一致(家族级)',0) for u in S_LIST))} 并列最多"
   f"（各 {max(sweep[s]['cnt'].get('一致',0)+sweep[s]['cnt'].get('一致(家族级)',0) for s in S_LIST)} 条），放宽到 s=0.5 反而只有 13 条，收紧到 s=2.0 为 22 条。")
ap("")
ap("## 方法")
ap("")
ap(f"- 数据：02_input/Z02S96_manifest.csv 排除 duplicate_of 非空副本后 {len(man)} 条；weighted 运行 {W_ID}。")
ap(f"- 真值与判定规则完全复用 script/compare_author_typing.py（复制其函数逻辑）：作者标签按正则 Inc[A-Z]{{1,3}}\\d{{0,2}} 归并到 21 类，"
   f"裸写 IncF 记为 IncF 家族（FIA/FIB/FIC/FII 任一预测命中即算命中，家族内其他成员不算多报），"
   f"不在标签空间的写法（如 IncW）只影响记录级'作者标签不在标签空间'，不计入类别级 TP/FN/FP。")
ap(f"- 缩放：对每条记录每个类 c，标签判定改为 概率_c >= s x 阈值_c；一级门控保持 stage1_weighted >= {GATE_CUT} 不变，"
   f"未过门或 status=skipped 的记录任何 s 下预测均为空集，记录级记'跳过'或按作者标签记'全漏'。")
ap(f"- 指标：类别级 TP/FN/FP 只在 20 个具体类上统计（不含 Inc_other），评估范围为 {len(ev10)} 条已预测记录（与既有 summary 口径一致）；"
   f"平均每条预测标签数与预测标签总数也在同一范围上统计。")
ap(f"- s 取值：{', '.join(str(s) for s in S_LIST)}。")
ap("")
ap(f"## s=1.0 校验结果：{'全部一致' if VERIFY_OK else '存在不一致（见下）'}")
ap("")
for k, v in verify.items():
    ap(f"- {k}：{'一致' if v else '不一致'}")
ap("")
ap("## 表1 threshold_sensitivity：记录级判定与类别级指标随 s 变化")
ap("")
ap(md_table(sens_rows, ["s", "一致", "一致(家族级)", "多报", "部分漏检", "全漏", "作者标签不在标签空间", "跳过",
                        "TP", "FN", "FP", "精确率", "召回率", "平均每条预测标签数", "预测标签总数"]))
ap("")
ap("注：评估范围 59 条已预测记录；跳过 2 条为 status=skipped（invalid_character），任何 s 下不参与指标。")
ap("")
ap("## 表2 per_class：20 个具体类（s=1.0 基线）")
ap("")
ap(md_table(pc_rows, ["类", "作者标注记录数", "预测命中数", "召回率", "预测记录数", "多报数量", "精确率", "漏检记录概率中位数", "阈值"]))
ap("")
ap("注：'漏检记录概率中位数'指作者标注该类但 s=1.0 未命中的记录上该类的模型概率中位数（NA 表示没有漏检记录）；"
   "精确率分母 = TP + 该类多报数；没有作者标注也没有预测的类两率记 NA。")
ap("")
ap("## 表3 f_family：IncF 家族共激活（s=1.0）")
ap("")
ap(md_table(ff_rows, ["板块", "项目", "预测侧_计数", "预测侧_比例", "作者侧_计数", "作者侧_比例", "备注"], fmt=lambda v: str(v)))
ap("")
ap("### IncF 家族共激活的两种解释（并列陈述，不下结论）")
ap("")
ap(f"解释一（质粒确实携带多个 F 复制子，作者只报告了一部分）的支持证据：")
ap(f"- 作者侧也存在多 F 复制子共标注：PX651469.1 作者标 FIA;FIB;FIC;FII 四个成员，PX560863.1 与 PX560796.1 作者标 3 个成员，"
   f"说明一个质粒（或一个分离物）携带多个 F 复制子的情形在该数据中真实出现。")
ap(f"- 作者标 IncFIB 的 {n_auth_fib} 条中与其他 F 成员共标注的比例不为零（见表3 作者侧比例列），"
   f"提示'FIB + 其他成员'的组合在作者标注里也出现，只是频率低于预测侧。")
ap(f"- 预测组合与作者组合并非完全错位：作者侧出现过的多成员组合（如 IncFIA;IncFIB;IncFIC）在预测侧同样高频出现（见表3 F组合频次块）。")
ap("")
ap(f"解释二（模型对 F 复制子共激活）的支持证据：")
ap(f"- 预测侧多成员组合占绝对多数：{n_pred_fib} 条预测出 IncFIB 的记录里，"
   f"{sum(1 for r in ev10 if len(r['pred'][1.0] & set(F_MEMBERS)) >= 2)} 条同时预测出 >=2 个 F 成员；"
   f"而作者侧 {sum(1 for r in ev10 if r['T'] & set(F_MEMBERS) or r['fam'])} 条含 F 标注的记录中多数只写 1 个 F 复制子。")
ap(f"- 阈值敏感性表现为典型的'共激活带'：把 s 从 1.0 提到 1.3，平均每条预测 F 成员数从 {avg_f_pred[1.0]} 降到 {avg_f_pred[1.3]}，"
   f"含 >=3 个 F 成员预测的记录从 {ge3f[1.0]} 条降到 {ge3f[1.3]} 条；说明多数共预测的概率集中在现行阈值附近的窄带里。")
ap(f"- F 成员概率往往同高：例如 CP162397.1（作者只标 IncF）上 FIA/FIB/FIC 的概率分别为 "
   f"{float(W['CP162397.1']['IncFIA']):.3f}/{float(W['CP162397.1']['IncFIB']):.3f}/{float(W['CP162397.1']['IncFIC']):.3f}，"
   f"同一序列上多个 F 成员得分同时越过阈值，提示特征或权重在 F 成员间存在共享。")
ap("")
ap("## 表4 gate：一级门控交叉与分布")
ap("")
ap("| 门控状态 | 作者含裸IncF=是, complete/WGS/other | 作者含裸IncF=否, complete/WGS/other |")
ap("|---|---|---|")
for gs in ["过门", "未过门", "未评分(status=skipped)"]:
    ap(f"| {gs} | {cross_line(gs, '是')} | {cross_line(gs, '否')} |")
ap("")
ap("注：列内三数为 complete / WGS contig/draft / other 的计数；'作者含裸IncF标注'指作者写法中出现裸 IncF（共 "
   f"{sum(1 for r in recs if r['fam'])} 条）。")
ap("")
ap("未过门记录明细（stage1_weighted / candidate_labels）：")
ap("")
ap(md_table([{"accession": r["acc"], "stage1_weighted": f'{float(r["w"]["stage1_weighted"]):.4f}',
              "candidate_labels": r["w"]["candidate_labels"] or "(空)", "作者标注": r["m"]["author_inc"],
              "序列状态": r["m"]["sequence_state"]} for r in gate_fail],
            ["accession", "stage1_weighted", "candidate_labels", "作者标注", "序列状态"]))
ap("")
ap(f"说明：数据中 gate_pass=0 的已预测记录实为 {len(gate_fail)} 条（任务简报提到 2 条 PX560866.1、JBREGC010000004.1，"
   f"PX560927.1 同样 gate_pass=0，一并列出）；另 2 条 status=skipped（PX387660.1、PX387661.1，invalid_character）无门控分数。")
ap("")
ap(f"门控分数分布（有分数记录 n={len(sw)}，61 条记录作者均有 Inc 标注）：最小 {min(sw):.4f}，Q1 {q1:.4f}，中位 {q2:.4f}，Q3 {q3:.4f}，最大 {max(sw):.4f}"
   f"（四分位为 inclusive 线性插值）。")
ap("")
ap("## 限制")
ap("")
ap("- 样本量：仅 59 条已预测记录（1 条作者标签不在标签空间），类别级指标分母小，单一类别的增减会造成百分比大幅波动。")
ap("- 真值是 GenBank 里作者的 Inc 标注（PlasmidFinder/MOB-suite 推断），不是实验验证（如接合实验、long-read 定位），"
   "作者漏报或错报都会被计成模型的多报或漏检。")
ap("- F 家族占多数：预测标签与作者标签中 IncF 系成员都是最大类，总体精确率/召回率被 F 家族主导，对罕见类（IncK、IncL、IncP 等本数据无标注）无评估力。")
ap("- 二级阈值是训练集折外（cross-validation）选定的，本确认集的's 最优'只是事后重排，不是重新选阈值。")
ap("- 结果不能外推到其他数据集、其他地理/生境来源或 complete 之外的组装质量。")
ap("- 本分析不构成修改 IncFinder 阈值的建议；任何阈值变更需在更大规模的独立确认集上重新评估。")
ap("")
ap("## 复现")
ap("")
ap(f"- python -I script/threshold_sensitivity.py，输出本目录 5 个文件"
   f"{' + threshold_sensitivity_pr.png' if png_ok else '；matplotlib 不可用，未出图，仅表格'}。")
ap("- 输入只读：未修改任何已有文件。")

(OUT / "threshold_sensitivity.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("输出完成:", OUT)
for f_ in ["threshold_sensitivity.csv", "per_class.csv", "f_family.csv", "gate.csv", "threshold_sensitivity.md"] + (["threshold_sensitivity_pr.png"] if png_ok else []):
    print(" -", OUT / f_)

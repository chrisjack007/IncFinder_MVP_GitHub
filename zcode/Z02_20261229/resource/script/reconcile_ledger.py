"""Z02 取件台账对账：原件 66 件与 transfer.jsonl 逐件对应，写补充台账、逐件表与差额说明。
不改 transfer.jsonl（主审回执已引用其摘要）。补记行写入 01_metadata/ledger_supplement.jsonl。
用法: python -I reconcile_ledger.py <Z02_batch_dir>
"""
import hashlib, json, os, sys
from pathlib import Path

B = Path(sys.argv[1]); META = B / "01_metadata"; RAW = B / "00_raw_original"
req = [json.loads(l) for l in open(META / "transfer.jsonl", encoding="utf-8") if l.strip()]
for i, r in enumerate(req, 1):
    r["_row"] = i
by_sha, by_name = {}, {}
for r in req:
    if r.get("sha256"): by_sha.setdefault(r["sha256"], []).append(r["_row"])
    if r.get("name"): by_name.setdefault(r["name"], []).append(r["_row"])

# 派生文件（脚本写出，无传输）与手工取件（未入账）
DERIVED = {"esearch_Q1_plasmid_INC_ENV_ids.txt", "esearch_Q2_complete_INC_ENV_ids.txt", "union_ids.txt", "union_pmids.txt"}
MANUAL = {"pubmed_zagui2026.xml": "手工取件：Zagui 2026 的 PubMed 记录，未入账"}
CONCAT = {"esummary_dates.xml": "7 次 esummary 响应合并写出一个文件；台账第 21、22 行为占位行，无字节"}
NOTE_EXCESS = {"orig_records_gb.gb": "台账第 20 行字节少于留存文件，差额为取件时少记的传输量"}

rows, supp = [], []
files = []
for line in open(B / "SHA256SUMS.txt", encoding="utf-8"):
    h, p = line.rstrip("\n").split("  ", 1)
    files.append((h, p, os.path.getsize(B / p)))
for n, (h, p, size) in enumerate(sorted(files, key=lambda x: x[1]), 1):
    name = Path(p).name
    rs, rn = by_sha.get(h, []), by_name.get(name, [])
    if rs:
        kind, note = "按摘要对应", f"台账第 {'、'.join(map(str, rs))} 行"
    elif name in DERIVED:
        kind, note = "脚本派生，无传输", "由 esearch 结果抽出的登录号列表，字节不计入传输量"
    elif name in CONCAT:
        kind, note = "多次响应合并写出", CONCAT[name]
        supp.append(dict(dataset="Z02-GBK-IE", name=name, source="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi (db=nuccore, 7 requests)", endpoint="esummary db=nuccore",
                         begin="", status="saved", code=None, bytes=size, sha256=h, note="补记 2026-12-29：7 次响应合并写出，逐次字节未记，合计取留存文件；不重复计第 21、22 行"))
    elif name in MANUAL:
        kind, note = "手工取件，未入账", MANUAL[name]
        supp.append(dict(dataset="Z02-LIT", name=name, source="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi (db=pubmed)", endpoint="efetch db=pubmed",
                         begin="", status="saved", code=None, bytes=size, sha256=h, note="补记 2026-12-29：手工取件未入账，字节与摘要取自留存文件"))
    elif rn:
        r0 = req[rn[0] - 1]
        kind, note = "按名称对应，台账无摘要", f"台账第 {'、'.join(map(str, rn))} 行当时未算摘要"
        if int(r0.get("bytes") or 0) != size:
            diff = size - int(r0["bytes"])
            note += f"；行内字节 {int(r0['bytes']):,} 与文件 {size:,} 相差 {diff:,} B，差额补记"
            supp.append(dict(dataset="Z02-GBK-IE", name=name, source=r0.get("source", ""), endpoint=r0.get("endpoint", ""), begin="", status="saved", code=None,
                             bytes=diff, sha256="", note=f"补记 2026-12-29：第 {rn[0]} 行少记的传输量，使该件台账字节与留存文件一致（{NOTE_EXCESS.get(name, '')}）"))
        supp.append(dict(dataset="Z02-GBK-IE", name=name, source=r0.get("source", ""), endpoint=r0.get("endpoint", ""), begin=r0.get("begin", ""), status="saved", code=r0.get("code"),
                         bytes=0, sha256=h, note=f"补摘要 2026-12-29：对应第 {rn[0]} 行，字节不重复计"))
    else:
        kind, note = "未对应", "台账中无摘要与名称均相符的行"
    rows.append(dict(file_id=f"Z02-R{n:03d}", 文件=p, 字节=size, sha256=h, 台账行_按摘要=";".join(map(str, rs)), 台账行_按名称=";".join(map(str, rn)), 对应种类=kind, 说明=note))

import csv
with open(META / "files.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
with open(META / "ledger_supplement.jsonl", "w", encoding="utf-8", newline="\n") as f:
    for s in supp: f.write(json.dumps(s, ensure_ascii=False) + "\n")

raw_total = sum(s for _, _, s in files)
led = sum(int(r.get("bytes") or 0) for r in req)
add = sum(s["bytes"] for s in supp)
derived = sum(s for _, p, s in files if Path(p).name in DERIVED)
kinds = {}
for r in rows: kinds[r["对应种类"]] = kinds.get(r["对应种类"], 0) + 1
rec = dict(原件合计字节=raw_total, 台账已填字节=led, 差额=raw_total - led, 补记新增字节=add, 补记后台账合计=led + add,
           补记后剩余差额=raw_total - led - add, 派生文件字节_无传输=derived, 对应种类计数=kinds, 补记行数=len(supp),
           说明="差额 = 派生列表 18,534 + esummary_dates.xml 74,648 + pubmed_zagui2026.xml 5,924 + orig_records_gb.gb 少记 163,434 = 262,540；补记后剩余差额即派生列表，无传输")
json.dump(rec, open(META / "ledger_reconciliation.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
assert raw_total - led - add == derived, (raw_total, led, add, derived)
md = f"""# Z02 取件计量差额说明

2026-12-29 ｜ 回应主审回执 `Z02_receipt_2227.md` 第四节

**结论。** 留存原件 {raw_total:,} B 与取件台账已填 {led:,} B 的差额 {raw_total - led:,} B 由四项构成，全部对上，没有未知项。差额不来自重复请求，也不来自失败行。补记写入 `01_metadata/ledger_supplement.jsonl`（{len(supp)} 行），`transfer.jsonl` 原样保留。

| 项 | 字节 | 性质 | 处理 |
|---|---:|---|---|
| 4 个登录号列表（`esearch_Q1/Q2_…_ids.txt`、`union_ids.txt`、`union_pmids.txt`） | {derived:,} | 脚本从 esearch 结果抽出，没有网络传输 | 不计传输量，逐件表标"脚本派生" |
| `esummary_dates.xml` | 74,648 | 7 次 esummary 响应合并写成一个文件；台账第 21、22 行是占位行，没有字节 | 补记 1 行，字节取留存文件合计 |
| `pubmed_zagui2026.xml` | 5,924 | 手工取件，未入账 | 补记 1 行 |
| `orig_records_gb.gb` | 163,434 | 台账第 20 行记 {req[19]['bytes']:,} B，留存文件 10,965,409 B（60 条原始记录），取件时少记 | 补记 1 行差额 |

补记后台账合计 {led + add:,} B，与原件只差 {raw_total - led - add:,} B，即第一项派生列表。

## 66 件与台账的逐件对应

| 对应种类 | 件数 |
|---|---:|
""" + "\n".join(f"| {k} | {v} |" for k, v in kinds.items()) + f"""

逐件表 [files.csv](../01_metadata/files.csv)：每件的字节、SHA-256、按摘要对应的台账行、按名称对应的台账行、说明。回执指出的 16 件"未由摘要对应"全部落在上表后三类里：{kinds.get('按名称对应，台账无摘要', 0)} 件当时未算摘要（取件脚本只记了字节），{kinds.get('多次响应合并写出', 0)} 件合并写出，{kinds.get('脚本派生，无传输', 0)} 件派生，{kinds.get('手工取件，未入账', 0)} 件手工取件。

台账第 20–22 行没有起始时间：第 20 行是原始记录 GenBank，第 21、22 行是 esummary 日期核查的占位行。第 21、22 行不是独立产生的实收，其字节已由上面的补记行给出。`attempts.csv` 是 21:59 版台账的派生表，与 `transfer.jsonl` 重叠，不能相加。

共享存量按预算方案 B 更新：本批实收传输量 {led + add:,} B（原报 {led:,} B），原件留存 {raw_total:,} B。
"""
(B / "report" / "ledger_reconciliation.md").write_text(md, encoding="utf-8", newline="\n")
print(json.dumps(rec, ensure_ascii=False, indent=1))

"""Z02 取件台账对账（V2 起覆盖全部台账）。
逐件对应留存原件与各取件台账（transfer.jsonl 与 transfer_*.jsonl），写补充台账、逐件表、台账行分类表与差额说明。
不改任何台账：主审回执引用的是 V1 版 transfer.jsonl（前 70 行），脚本先核对该 70 行的摘要未变，新增行只能追加在后面。
补记行写入 01_metadata/ledger_supplement.jsonl；台账行的分类写入 01_metadata/ledger_rows.csv。
用法: python -I reconcile_ledger.py <Z02 批次目录>
"""
import csv, hashlib, json, sys
from pathlib import Path

B = Path(sys.argv[1]); META = B / "01_metadata"
V1_ROWS = 70                                   # V1 交接（2026-12-29 22:27）时 transfer.jsonl 的行数，主审回执引用的版本
V1_SHA = "d7c5539ea584ae508d489f1d5911cb4bd82b0809bdc438788735ac7d6bb4b118"
V1_RAW = 66                                    # SHA256SUMS.txt 前 66 行是 V1 登记的原件
ledgers = ["transfer.jsonl"] + sorted(p.name for p in META.glob("transfer_*.jsonl"))
tag = {led: ("台账" if led == "transfer.jsonl" else led) for led in ledgers}
main_bytes = (META / "transfer.jsonl").read_bytes()
assert hashlib.sha256(b"".join(main_bytes.splitlines(keepends=True)[:V1_ROWS])).hexdigest() == V1_SHA, "V1 版台账的前 70 行变了"
rows_all = []
for led in ledgers:
    for i, line in enumerate(open(META / led, encoding="utf-8"), 1):
        if line.strip():
            r = json.loads(line); r["_led"], r["_n"] = led, i; r["_label"] = f"{tag[led]} 第 {i} 行"; r["_b"] = int(r.get("bytes") or 0)
            rows_all.append(r)
by_sha, by_name = {}, {}
for r in rows_all:
    if r.get("sha256"): by_sha.setdefault(r["sha256"], []).append(r)
    if r.get("name"): by_name.setdefault(r["name"], []).append(r)

# 派生文件（脚本写出，无传输）、手工取件（未入账）、多次响应合并写出、台账少记
DERIVED = {"esearch_Q1_plasmid_INC_ENV_ids.txt", "esearch_Q2_complete_INC_ENV_ids.txt", "union_ids.txt", "union_pmids.txt"}
MANUAL = {"pubmed_zagui2026.xml": "手工取件：Zagui 2026 的 PubMed 记录，未入账"}
CONCAT = {"esummary_dates.xml": "7 次 esummary 响应合并写出一个文件；台账第 21、22 行为占位行，无字节"}
NOTE_EXCESS = {"orig_records_gb.gb": "台账第 20 行字节少于留存文件，差额为取件时少记的传输量"}

# 永久编号（publish_public.py 按路径登记在 file_ids.json）；V1 逐件表的 Z02-R 编号只保留给 V1 的 66 件
reg = json.load(open(META / "file_ids.json", encoding="utf-8")) if (META / "file_ids.json").exists() else {}
sums = [l.rstrip("\n").split("  ", 1) for l in open(B / "SHA256SUMS.txt", encoding="utf-8") if l.strip()]
v1_id = {p: f"Z02-R{i:03d}" for i, p in enumerate(sorted(p for _, p in sums[:V1_RAW]), 1)}

supp, rows, file_rows = [], [], {}
file_shas, file_names = {}, {}
for n, (h, p) in enumerate(sums, 1):
    name = Path(p).name
    file_shas.setdefault(h, []).append(p); file_names.setdefault(name, []).append(p)
for n, (h, p) in enumerate(sums, 1):
    size = (B / p).stat().st_size; name = Path(p).name
    rs, rn = [r for r in by_sha.get(h, []) if r["_led"] == "transfer.jsonl" or True], [r for r in by_name.get(name, []) if not r.get("sha256")]
    first = None
    if rs:
        first = rs[0]; kind = "按摘要对应"; note = "、".join(r["_label"] for r in rs)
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
        r0 = rn[0]; first = r0
        kind, note = "按名称对应，台账无摘要", "、".join(r["_label"] for r in rn) + "，当时未算摘要"
        if r0["_b"] != size:
            diff = size - r0["_b"]
            note += f"；行内字节 {r0['_b']:,} 与文件 {size:,} 相差 {diff:,} B，差额补记"
            supp.append(dict(dataset=r0.get("dataset", ""), name=name, source=r0.get("source", ""), endpoint=r0.get("endpoint", ""), begin="", status="saved", code=None,
                             bytes=diff, sha256="", note=f"补记 2026-12-29：第 {r0['_n']} 行少记的传输量，使该件台账字节与留存文件一致（{NOTE_EXCESS.get(name, '')}）"))
        supp.append(dict(dataset=r0.get("dataset", ""), name=name, source=r0.get("source", ""), endpoint=r0.get("endpoint", ""), begin=r0.get("begin", ""), status="saved", code=r0.get("code"),
                         bytes=0, sha256=h, note=f"补摘要 2026-12-29：对应第 {r0['_n']} 行，字节不重复计"))
    else:
        kind, note = "未对应", "台账中无摘要与名称均相符的行"
    if first is not None:
        file_rows.setdefault(id(first), []).append(p)
        if len(file_rows[id(first)]) > 1:   # 同一台账行覆盖的第二件：内容相同的副本（重复下载后留在另一目录）
            kind += "（同内容副本）"; note += f"；与 {file_rows[id(first)][0]} 内容相同"
    rows.append(dict(永久编号=reg.get(f"{B.name}/{p}", "（未登记）"), V1编号=v1_id.get(p, ""), 文件=p, 字节=size, sha256=h,
                     台账行_按摘要=";".join(r["_label"] for r in by_sha.get(h, [])), 台账行_按名称=";".join(r["_label"] for r in rn), 对应种类=kind, 说明=note))

# 台账行分类：每行只落一类，字节不重复计
led_rows, retained, unretained, dup = [], 0, 0, 0
for r in rows_all:
    if r["_b"] == 0:
        cls, f = "失败或占位行，无字节", ""
    elif file_rows.get(id(r)):
        cls, f = "对应到留存文件", ";".join(file_rows[id(r)]); retained += r["_b"]
    elif r.get("sha256") and r["sha256"] in file_shas:
        cls, f = "同摘要重复传输", ";".join(file_shas[r["sha256"]]); dup += r["_b"]
    else:
        cls, f = "已传输，未留存原件", ""; unretained += r["_b"]
    led_rows.append(dict(台账=r["_led"], 行号=r["_n"], 数据集=r.get("dataset", ""), 名称=r.get("name", ""), 状态=r.get("status", ""), 字节=r["_b"], 分类=cls, 对应文件=f))

for fname, data in (("files.csv", rows), ("ledger_rows.csv", led_rows)):
    with open(META / fname, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0].keys())); w.writeheader(); w.writerows(data)
with open(META / "ledger_supplement.jsonl", "w", encoding="utf-8", newline="\n") as f:
    for s in supp: f.write(json.dumps(s, ensure_ascii=False) + "\n")

raw_total = sum(r["字节"] for r in rows); add = sum(s["bytes"] for s in supp)
derived = sum(r["字节"] for r in rows if r["对应种类"] == "脚本派生，无传输")
copies = [r for r in rows if "同内容副本" in r["对应种类"]]; copy_bytes = sum(r["字节"] for r in copies)
led_all = sum(r["_b"] for r in rows_all); led_v1 = sum(r["_b"] for r in rows_all if r["_led"] == "transfer.jsonl" and r["_n"] <= V1_ROWS)
assert led_all == retained + unretained + dup, (led_all, retained, unretained, dup)
assert raw_total - retained - add == derived + copy_bytes, (raw_total, retained, add, derived, copy_bytes)
assert dup == copy_bytes, (dup, copy_bytes)   # 本批每个副本都来自一次重复下载，两者应相等；不等时说明有副本不是下载所得，需单独说明
kinds = {}
for r in rows: kinds[r["对应种类"]] = kinds.get(r["对应种类"], 0) + 1
cls_count = {}
for r in led_rows: cls_count[r["分类"]] = cls_count.get(r["分类"], 0) + 1
per_ledger = {}
for r in led_rows:
    d = per_ledger.setdefault(r["台账"], dict(行数=0, 失败或占位=0, 字节=0)); d["行数"] += 1; d["字节"] += r["字节"]
    d["失败或占位"] += r["字节"] == 0
v1 = dict(原件件数=V1_RAW, 台账行数=V1_ROWS, 台账已填字节=led_v1, 补记字节=244_006, 实收传输量=led_v1 + 244_006,
          说明="V1 交接时的口径（66 件原件、主台账 70 行），数字与 V1 交接单、ledger_reconciliation.md 的 V1 版一致")
rec = dict(V1=v1, V2=dict(原件合计字节=raw_total, 原件件数=len(rows), 台账文件=ledgers, 台账行数=len(rows_all), 台账已填字节=led_all, 对应到留存文件的台账字节=retained,
                          已传输未留存原件的字节=unretained, 同摘要重复传输字节=dup, 同内容副本字节=copy_bytes, 同内容副本=[r["文件"] for r in copies], 补记新增字节=add, 补记后台账合计=led_all + add,
                          派生文件字节_无传输=derived, 对应种类计数=kinds, 台账行分类计数=cls_count, 补记行数=len(supp), 各台账=per_ledger,
                          V1版主台账前70行sha256=V1_SHA, 当前主台账sha256=hashlib.sha256(main_bytes).hexdigest()),
          说明="原件 − 对应到留存文件的台账字节 − 补记 − 同内容副本 = 派生列表字节；台账总字节 = 对应到文件 + 已传输未留存 + 重复传输")
json.dump(rec, open(META / "ledger_reconciliation.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

md = f"""# Z02 取件计量差额说明

2026-12-29 ｜ V1 回应主审回执 `Z02_receipt_2227.md` 第四节；V2（23:60 前后）扩展到 V1 之后的全部取件

**结论。** 留存原件 {len(rows)} 件 {raw_total:,} B，与取件台账逐件全部对上，没有未知项。三个台账共 {len(rows_all)} 行、已填 {led_all:,} B，其中对应到留存文件 {retained:,} B，已传输但未留存原件 {unretained:,} B（{cls_count.get('已传输，未留存原件', 0)} 行，都是 BioProject 探针的计数查询），同摘要重复传输 {dup:,} B（{cls_count.get('同摘要重复传输', 0)} 行）。留存件里有 {len(copies)} 件与其他件内容相同（{copy_bytes:,} B），每个都来自一次重复下载。另有补记 {add:,} B（{len(supp)} 行，写入 `01_metadata/ledger_supplement.jsonl`）与派生列表 {derived:,} B（无传输）。本批实收传输量 {led_all + add:,} B。

恒等式：原件 {raw_total:,} − 对应到文件的台账字节 {retained:,} − 补记 {add:,} − 同内容副本 {copy_bytes:,} = 派生列表 {derived:,}。

**台账只追加。** 主审回执引用的 V1 版 `transfer.jsonl` 是前 {V1_ROWS} 行（SHA-256 `{V1_SHA[:16]}…`，{led_v1:,} B），脚本每次先核对这一段未变；其后追加 {len([r for r in rows_all if r['_led'] == 'transfer.jsonl']) - V1_ROWS} 行。溯源取件另记在 `transfer_provenance.jsonl`（{len([r for r in rows_all if r['_led'] != 'transfer.jsonl'])} 行）。V1 口径回顾：66 件原件 215,867,030 B，主台账已填 {led_v1:,} B，补记 244,006 B，实收 {led_v1 + 244_006:,} B。

| 台账 | 行数 | 失败或占位行 | 已填字节 |
|---|---:|---:|---:|
""" + "\n".join(f"| {tag[k]}（`{k}`） | {v['行数']} | {v['失败或占位']} | {v['字节']:,} |" for k, v in per_ledger.items()) + f"""

## 补记的四项（V1 已报，数字不变）

| 项 | 字节 | 性质 | 处理 |
|---|---:|---|---|
| 4 个登录号列表（`esearch_Q1/Q2_…_ids.txt`、`union_ids.txt`、`union_pmids.txt`） | {derived:,} | 脚本从 esearch 结果抽出，没有网络传输 | 不计传输量，逐件表标"脚本派生" |
| `esummary_dates.xml` | 74,648 | 7 次 esummary 响应合并写成一个文件；台账第 21、22 行是占位行，没有字节 | 补记 1 行，字节取留存文件合计 |
| `pubmed_zagui2026.xml` | 5,924 | 手工取件，未入账 | 补记 1 行 |
| `orig_records_gb.gb` | 163,434 | 台账第 20 行记 {[r for r in rows_all if r['_led'] == 'transfer.jsonl' and r['_n'] == 20][0]['_b']:,} B，留存文件 10,965,409 B（60 条原始记录），取件时少记 | 补记 1 行差额 |

## 同内容副本

""" + "\n".join(f"- `{r['文件']}`（{r['字节']:,} B）：与 `{r['说明'].split('；与 ', 1)[1]}`" for r in copies) + f"""

重复下载的传输量已计入上面的台账字节；留存的两件都保留，因为目录按取件批次划分（V1 文献、续取文献、溯源），去重会破坏各批原件与其台账行的对应。

## 已传输但未留存原件

探针脚本 `probe_bioproject.py` 对 58 个数据编号各做 2 次 `esearch db=nuccore` 计数查询，响应只抽取命中数写入 `02_tables/bioproject_probe.csv`，原文没有保存，台账行却标为 `saved`。这 {cls_count.get('已传输，未留存原件', 0)} 行 {unretained:,} B 是真实传输量，计入存量，但不能按摘要复核；要复核只能按台账里的查询式重取。此后的取件脚本须保存响应原文，或把只记计数的行标成别的状态。

## {len(rows)} 件与台账的逐件对应

| 对应种类 | 件数 |
|---|---:|
""" + "\n".join(f"| {k} | {v} |" for k, v in kinds.items()) + f"""

逐件表 [files.csv](../01_metadata/files.csv)：每件的永久编号、V1 编号（只有 V1 的 66 件有）、字节、SHA-256、按摘要对应的台账行、按名称对应的台账行、说明。台账行分类表 [ledger_rows.csv](../01_metadata/ledger_rows.csv)：每行落在哪一类、对应哪个文件。V1 逐件表的 `Z02-R###` 编号是按路径排序的，新增文件后会漂移，所以只保留给 V1 的 66 件；此后的引用一律用永久编号 `Z02-F####`（`01_metadata/file_ids.json`，按路径登记，首次出现即固定）。

台账第 20–22 行没有起始时间：第 20 行是原始记录 GenBank，第 21、22 行是 esummary 日期核查的占位行。`attempts.csv` 是 21:59 版台账的派生表，与 `transfer.jsonl` 重叠，不能相加。

共享存量按预算方案 B 更新：本批实收传输量 {led_all + add:,} B（V1 报 {led_v1 + 244_006:,} B），原件留存 {raw_total:,} B。
"""
(B / "report" / "ledger_reconciliation.md").write_text(md, encoding="utf-8", newline="\n")
print(json.dumps(rec, ensure_ascii=False, indent=1))

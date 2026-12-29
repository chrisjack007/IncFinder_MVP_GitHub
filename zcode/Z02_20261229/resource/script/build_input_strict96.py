"""Z02 预测输入：从已取 FASTA 提取严格分型的 96 条（优先原始 GenBank 记录，不用 RefSeq 副本），
按序列 MD5 去重，写输入 FASTA + 清单（含作者分型、IncFinder 21 类映射、生境、BioProject、首次公开日期）。
用法: python -I build_input_strict96.py <Z02_batch_dir> <out_dir>
"""
import csv, hashlib, json, re, sys
from pathlib import Path

B = Path(sys.argv[1]); OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
RAW = B / "00_raw_original" / "Z02-GBK-IE" / "NCBI"
orig = json.load(open(B / "02_tables/strict_records_origin.json", encoding="utf-8"))
summ = json.load(open(B / "02_tables/esummary_dates.json", encoding="utf-8"))
gb96 = {r["GenBank原始accession"]: r for r in csv.DictReader(open(B / "02_tables/genbank_strict_96.csv", encoding="utf-8-sig"))}

# 读全部 fasta（含 orig_records_gb.gb 不含 fasta，原始记录的 fasta 要单独取；先看 chunk 里有没有）
seqs = {}
for p in sorted(list(RAW.glob("fasta_chunk*.fasta")) + list(RAW.glob("orig_records_fasta*.fasta"))):
    hdr = None; buf = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(">"):
            if hdr: seqs[hdr] = "".join(buf)
            hdr = line[1:].split()[0]; buf = []
        elif hdr:
            buf.append(line.strip())
    if hdr: seqs[hdr] = "".join(buf)
print("fasta chunk 里共有记录:", len(seqs))

# 96 条的目标 accession：原始优先
target = {}
for k, v in orig.items():
    acc = v["orig"] or k
    target[acc] = dict(refseq_or_self=k, acc=acc)
missing = [a for a in target if a not in seqs]
print("目标 96 条中在 fasta chunk 里找不到的:", len(missing), missing[:12])
json.dump(missing, open(OUT / "missing_in_chunks.json", "w"), indent=1)

# 环境生境归类（沿用 Z01 的 8 层，加 clinical/food 两层）
STRATA = [
    ("hospital_wastewater", r"hospital.*(sewage|wastewater|effluent)|(sewage|wastewater).*hospital"),
    ("other_wastewater", r"wastewater|sewage|sludge|effluent|wwtp|treatment plant"),
    ("soil_sediment", r"soil|sediment|sludge$"),
    ("freshwater_river_lake", r"river|lake|freshwater|groundwater|stream|pond"),
    ("salt_lake_marine", r"marine|sea ?water|salt|ocean|estuar"),
    ("rhizosphere_plant", r"rhizosphere|root|plant|leaf|phyllosphere|vegetable"),
    ("animal_insect_host", r"feces|faeces|caec|cecal|chicken|poultry|swine|pig|cattle|broiler|meat|dairy|milk|animal|host"),
    ("clinical_human", r"urine|blood|wound|swab|clinical|human|patient"),
]


def stratum(iso, host, org):
    s = f"{iso} {host} {org}".lower()
    for name, pat in STRATA:
        if re.search(pat, s):
            return name
    return "other"


rows = []; seen = {}
for acc, t in sorted(target.items()):
    if acc not in seqs:
        continue
    seq = seqs[acc].upper()
    md5 = hashlib.md5(seq.encode()).hexdigest()
    g = gb96.get(acc) or gb96.get(t["refseq_or_self"]) or {}
    base = acc.split(".")[0]
    created = next((summ[k]["createdate"] for k in (base, "NZ_" + base, base.replace("NZ_", "")) if k in summ and summ[k].get("createdate")), "?")
    st = stratum(g.get("isolation_source", ""), g.get("geo_loc_name", ""), g.get("宿主organism", ""))
    dup = seen.get(md5)
    rows.append(dict(accession=acc, length_bp=len(seq), seq_md5=md5, stratum=st,
                     author_inc=g.get("作者原分型_DEFINITION") or g.get("作者原分型_全部字段", ""),
                     incfinder_map=g.get("映射到IncFinder21类", ""), sequence_state=g.get("序列状态", ""),
                     organism=g.get("宿主organism", ""), isolation_source=g.get("isolation_source", ""), geo_loc_name=g.get("geo_loc_name", ""),
                     collection_date=g.get("collection_date", ""), bioproject=g.get("真实BioProject", ""), submitter=g.get("提交者", "")[:60],
                     createdate=created, duplicate_of=dup or "", definition=g.get("DEFINITION", "")))
    if not dup:
        seen[md5] = acc
uniq = [r for r in rows if not r["duplicate_of"]]
print(f"提取 {len(rows)} 条，序列 MD5 去重后 {len(uniq)} 条，重复 {len(rows) - len(uniq)} 条")
import collections
print("生境分层:", dict(collections.Counter(r["stratum"] for r in uniq)))
print("序列状态:", dict(collections.Counter(r["sequence_state"] for r in uniq)))
print("首次公开 ≤2024（应剔除）:", sum(1 for r in uniq if r["createdate"][:4] <= "2024"))
print("总长 bp:", sum(r["length_bp"] for r in uniq), "| ≤10 kb:", sum(1 for r in uniq if r["length_bp"] <= 10000), "| 200–10000:", sum(1 for r in uniq if 200 <= r["length_bp"] <= 10000))

keep = [r for r in uniq if r["createdate"][:4] >= "2025" and r["length_bp"] >= 200]
fa = OUT / "Z02S96_uniq.fasta"
with fa.open("w", encoding="utf-8", newline="\n") as f:
    for r in keep:
        s = seqs[r["accession"]].upper()
        f.write(f">{r['accession']}\n")
        for i in range(0, len(s), 80):
            f.write(s[i:i + 80] + "\n")
sha = hashlib.sha256(fa.read_bytes()).hexdigest()
(OUT / "Z02S96_uniq.fasta.sha256").write_text(sha + "\n", encoding="ascii")
cols = list(rows[0].keys())
with open(OUT / "Z02S96_manifest.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
json.dump(dict(input="Z02S96_uniq.fasta", sha256=sha, n_in= len(keep), bases=sum(r["length_bp"] for r in keep),
               le10kb=sum(1 for r in keep if r["length_bp"] <= 10000), gt10kb=sum(1 for r in keep if r["length_bp"] > 10000),
               strata=dict(collections.Counter(r["stratum"] for r in keep)),
               incfinder_map=dict(collections.Counter(t for r in keep for t in r["incfinder_map"].split(";") if t)),
               source="Z02-GBK-IE strict-96; original GenBank records preferred over RefSeq copies; seq-MD5 dedup; createdate>=2025; length>=200",
               seed="not sampled, full set"), open(OUT / "input_manifest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("写入", fa, "记录", len(keep), "SHA-256", sha[:16] + "…")

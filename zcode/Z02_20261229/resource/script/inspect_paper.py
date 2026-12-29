"""本地只读查看器：对 PMC_epmc 目录里某篇全文 XML 打印分型工具/数据编号/生境/样本量/
补充材料/Inc 类型等上下文片段，供人工核对写笔记。不打任何网络请求。
用法: python -I inspect_paper.py <Z02_batch_dir> <PMID 或 PMCID>
"""
import html, re, sys
from pathlib import Path

B = Path(sys.argv[1]); RAW = B / "00_raw_original" / "Z02-LIT" / "PMC_epmc"
key = sys.argv[2]
files = list(RAW.glob(f"*{key}*.xml")) or list(RAW.glob(f"{key}_*.xml"))
if not files:
    print("未找到文件", key); sys.exit(1)
x = files[0].read_bytes()
txt = x.decode("utf-8", "replace")
body_noref = re.sub(r"<ref-list.*?</ref-list>", " ", txt, flags=re.S)
body = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body_noref)))
print(f"FILE {files[0].name}  {len(x):,} B")
m = re.search(r"<article-title>(.*?)</article-title>", txt, re.S)
print("TITLE:", " ".join(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).split()) if m else "-")

def ctx(pat, label, flags=re.I, maxn=8, width=170):
    hits = list(re.finditer(pat, body, flags))
    print(f"\n== {label} ({len(hits)} 命中)")
    seen = set()
    for h in hits[:maxn]:
        s = body[max(0, h.start() - width // 2):h.end() + width].strip()
        k = s[:80]
        if k in seen:
            continue
        seen.add(k)
        print("  ...", s, "...")

ctx(r"MOB-?SUITE|MOB-?typer|PlasmidFinder|COPLA|geNomad|mlplasmids|PlasFlow|PlasmidSPAdes|MOB-?recon|Platon|SCAPP", "分型工具")
ctx(r"\bPRJ[NED][A-Z]\d+|\bSR[APX]\d+|\bER[PBX]\d+|\bDR[RPX]\d+|\bSAMN?\d+|\bGCA_\d+", "BioProject/ENA/SRA 编号")
ctx(r"zenodo|figshare|fig share|data availability|data av?ailability|deposited|accession number", "数据可得性/存储")
ctx(r"10\.5281/zenodo|10\.6084/m9\.figshare|10\.1016/j\.datax", "数据 DOI")
ctx(r"wastewater|sewage|soil|river|lake|marine|sediment|groundwater|sludge|manure|aquaculture|estuary|activated sludge|surface water", "生境", maxn=10)
ctx(r"\bn\s*=\s*\d+|\b\d+\s+(?:samples?|isolates?|genomes?|metagenomes?|assemblies?|libraries?|stools?|specimens?|manure)", "样本量", maxn=12)
ctx(r"<SUPP>|supplementary", "补充材料标记", maxn=2)
supp = re.findall(r"<supplementary-material.*?</supplementary-material>", txt, re.S)
print(f"\n== supplementary-material 条目 ({len(supp)})")
for s in supp[:10]:
    t = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())[:220]
    print("  -", t)
incs = sorted(set(re.findall(r"\bInc[A-Z]{1,3}\d{0,2}\b", body)))
print("\nINC TERMS:", "|".join(incs))
tw = re.findall(r"<table-wrap[^>]*>.*?</?label>(.*?)</label>", txt, re.S)
print("TABLE LABELS:", " | ".join(" ".join(html.unescape(re.sub(r"<[^>]+>", " ", t)).split()) for t in tw[:15]))

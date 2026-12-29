"""从 PMC_epmc 目录全部已取全文中提取数据线索，写 02_tables/paper_data_accessions.csv。
每篇一行：pmid、pmcid、第一作者与年份、分型工具、数据编号（PRJNA/PRJEB/PRJDB/SRP/ERP/DRP/
ENA 登录号/Zenodo/figshare/其他 DOI，分号连接，排除参考文献）、是否提到补充分型表、
生境与样本量、对"环境来源+有 Inc 分型+序列公开"的适配度（高/中/低+一句话理由）。
纯本地处理，不打网络请求。
用法: python -I extract_data_accessions.py <Z02_batch_dir>
"""
import csv, html, json, re, sys
from collections import Counter
from pathlib import Path

B = Path(sys.argv[1])
RAW = B / "00_raw_original" / "Z02-LIT" / "PMC_epmc"
pool = json.load(open(B / "02_tables" / "pubmed_pool.json", encoding="utf-8"))

# ---------- 分型工具（规范名 → 匹配模式） ----------
TOOL_PATTERNS = [
    ("MOB-typer", r"MOB-?typer"),
    ("MOB-suite", r"MOB-?suite"),
    ("MOB-recon", r"MOB-?recon"),
    ("PlasmidFinder", r"PlasmidFinder"),
    ("COPLA", r"\bCOPLA\b"),
    ("geNomad", r"geNomad"),
    ("mlplasmids", r"mlplasmids"),
    ("PlasFlow", r"PlasFlow"),
    ("Plaspline", r"Plaspline"),
    ("platon", r"\bplaton\b"),
    ("PlasClass", r"PlasClass"),
    ("SCAPP", r"\bSCAPP\b"),
    ("PlasmidSPAdes", r"PlasmidSPAdes"),
    ("plasmidVerify", r"plasmidVerify"),
]
# 生境标签（英文正则 → 中文标签）
HABITATS = [("废水/污水", r"wastewater|sewage|WWTP|influent|effluent|activated sludge|\bsludge"),
            ("土壤", r"\bsoil\b|rhizosphere"),
            ("沉积物", r"sediment"),
            ("河流/淡水", r"\briver|\blake\b|freshwater|stream\b|\bpond\b"),
            ("海洋/近岸", r"marine|seawater|ocean\b|estuar|coastal"),
            ("地下水", r"groundwater|drinking water"),
            ("植物/农田", r"\bplant\b|phyllosphere|vegetable|\bcrop\b|grassland|\bgrass\b|manured"),
            ("肠道", r"\bgut\b|intestinal|faecal|fecal"),
            ("临床/医院", r"clinical|hospital|\bpatient\b|ICU\b"),
            ("动物/养殖", r"livestock|swine|pig\b|poultry|chicken|cattle|\bcalf|manure|farm\b|aquaculture|veterinary"),
            ("食品", r"\bfood\b"),
            ("空气/气溶胶", r"\bair\b|aerosol|atmospher")]
ENV_TAGS = {"废水/污水", "土壤", "沉积物", "河流/淡水", "海洋/近岸", "地下水", "植物/农田", "空气/气溶胶"}

def sentences(body):
    return re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\u201c])", body)

def extract(pmid, pmc, p, x):
    txt = x.decode("utf-8", "replace")
    body_noref = re.sub(r"<ref-list.*?</ref-list>", " ", txt, flags=re.S)
    body = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body_noref)))
    # 分型工具
    tools = [name for name, pat in TOOL_PATTERNS if re.search(pat, body, re.I)]
    # 数据编号（排除 ref-list 之后的正文）
    ids = []
    prj = sorted(set(re.findall(r"\bPRJ(?:NA|EB|DB)\d{4,}", body)))
    prj_other = sorted(set(re.findall(r"\bPRJ(?:CA|DA|EJ)\d{4,}", body)))  # CNB/DDBJ 等其他库
    sra = sorted(set(re.findall(r"\b(?:SRP|ERP|DRP)\d{5,}", body)))
    runs = sorted(set(re.findall(r"\b(?:SRR|ERR|DRR)\d{5,}", body)))
    gca = sorted(set(re.findall(r"\bGC[AF]_\d{9}(?:\.\d+)?", body)))
    zen = sorted(set(("10.5281/zenodo." + m.group(1)) if m.group(1) else m.group(0) for m in re.finditer(r"10\.5281/zenodo\.\d+|zenodo\.org/records/(\d{5,})", body)))
    fig = sorted(set(m.group(0) for m in re.finditer(r"10\.6084/m9\.figshare\.\d+(?:\.\w+)?", body)))
    own_dois = {p.get("doi", "").lower().rstrip(".")}
    for m in re.finditer(r'<article-id pub-id-type="doi">(.*?)</article-id>', txt, re.S):
        own_dois.add(html.unescape(m.group(1)).strip().lower().rstrip("."))
    own_doi = None
    other_doi = []
    for m in re.finditer(r"10\.\d{4,9}/[-._;()/:%A-Za-z0-9]+", body):
        d = m.group(0).rstrip(").,;")
        dl = d.lower()
        if dl.startswith(("10.5281/zenodo", "10.6084/m9.figshare", "10.1016/j.datax")):
            continue
        if dl.startswith("10.13039/") or re.search(r"\.SuF?\d+$", d) or re.search(r"\.s\d+$", d):
            continue  # 资助机构 Ref 识别码 / 补充材料 DOI 噪声
        if dl.rstrip(".") in own_dois:
            continue
        if re.match(r"^10\.\d{4,9}/(?![-._;()/:%A-Za-z0-9]*\.(?:pdf|xml|html))[-._;()/:%A-Za-z0-9]+$", dl) is None:
            continue
        if len(d) > 60:
            continue
        other_doi.append(d)
    other_doi = sorted(set(other_doi))[:12]
    if prj: ids += prj
    if sra: ids += sra
    if runs: ids += ["ENA/SRA run: " + r for r in runs[:6]]
    if gca: ids += gca[:6]
    if zen: ids += ["Zenodo: " + z for z in zen]
    if fig: ids += ["figshare: " + f for f in fig]
    if prj_other: ids += ["其他库BioProject: " + z for z in prj_other]
    if other_doi: ids += ["其他DOI: " + d for d in other_doi]
    # 是否提到补充分型表：supplementary+table 且同句含 plasmid/Inc/replicon
    supp_hit, supp_ev = False, ""
    for s in sentences(body):
        if re.search(r"Table\s?S\d|Supplement\w*\s*(?:\w+\s+){0,4}Tables?|SI\s+Table|Additional\s+(?:file|table)s?|Dataset\s?S\d", s, re.I) \
           and re.search(r"plasmid|replicon|\bInc[A-Z]", s, re.I):
            supp_hit = True
            supp_ev = s[:120]
            break
    # 生境与样本量
    hab = [zh for zh, pat in HABITATS if re.search(pat, body, re.I)]
    ns = [v for v in re.findall(r"[nN]\s*=\s*(\d{1,6})", body)]
    n_counts = [f"n={v}" for v, c in Counter(ns).most_common(5)]
    big = re.findall(r"\b(\d{2,6})\s+(?:samples?|isolates?|metagenomes?|genomes?|assemblies?|MAGs?|specimens?)", body, re.I)
    big = [f"{n} {w}" for n, w in Counter(big).most_common(3)]
    # 适配度
    env = bool(set(hab) & ENV_TAGS)
    typing_ok = bool(tools) or bool(re.search(r"replicon (?:family|type)s? (?:were|was) (?:determined|assigned|predicted)", body, re.I)) or len(set(re.findall(r"\bInc[A-Z]{1,3}\d{0,2}\b", body))) >= 3
    data_ok = bool(prj or sra or zen or fig or prj_other)
    env_main = bool(set(hab[:3]) & ENV_TAGS)  # 排前面的生境以环境为主
    tool_disp = "、".join(tools[:3]) if tools else "自建 replicon 分型（非 Inc 体系）"
    data_disp = "；".join((prj[:1] + prj_other[:1] + zen[:1] + fig[:1])[:2])
    if env_main and typing_ok and data_ok:
        fit, why = "高", f"生境为环境来源({'/'.join(hab[:3])})，用 {tool_disp} 分型，数据公开（{data_disp}），三条全齐"
    elif (env_main and data_ok) or (typing_ok and data_ok):
        lack = "未用标准 Inc/复制子分型工具" if not typing_ok else ("环境生境占比有限" if not env_main else "环境要素不全")
        fit, why = "中", f"有公开数据（{data_disp}），{tool_disp}；{lack}（生境：{'/'.join(hab[:3]) or '未明'}）"
    else:
        fit, why = "低", f"生境以 {'/'.join(hab[:3]) or '非环境'} 为主" + ("" if data_ok else "，未见公开数据编号") + ("" if typing_ok else "，未见 Inc/复制子分型")
    return dict(pmid=pmid, pmcid=pmc, first_author_year=f"{p.get('first_author','?')} {p.get('year','?')}",
                typing_tools=";".join(tools) if tools else ("replicon分型(非Inc体系)" if typing_ok else ""),
                data_accessions=";".join(ids), supp_typing_table=("是" if supp_hit else "否") + (f"（{supp_ev}...）" if supp_hit else ""),
                habitat_and_n=("、".join(hab) or "未明") + ("；" + "，".join(n_counts + big) if (n_counts or big) else ""),
                fitness=f"{fit}——{why}")

# 人工核定覆盖（重点论文 7 篇 + 1 条勘误条目，正文精读后填写）
OVERRIDES = {
    "39900801": dict(  # Tyrrell 2025
        habitat_and_n="粪肥（猪、牛）/施肥与未施肥草地和土壤；46 株 E. coli（草 n=14、粪 n=21、土 n=9+2），23 种质粒复制子类型",
        fitness="高——农业粪肥-土壤-草地环境来源，PlasmidFinder+platon 分型，GenBank PRJNA1080214 与 SRA SRP491607 公开，复制子分型见 SI Table；三要素齐备"),
    "41572348": dict(  # He 2026（European urban water systems）
        habitat_and_n="欧洲城市污水系统（下水道水、WWTP 进出水、活性污泥/生物滤池）；78 样本（UK 24/SP 24/DK 30）冬夏两季，721 个 MAG（377 带 ARG）",
        fitness="高——城市污水环境，MOB-suite（MOB-recon+MOB-typer）分型出 670 个 rep-group，读段 PRJEB85938、非冗余质粒目录 Zenodo 10.5281/zenodo.13143815 公开；质粒序列不在 GenBank，NCBI 反查需走 Zenodo 目录"),
    "41678256": dict(  # Sauerborn 2026
        habitat_and_n="医院场景：患者源 n=10、水槽/淋浴排水沟 n=3，6 个 C. freundii ST91 基因组；背景另含 33 临床+4 环境（污水/河水/废水）",
        fitness="中——MOB-typer 分型完整、PRJNA1297122+SRR34727947–59+IncN 质粒序列 figshare 全公开，但临床/医院排水为主，环境样本仅 4 个"),
    "41065360": dict(  # Serna 2025
        habitat_and_n="西班牙兽医教学医院：临床回顾 789 株（19 株测序、17 株长读），3 个马厩环境表面（水槽/地面/食槽/粪肥收集器），环境株 E. hormaechei ST1119 n=7、ST3024 n=3 等",
        fitness="中——PlasmidFinder+MOB-typer 双分型、PRJNA1256697 公开，armA-IncR 跨临床与动物医院环境播散；动物环境表面而非自然生态，质粒记录需经 SRA/组装反查"),
    "40862153": dict(  # Pacheco-Acosta 2025
        habitat_and_n="酸性极端生境（地热泉、火山河流 RAS-CC、酸性矿坑排水、生物浸出系统）+1 个污泥宏基因组；17 公共基因组+9 MAG，各质粒组 n=5/13/2 等",
        fitness="中——环境极端生境、数据全公开（PRJNA914835 + figshare 质粒 contig 清单 10.6084/m9.figshare.29481323.v4），但为自建 Rep1–Rep5 复制子体系，无标准 Inc 分型"),
    "40108678": dict(  # Debroas 2025
        habitat_and_n="全球公共宏基因组再分析：人肠道/口腔、WWTP、海洋、土壤、淡水沉积物、冰川等 27 类生态 9 大生物群；15,023 宏基因组（985.1 Gb 组装）回收 16,836,376 条质粒样序列",
        fitness="中——生境覆盖最广、PLS 序列与元数据在 Zenodo(v2)与 github 公开，Supplementary Table 5 可映射回原始项目；但系再分析、无自有 BioProject，Inc 分型粒度粗（仅 IncP 级讨论）"),
    "42294728": dict(  # Mao 2026
        habitat_and_n="南海近岸（珠江口 PRE、大亚湾 DYB）枯水期两航次；54 个宏基因组样本，颗粒附着 PA 与游离 FL 两组，阴性对照 n=6 未测序",
        fitness="低-中——近岸海洋环境典型、geNomad 判定 3,881 质粒→1,046 PTU 且 PA 组富集接合型质粒，但无 Inc/复制子分型，数据存 CNB（PRJCA045552）而非 NCBI/ENA"),
    "42014746": dict(  # Fiamenghi 2026 = Author Correction 勘误
        habitat_and_n="未取到正文：该 PMCID 对应 Author Correction 勘误（仅题录+勘误说明）；原始研究见 PMID 41253804（Fiamenghi 2025）行",
        fitness="低——本条为勘误而非正文；真正的全球土壤质粒组资源数据在 PMID 41253804 行：Zenodo 10.5281/zenodo.15042296 + github GSPR"),
}

rows = []
for pm, p in sorted(pool.items()):
    pmc = p.get("pmcid_epmc", "")
    if not pmc:
        continue
    files = list(RAW.glob(f"{pmc}_*.xml"))
    if not files:
        continue
    r = extract(pm, pmc, p, files[0].read_bytes())
    r.update({k: v for k, v in OVERRIDES.get(pm, {}).items()})
    rows.append(r)

cols = ["pmid", "pmcid", "first_author_year", "typing_tools", "data_accessions", "supp_typing_table", "habitat_and_n", "fitness"]
with open(B / "02_tables" / "paper_data_accessions.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    for r in rows:
        w.writerow(r)
print(f"paper_data_accessions.csv 已写入 {len(rows)} 行")

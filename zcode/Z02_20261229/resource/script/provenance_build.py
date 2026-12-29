# -*- coding: utf-8 -*-
"""provenance_build.py — Z02-PROV 汇总：解析 B\\00_raw_original\\Z02-PROV\\ 内的
抓取原文 + 逐条表 genbank_strict_96.csv，生成 B\\02_tables\\provenance_C04_C657.csv。

组 (a)：中山大学公共卫生学院 18 条闭合大肠杆菌质粒（PX 系列接合转移子）
组 (b)：英国 APHA BioProject PRJNA1289657 的 5 条 WGS 质粒 contig（JBREG 系列）
仅读已有文件与 Z02-PROV 抓取原文，写唯一输出 provenance_C04_C657.csv（UTF-8 BOM）。
"""
import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path(r"<本地路径>")
RAW = BASE / "00_raw_original" / "Z02-PROV"
STRICT = BASE / "02_tables" / "genbank_strict_96.csv"
OUT = BASE / "02_tables" / "provenance_C04_C657.csv"

GROUP_A = ["PX560794", "PX560795", "PX560796", "PX560797", "PX560799",
           "PX560801", "PX560803", "PX560863", "PX560865", "PX560866",
           "PX560917", "PX560922", "PX560924", "PX560925", "PX560927",
           "PX560932", "PX651469", "PX651722"]

PAPER_A = {"pmid": "41868360", "doi": "10.3389/fmicb.2026.1699056",
           "pmcid": "PMC12999957", "journal": "Front Microbiol 2026",
           "title": "A hidden reservoir of antibiotic resistance genes: transferable plasmids in community air and wastewater"}
PAPER_B = {"pmid": "42412100", "doi": "10.1099/mgen.0.001775",
           "pmcid": "PMC13341076", "journal": "Microb Genom 2026",
           "title": "Stabilizing features of cefotaximase harbouring plasmids enable persistence in UK livestock"}

MONTHS = {"Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
          "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"}


def norm_date(text):
    """02-Feb-2023 / February 2, 2023 / April 2, 2023 -> 2023-02-02 等。"""
    m = re.search(r'(\d{1,2})-([A-Z][a-z]{2})-(\d{4})', text)
    if m:
        return f"{m.group(3)}-{MONTHS.get(m.group(2), m.group(2))}-{int(m.group(1)):02d}"
    m = re.search(r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*(\d{4})', text)
    if m:
        mi = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"].index(m.group(1)) + 1
        return f"{m.group(3)}-{mi:02d}-{int(m.group(2)):02d}"
    return ""


def parse_groupA_live_gb():
    """解析现行 GenBank 全文（efetch_nucleotide_groupA_closed18.txt）。"""
    gb = (RAW / "efetch_nucleotide_groupA_closed18.txt").read_text(encoding="utf-8", errors="replace")
    chunks = gb.split("LOCUS       PX")[1:]
    out = {}
    for ch in chunks:
        acc = "PX" + ch.split()[0]
        if acc not in GROUP_A:
            continue
        ver = re.search(r"VERSION\s+(\S+)", ch)
        defn = re.search(r"DEFINITION\s+(.+?)\n", ch)
        plas = re.search(r'/plasmid="([^"]+)"', ch)
        cdate = re.search(r'/collection_date="([^"]+)"', ch)
        note = re.search(r'/note="([\s\S]*?)"', ch)
        asm = re.search(r'Assembly Method\s+::\s+([^\n]+)', ch)
        tech = re.search(r'Sequencing Technology\s+::\s+([^\n]+)', ch)
        note_txt = " ".join(note.group(1).split()) if note else ""
        # 生境判定：note 中 "from/isolated from ... wastewater/air"
        if re.search(r'\bair\b', note_txt):
            hab = "air"
        elif re.search(r'wastewater', note_txt):
            hab = "wastewater"
        else:
            hab = ""
        date = norm_date(cdate.group(1) if cdate else "") or norm_date(note_txt)
        out[acc] = {
            "version": ver.group(1) if ver else "",
            "definition": defn.group(1).strip() if defn else "",
            "plasmid": plas.group(1) if plas else "",
            "collection_date_qualifier": cdate.group(1) if cdate else "",
            "note": note_txt,
            "habitat": hab,
            "collection_date": date,
            "assembly": asm.group(1).strip() if asm else "",
            "tech": tech.group(1).strip() if tech else "",
            "has_dblink": "DBLINK" in ch,
        }
    return out


def parse_groupB_biosample():
    """解析 (b) 组 3 个 BioSample XML 属性。"""
    root = ET.fromstring((RAW / "efetch_biosample_groupB_3.xml").read_bytes())
    out = {}
    for bs in root.iter("BioSample"):
        acc = bs.get("accession")
        attrs = {}
        for att in bs.iter("Attribute"):
            key = att.get("harmonized_name") or att.get("attribute_name") or ""
            attrs[key] = (att.text or "").strip()
        links = [lp.get("label") or (lp.text or "").strip() for lp in bs.iter("Link")
                 if lp.get("target") == "bioproject"]
        desc_el = bs.find(".//Description")
        desc = " ".join("".join(desc_el.itertext()).split()) if desc_el is not None else ""
        out[acc] = {"attrs": attrs, "bioproject_links": links, "desc": desc}
    return out


def load_strict_rows():
    with open(STRICT, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    ga = parse_groupA_live_gb()
    gb_bs = parse_groupB_biosample()
    strict = load_strict_rows()

    # 索引：原始 accession -> 该 accession 的全部 Z02 行（原版 + RefSeq 副本）
    by_acc = {}
    for r in strict:
        by_acc.setdefault(r["GenBank原始accession"], []).append(r)

    rows = []
    # ---------------- 组 (a) ----------------
    for acc in GROUP_A:
        m = ga[acc]
        recs = by_acc.get(acc + ".1", [])
        zids = ";".join(r["Z02记录ID"] for r in recs)
        refseq = ";".join(r["RefSeq副本accession"] for r in recs if r["RefSeq副本accession"])
        plas_name = ";".join(sorted({r["plasmid名"] for r in recs}))
        hab_cn = {"wastewater": "社区污水", "air": "社区空气"}.get(m["habitat"], m["habitat"])
        note = (f"外源接合捕获转移子质粒：受体菌E. coli CV601（GFP标记），{hab_cn}来源（GenBank /note 原文），"
                f"中山大学公共卫生学院+广州疾控研究；组装 {m['assembly']}，{m['tech']} 测序；"
                f"GenBank记录无DBLINK（无BioSample/BioProject）；论文数据可用性清单含本登录号"
                f"且Europe PMC全文索引命中18/18")
        if m["collection_date_qualifier"]:
            note += "；日期取自 /collection_date"
        else:
            note += "；日期取自 /note 文本"
        rows.append({
            "登录号accession": m["version"] or acc,
            "BioSample": "",
            "BioProject": "",
            "BioSample内host": "无BioSample（接合受体菌E. coli CV601）",
            "isolation_source": f"{hab_cn}（据记录/note推断；qualifier未填）",
            "collection_date": m["collection_date"],
            "geo": "中国广州（据/note与论文推断；qualifier未填）",
            "论文PMID": PAPER_A["pmid"],
            "论文DOI": PAPER_A["doi"],
            "证据等级": "明确",
            "备注": note,
            "Z02记录ID": zids,
            "plasmid名": plas_name,
            "宿主organism": "Escherichia coli",
        })

    # ---------------- 组 (b) ----------------
    # 论文 Table 1 核对的菌株背景：strain -> 动物/年份/材料
    t1 = {"2017ESBL-342": "猪，2017年，盲肠（caecal），MLST 710，blaCTX-M-32（论文Table 1行）",
          "LREC4557": "牛（beef零售肉），2019年，MLST 117，blaCTX-M-14（论文Table 1行）",
          "LREC5338": "火鸡（turkey零售肉），2020年，MLST 1163，blaCTX-M-15（论文Table 1行）"}
    for r in strict:
        acc0 = r["GenBank原始accession"]
        if not acc0.startswith("JBREG"):
            continue
        acc = acc0  # JBREGC010000004.1
        bs = r["BioSample"]
        info = gb_bs.get(bs, {"attrs": {}, "bioproject_links": []})
        a = info["attrs"]
        strain = a.get("strain", "")
        host = a.get("host", "")
        bp = r["真实BioProject"] or ";".join(info["bioproject_links"])
        rows.append({
            "登录号accession": acc0,
            "BioSample": bs,
            "BioProject": bp,
            "BioSample内host": f"{host}（source_type={a.get('source_type','')}，purpose={a.get('purpose_of_sampling','')}）",
            "isolation_source": f"missing（BioSample字面值；One Health Enteric动物监测样本）",
            "collection_date": a.get("collection_date", r["collection_date"]),
            "geo": a.get("geo_loc_name", ""),
            "论文PMID": PAPER_B["pmid"],
            "论文DOI": PAPER_B["doi"],
            "证据等级": "明确",
            "备注": (f"APHA全国牲畜/肉品AMR监测分离株 {strain} 的WGS质粒contig；{t1.get(strain, '')}；"
                     f"BioSample→PRJNA1289657→论文标题一致（APHA，Microb Genom 2026）；"
                     f"论文Data Summary列明JBREGC-JBREGH WGS master区段"
                     + ("；菌株名字符串LREC4557未被EPMC全文索引，判定依据Table 1行+master+BioSample三方一致"
                        if strain == "LREC4557" else "")),
            "Z02记录ID": r["Z02记录ID"],
            "plasmid名": r["plasmid名"],
            "宿主organism": r["宿主organism"],
        })

    cols = ["登录号accession", "BioSample", "BioProject", "BioSample内host", "isolation_source",
            "collection_date", "geo", "论文PMID", "论文DOI", "证据等级", "备注",
            "Z02记录ID", "plasmid名", "宿主organism"]
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"written {OUT}  rows={len(rows)}  (A=18, B=5)")


if __name__ == "__main__":
    main()

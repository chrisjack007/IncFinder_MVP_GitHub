# Z02 重点论文笔记（paper_notes.md）

生成时间：2026-12-29；撰写依据：`00_raw_original/Z02-LIT/PMC_epmc/` 全文 XML 精读 + `02_tables/paper_data_accessions.csv` + NCBI 探针（`02_tables/bioproject_probe.csv`）。全文均未去掉参考文献；编号一律以正文数据可得性声明为准。7 篇重点论文全文均已取到（无"未取到"条目）。

## 1. Tyrrell 2025（PMID 39900801，PMC11790903）— 粪肥-草地-土壤 E. coli 基因组
- **分型工具**：platon v1.5（染色体/质粒序列划分）+ ABRicate + PlasmidFinder 数据库做复制子分型；共鉴定 23 种质粒复制子类型，正文逐型对应质粒组 PG1A/1B/1C、PG2–PG5。
- **数据在哪**：GenBank BioProject **PRJNA1080214**（基因组组装），SRA **SRP491607**（读段）；46 株 E. coli 全部测序并提交 GenBank。
- **生境与样本结构**：爱尔兰农业试验田；猪/牛粪肥 n=21、施肥草场 n=14（未施肥草场 0 株）、土壤（未施肥 n=9、施猪粪 n=2 等），时间点 T1/T3/T7；补充表（SI Table PlasmidFinder）给出全部菌株复制子分型结果。
- **能否反查带分型的质粒记录**：分离株基因组走 GenBank 直提；nuccore 探针 `PRJNA1080214[BioProject]`（探针 nuccore=46 / plasmid=0，见 bioproject_probe.csv），46 条记录与 46 株基因组对应，但质粒序列未以 plasmid[Title] 独立成条（嵌在 WGS/染色体记录内），按标题反查质粒记录受限；SRP491607 用 [BioProject] 字段探针为空（SRP 是 SRA study 号，非 BioProject 号）；可改走 SRA 读段或 GenBank flatfile 内的 plasmid 部分提取。综合适配度：高（环境/农业来源 + PlasmidFinder 分型 + 基因组公开），但 nuccore 反查需绕行。

## 2. He 2026（PMID 41572348，PMC12825282）— 欧洲城市水系统质粒组
- **分型工具**：Plaspline 流水线内嵌 MOB-suite v2.0.1 的 MOB-recon + MOB-typer 模块，对宏基因组 contig 和分离质粒分类并找 rep/mob/oriT；结果句提到质粒分属 670 个 rep-group，最普遍 IncP。
- **数据在哪**：ENA BioProject **PRJEB85938**（shotgun 宏基因组 + plasmidome 测序读段）；人工核校的非冗余质粒目录在 Zenodo **10.5281/zenodo.13143815**（FASTA 级质粒序列，未进 GenBank）。
- **生境与样本结构**：丹麦、西班牙、英国三城市污水系统（UWS）78 样本（UK 24 / SP 24 / DK 30），冬夏两航次；采样点覆盖下水道污水、污水处理厂进出水、活性污泥池（DK/SP）与生物滤池（UK）；721 个 MAG 中 377 个带 ARG。
- **能否反查带分型的质粒记录**：nuccore 探针 `PRJEB85938[BioProject]`（探针 total=0 / plasmid=0，bioproject_probe.csv）——ENA 项目在 NCBI nuccore 无镜像记录，质粒序列本体只在 Zenodo；反查质粒记录需从 Zenodo 目录直接下载并用 MOB-typer 输出（rep-group/IncP 等）对照，不能走 NCBI。综合适配度：高（典型城市污水环境 + MOB-typer 分型 + 质粒目录公开），但反查入口在 Zenodo 而非 NCBI。

## 3. Sauerborn 2026（PMID 41678256，PMC12900256）— 医院碳青霉烯耐药质粒动力学
- **分型工具**：MOB-suite v3.1.8（contig 功能注释）+ MOB-typer（移动性与 mob/oriT/MPF 判定）；确认 IncN 质粒与 OXA-48/KPC 语境。
- **数据在哪**：BioProject **PRJNA1297122**；SRA 读段 SRR34727947–59（13 个 run）；6 个 C. freundii ST91 基因组 Biosample SAMN50449475–80；**全部 IncN 质粒序列单独公开在 figshare 10.6084/m9.figshare.30519272**。
- **生境与样本结构**：医院场景为主：13 株耐碳青霉烯 Citrobacter（患者源 n=10、水槽/淋浴排水沟 n=3）；讨论背景含 33 临床 + 4 环境（污水、医院排水沟、河水、废水）样本；研究本身另纳入 2,028 个公共 C. freundii 组装（过滤后 1,861）。
- **能否反查带分型的质粒记录**：nuccore 探针 `PRJNA1297122[BioProject]`（探针 total=10 / plasmid=0，bioproject_probe.csv）——有记录（读段/组装）但标题无 plasmid；IncN 质粒序列在 figshare，不在 GenBank。综合适配度：中（分型+数据全公开，但以临床/医院排水为主，环境来源占比小）。

## 4. Serna 2025（PMID 41065360，PMC12607884）— 西班牙兽医医院 armA-IncR 质粒播散
- **分型工具**：PlasmidFinder（库版本 2023-01-18，覆盖 90%/一致性 90% 阈值）+ MOB-typer（MOB-suite 3.1.8）判移动性；全部 IncR 质粒判为 mobilizable（有 oriT）。
- **数据在哪**：BioProject **PRJNA1256697**（全部测序数据公开）；单株 accession 列于补充表 S1；19 株 Illumina + 17 株 Nanopore 长读测序；背景对照用 Pathogenwatch 西班牙 E. hormaechei ST171（n=6）与 K. pneumoniae ST11（n=514）。
- **生境与样本结构**：兽医教学医院（马科）：2011–2020 临床分离 789 株回顾筛查；环境采样覆盖 3 个马厩（A/B/C）的水槽、地面、食槽、粪肥收集器，环境株含 E. hormaechei ST1119 n=7、ST3024 n=3 等；armA 携带者跨物种（K. pneumoniae ST11、E. hormaechei、C. freundii、Mixta calida）。
- **能否反查带分型的质粒记录**：nuccore 探针 `PRJNA1256697[BioProject]`（探针 total=22 / plasmid=0，bioproject_probe.csv）——记录在但无独立 plasmid 标题条目；IncR 分型表在补充表（S1 元数据 + 正文分型叙述）。综合适配度：中（动物医院"环境表面"来源 + PlasmidFinder/MOB-typer 双分型 + SRA 公开；非自然生态，反查走 SRA/Pathogenwatch 更顺）。

## 5. Pacheco-Acosta 2025（PMID 40862153，PMC12375680）— 极端嗜酸菌 F. caldus 质粒与防御系统
- **分型工具**：无 MOB-suite/PlasmidFinder/COPLA 等标准 Inc 分型；自建 Rep1–Rep5 复制子标记蛋白体系（replicon 分型，非 Inc 体系），质粒 contig 按基因内容+CD-HIT 聚类判定。
- **数据在哪**：BioProject **PRJNA914835**（本研究新测宏基因组）；GenBank 公共基因组 n=17 + MAG n=9；figshare 全套中间产物：质粒 contig 鉴定 **10.6084/m9.figshare.29481323.v4**、基因组/MAG/宏基因组 29481266.v3、抗 MGE 防御系统 29481206.v2、系统发育 29429270.v4 / 29546288 / 29546420；补充表 S1 给出全部基因组与元数据。
- **生境与样本结构**：安第斯 Copahue-Caviahue 火山系统的酸性生境：地热泉、火山河流（RAS-CC）、酸性矿坑排水（AMD）、生物浸出工程系统；水样 8 μm 预滤（颗粒附着）/0.22 μm 滤膜收集；样本结构按质粒组给出（pTC-F14 组 n=5、pAca1.1 组 n=13、pLAtc2 n=2 等），含 1 个污泥宏基因组。
- **能否反查带分型的质粒记录**：nuccore 探针 `PRJNA914835[BioProject]`（探针 total=4 / plasmid=0，bioproject_probe.csv）——只有少量宏基因组读段记录；质粒 contig 本体清单在 figshare（可直接下载），Rep 分型体系与 IncFinder 的 Inc 分型不可直接对齐。综合适配度：中（典型环境生境 + 数据全公开，但分型体系非 Inc/标准复制子命名）。

## 6. Debroas 2025（PMID 40108678，PMC11921664）— 全球元质粒组（metaplasmidome）
- **分型工具**：PlasFlow + PlasClass 判质粒序列，ViralVerify 去病毒，MOB-suite（含 MOB-typer 语境）做归属与分型；从 15,023 个宏基因组（985.1 Gb 组装数据）回收 16,836,376 条质粒样序列（PLS）。
- **数据在哪**：自有数据编号不是 BioProject——全部结果集在 Zenodo v2 **10.5281/zenodo.14713180**（含 PLS 序列与元数据）；分型数据库在 github（meb-team/PlasSuite）；**Supplementary Table 5 = 全部数据 accession number + 元数据（12,833 个宏基因组实验，27 类生态/9 大生物群）**；人肠道部分另引 gmrepo 数据库。
- **生境与样本结构**：公共数据再分析，覆盖人肠道/口腔、废水处理厂（WWTP，质粒占比最高档）、海洋（质粒占比仅 1%）、土壤、淡水沉积物、冰川、反刍动物等全球生态；ARG 占 PLS 基因的 2.44%。
- **能否反查带分型的质粒记录**：无自有 BioProject，NCBI 探针不适用（数据为对公共项目的再分析）；Supplementary Table 5 可把每个 PLS 映射回原始 SRA/ENA 项目，再逐项目反查；质粒本体序列从 Zenodo 直接可得。综合适配度：中（生境覆盖最广、序列体量最大，但 Inc 分型粒度有限（正文仅讨论 IncP/IncPromA 型 BHR），且数据在 Zenodo/再分析层，非直接 GenBank 记录）。

## 7. Mao 2026（PMID 42294728，PMC13340213）— 近岸颗粒附着细菌质粒多样性
- **分型工具**：geNomad（质粒判定：>1 kb 环形序列 + 非环形 contig 双筛查，FDR<0.05，直接末端重复）；PTU 聚类（95% 核苷酸一致性 / 80% 覆盖度）；无 Inc/复制子分型工具；3,881 个质粒 → 1,046 个 PTU，多数非可移动（947），PA 组富集多功能与接合型质粒。
- **数据在哪**：中国国家生物信息中心 CNB BioProject **PRJCA045552**（全部原始测序数据，非 NCBI/ENA 体系）；补充材料为 Fig. S1–S10 + Table S1（Table S1 是生物膜基因清单，非质粒分型表）。
- **生境与样本结构**：南海珠江口（PRE）与大亚湾（DYB）两个受人类活动影响的近岸生态系统；2024 年 12 月枯水期两个航次；54 个宏基因组样本，分颗粒附着（PA）与游离（FL）两组；提取阴性对照 n=6 因质控失败未测序。
- **能否反查带分型的质粒记录**：PRJCA045552 不属 NCBI BioProject，探针 `PRJCA045552[BioProject]`（total=0 / plasmid=0，bioproject_probe.csv）证实 NCBI 侧无记录；质粒序列需走 CNB 获取；geNomad 输出无 Inc 分型。综合适配度：低-中（近岸海洋环境典型、样本结构清晰，但无 Inc 分型且数据在国内库，反查链路最长）。

---
**横向小结**：7 篇中"环境来源 + Inc/复制子分型 + 序列公开"三要素同时满足且 NCBI 侧可反查度最高的是 Tyrrell 2025（GenBank 直提，但质粒记录嵌于 WGS，需按项目枚举而非 plasmid[Title]）；数据目录最干净的是 He 2026（Zenodo 质粒目录 + PRJEB85938 读段）；体量与生态覆盖最大的是 Debroas 2025（Zenodo + Supplementary Table 5 映射回原始项目）。

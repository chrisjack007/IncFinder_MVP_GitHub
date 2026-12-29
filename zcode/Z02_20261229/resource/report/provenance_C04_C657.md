# provenance_C04_C657 — 两组质粒记录来源追查（Z02-PROV）

追查日期：2026-12-29（北京时间）。数据集：Resource_delivery_20261229_Z02，逐条表 `02_tables/genbank_strict_96.csv`。逐条结果见 `02_tables/provenance_C04_C657.csv`（23 行 = (a) 组 18 条 + (b) 组 5 条）。全部 40 次网络请求的原文与台账在 `00_raw_original/Z02-PROV/` 与 `01_metadata/transfer_provenance.jsonl`。

## 一、结论

1. (a) 组 18 条闭合大肠杆菌质粒（<登录号>、799、801、803、863、865、866、917、922、924、925、927、932、<登录号>、<登录号>）来自一项广州社区污水与社区空气的可转移耐药质粒捕获研究：Luo Xinru（骆欣如，音译）等，中山大学公共卫生学院第一作者与通讯单位、广州市疾控中心合作，"A hidden reservoir of antibiotic resistance genes: transferable plasmids in community air and wastewater"，Frontiers in Microbiology，2026-03-05 发表，PMID 41868360，DOI 10.3389/fmicb.2026.1699056，PMCID PMC12999957。论文标题与每条 GenBank 记录 REFERENCE 1 标题逐字一致。
2. (a) 组生境是中国广州的社区污水（15 条）与社区空气/气溶胶（3 条：<登录号>、<登录号>、<登录号>）。研究在广州 9 个区连续采样 8 个月，采样点刻意避开医院、养殖场和污水处理厂，共 160 份环境样本、33 份（20.6%）接合阳性、78 个转移子、40 个质粒型。能算环境样本，但要注意技术性质：序列不是直接来自环境分离株或宏基因组，而是 GFP 标记的质粒清除受体菌 E. coli CV601 与环境样本共培养后挑出的接合转移子（外源质粒捕获，exogenous capture）。归类建议写作"环境来源质粒（外源接合捕获转移子）"，与直接环境分离的质粒区分。
3. (a) 组分型工具（论文正文 3.2 节）：质粒复制子/Inc 型先用 MOB-recon（文中两处分别写 v3.15 与 v3.19）初筛，不能注释的再用 PLSDB 数据库（v.2023_11_03_v2，阈值 ≥0.99 identity、≤0.1 E-value）兜底；组装用 Unicycler v0.5.0 + SPAdes v3.15.5 混合组装，测序为 MGI 短读（28 个代表株加长读）。毒力基因用 VFDB。
4. (a) 组论文有分型表：正文 Table 1 即"78 个转移子中 40 个质粒的 Inc 型分布"（按污水/空气分列）；另有补充表 S1（17 种抗生素 AST）、S2（表型-基因型一致性）、S3（毒力谱）、S4 与补充图 S1，在线挂在 Frontiers 文章页。数据可用性声明逐条列出全部 40 个 GenBank 登录号，本组 18 条全部在内。
5. (b) 组 5 条 WGS contig（<登录号>、<登录号>、<登录号>）来自英国 APHA（Animal and Plant Health Agency）一项头孢酶（CTX-M）质粒稳定性研究：Duggett N 等，"Stabilizing features of cefotaximase harbouring plasmids enable persistence in UK livestock"，Microbial Genomics，2026-07-01 发表，PMID 42412100，DOI 10.1099/mgen.0.001775，PMCID PMC13341076，全体作者均为 APHA。BioProject PRJNA1289657 的标题与论文标题一致、注册机构为 APHA、提交 2025-07-10，即论文主数据项目。
6. (b) 组生境是英国全国牲畜/肉品 AMR 监测的动物与食品链样本，不是环境样本：BioSample 描述为 "One Health Enteric sample"，source_type=animal、purpose_of_sampling=National surveillance、isolation_source 字面值 missing。三个宿主菌株为 2017ESBL-342（猪盲肠，2017，MLST 710，blaCTX-M-32）、LREC4557（牛来源零售牛肉，2019，MLST 117，blaCTX-M-14）、LREC5338（火鸡零售肉，2020，MLST 1163，blaCTX-M-15），均与论文 Table 1 行一致。研究按 One-Health 分类属"动物/食品储库"，不建议计入环境样本。
7. (b) 组分型工具（论文方法节）：MLST 用 SRST2 v0.2.0；AMR 基因用 APHA SeqFinder v4.0.6 与 Abricate v1.0.1；Inc 型为 APHA 自有流程（正文未见 PlasmidFinder 字样）加 MOB-suite 判断移动性与宿主范围、IncI1 加做 pMLST；组装 SPAdes v3.11.1 + Unicycler v0.4.8（43 株加 Nanopore 长读）。我们 5 条 contig 的 Inc 标注（IncFIB/IncX1/IncR）是提交方写在 GenBank DEFINITION/plasmid 限定符里的，不是 IncFinder 类工具输出。
8. (b) 组论文有分型表：Table 1 逐株列出 plasmid type、Inc type、blaCTX-M 基因、是否环化、大小、接合性、宿主范围、动物、年份、材料、MLST、pMLST、WGS master 登录号；Table S1 给出全数据集 Inc 型统计（IncF 83.9%、IncI1 67%、Col 65.9%、IncX 17.55%）；另有 Table S3（短读数据登录号）等共 3 个补充表和 1 个补充图。论文深挖对象只是 IncI1/blaCTX-M 组合，本组 5 个质粒（IncFIB/IncX1/IncR）属其"全数据集 Inc 型普查"部分而非深挖子集。

## 二、证据

(a) 组（每条记录证据等级：明确）：
1. 现行 GenBank 记录（efetch db=nucleotide，2026-12-29 抓取）REFERENCE 1 标题 = 论文标题，作者 Luo,X.，投稿单位即中山大学公共卫生学院（提交 2025-09-30）；记录 0 处 DBLINK，确认无 BioSample、无 BioProject。
2. 每条记录 source 特征 /note 原文写明 "conjugation transconjugant purified from E. coli CV601 from wastewater/air in China on ..."，给出宿主菌、生境与日期（2023-02-02、2023-04-02、2023-05-02）；组装方法 MGI + Unicycler v0.5.0/SPAdes v3.15.5 与论文方法一致。
3. Europe PMC 全文索引逐登录号检索：18/18 全部命中且只命中 PMID 41868360 一篇；论文数据可用性声明逐字列出含本组 18 条在内的 40 个 PX 登录号。
4. CV601 备选 BioProject 排查：esearch db=bioproject 命中 3 条（PRJNA1177250 为德国 Max Rubner-Institut 零售豆芽研究、PRJNA832160 为 E. coli K-12 CV601 转移子、PRJNA299490 为 GenomeTrakr SDSU），均与本组无关，佐证本组确实没有注册 BioProject。

(b) 组（每条记录证据等级：明确）：
1. efetch db=biosample（SAMN49890915/19/20）：属性给出 host（pig/cow/turkey）、collection_date（2017/2019/2020）、geo_loc_name=United Kingdom、collected_by=APHA、isolation_source=missing、source_type=animal、purpose_of_sampling=National surveillance、strain，且都带 PRJNA1289657 项目链接。
2. efetch db=bioproject PRJNA1289657：标题 "Stabilising features of cefotaximase harbouring plasmids enables persistence in UK livestock" 与论文标题逐字一致（仅 harbouring/enable 单复数差异），描述即论文摘要，机构 Animal and Plant Health Agency，提交 SUB15450360（2025-07-10）。
3. Europe PMC：菌株名 "LREC5338" 与 "2017ESBL-342" 各自唯一命中 PMID 42412100；论文 Data Summary 写明 "Assembled chromosomal and plasmid sequence accessions are <登录号>-<登录号>, <登录号>-<登录号> and <登录号>-<登录号>"，覆盖本组 5 条 contig 所属的 WGS master 区段；短读数据在 PRJEB34493、PRJEB67810、PRJEB89252。
4. 论文全文 Table 1 逐株核对：2017ESBL-342 行（猪、2017、caecal、MLST 710，master <登录号>）、"4557" 行（beef、2019、MLST 117，master <登录号>）、LREC5338 行（turkey、2020、meat、MLST 1163，master <登录号>），与三条 BioSample 的 host/year 完全对应。PRJNA1289657 直接检索 0 命中（论文未引用该项目号），关联靠标题一致 + 机构一致 + 菌株行三重交叉。

## 三、不确定处

1. (a) 组 GenBank 记录本身无 BioSample/BioProject（无 DBLINK），CSV 中这两列留空是数据源状态而非遗漏；论文也只把数据挂 GenBank 登录号，不提供 SRA/项目号。
2. (a) 组生境与日期部分来自 /note 自由文本而非受控字段：<登录号>、<登录号>、<登录号> 缺 /collection_date 限定符，日期从 note 解析（脚本已统一为 YYYY-MM-DD）；"广州"只在论文里，记录只写 "China"。geo 列的"中国广州"对 qualifier 层面属推断。
3. (a) 组 mob_recon 版本号在论文中两处不一致（3.2 节 v3.15，另一处 v3.19），PLSDB 阈值声明完整；这不影响 Inc 分型结论，但如需精确复刻其流程需选一个版本。
4. (a) 组论文 40 个质粒对应 40 个登录号，本 96 条表只收了 18 条；其余 22 条（<登录号>、<登录号>、<登录号>/923/926/928/933-936、<登录号>、<登录号>、<登录号>、<登录号> 等）未纳入本批，溯源结论可直接外推。
5. (b) 组 "LREC4557" 字符串未被 Europe PMC 全文索引（Table 1 行在全文 XML 里被压平为 "4557"），该 contig 的论文归属由 BioSample→PRJNA1289657→标题一致 + Table 1 行 + Data Summary 的 JBREGD master 三方交叉判定，置信度仍是明确级，只是字符串级检索不命中。
6. (b) 组 isolation_source 是提交方字面值 "missing"，空间分辨率只有国家级（United Kingdom）；动物/材料信息（猪盲肠、牛肉、火鸡肉）以论文 Table 1 为准。
7. (b) 组论文只深挖 IncI1，本组 5 个非 IncI1 质粒的 Inc 标注（IncFIB/IncX1/IncR）未在正文表格逐条展开，全数据集 Inc 型只以 Table S1 统计形式出现；若需逐 contig 核对，要下载 Microb Genom 补充表（本次未下载补充表文件本体）。
8. 论文 A 于 2026-03-05 发表、记录 2026-02 首次公开，时间顺序自洽；论文 B 2026-07-01 发表晚于 WGS 提交（2025-08/10），也自洽，无时间矛盾。

## 四、下一步建议

1. IncFinder_Reliability 计数口径建议：把 (a) 组标为"环境样本（外源接合捕获转移子，受体 CV601）"，(b) 组标为"动物/食品监测样本（非环境）"；若做环境子集分析，(a) 组 18 条计入、(b) 组 5 条排除。
2. 如需复刻 (a) 组分型，按论文配置 MOB-recon + PLSDB（阈值 ≥0.99 identity、≤0.1 E-value）；复刻 (b) 组 Inc 标注建议用 PlasmidFinder/MOB-suite 对照 APHA 提交的 DEFINITION 标注，并核对与 IncFinder21 类的映射是否一致。
3. 需要逐株级 Inc 标注核对时，下载论文 B 的补充表（Microb Genom 在线 Supplementary，Table S1/S3）与论文 A 的补充表 S1-S4（Frontiers 文章页），与 `provenance_C04_C657.csv` 的 Inc 列做比对。
4. (a) 组若后续补投 BioSample/SRA，可再跑一次 `script/provenance_fetch.py` 刷新 DBLINK 状态；台账脚本每次运行自动追加 jsonl，间隔 ≥1.5 秒。
5. 同批 APHA Thirsk 的 10 条闭合质粒（<登录号>-<登录号> 区段，`genbank_strict_96.csv` 内提交者 "Bacteriology, APHA, Thirsk"）按论文 Data Summary 同属 PMID 42412100，可按同样方式补一条溯源（本次任务范围外，未逐条展开）。

## 五、请求与产物清单

1. 网络请求共 40 次：39 次成功（HTTP 200），1 次失败（epmc_acc_PX560796，code=0，瞬时网络错误，间隔后重试成功并单列台账行 epmc_acc_PX560796_retry）；相邻请求最小间隔 2.0 秒（阈值 1.5 秒），累计下载 4,020,827 字节；全部请求逐条记录于 `01_metadata/transfer_provenance.jsonl`（40 行，含 dataset=Z02-PROV、完整 URL、endpoint、北京时间、status、code、bytes、sha256、note）。
2. 原始响应 39 个文件保存在 `00_raw_original/Z02-PROV/`（NCBI efetch 核苷酸 3.5 MB 全文、BioSample XML、BioProject XML、esearch/esummary JSON、Europe PMC 检索 JSON 29 份、两篇论文 core JSON 与 PMC 全文 XML）。
3. 使用的脚本（均在 `script/`，可直接用 `python -I` 复跑）：`provenance_fetch.py`（NCBI+Europe PMC 主抓取 12 请求）、`provenance_fetch_paper.py`（论文 core/逐登录号定位 24 请求）、`provenance_fetch_fulltext.py`（PMC 全文 2 请求）、`provenance_fetch_bp.py`（候选 BioProject 1 请求）、`provenance_build.py`（汇总生成 CSV，纯本地无网络）。首次 <登录号> 失败后的重试为一次性内联执行，已记入台账。
4. 产出：`02_tables/provenance_C04_C657.csv`（23 行，UTF-8 BOM）；本报告 `report/provenance_C04_C657.md`。

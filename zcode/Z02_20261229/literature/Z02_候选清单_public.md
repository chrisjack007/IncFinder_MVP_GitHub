# Z02 候选清单：带作者 Inc 分型、序列公开、2025 年后首次公开的环境质粒

2026-12-29 22:35 ｜ ZCode 独立下载方批次 ｜ 主审 `_2` 独立验收前的工作稿

**结论。** 公开库里"作者标了 Inc 类型 + 环境来源 + 2025 年后首次公开"的质粒记录是零散的 AMR 监测副产品。GenBank 线按严格口径得到 96 条记录，去重后 61 条序列（闭合 35、WGS contig 17、其他 9），聚成 2 个同源多生境项目（巴西 Ribeirão Preto，医院原污水 vs 污水处理厂，各 1 株菌）和 4 个单一来源的小组，另有 18 条来源待追的闭合序列。61 条已在 GX 上以默认参数跑完 `incfinder predict`（weighted + direct）：weighted 预测 59 条、跳过 2 条，direct 预测 3 条、跳过 58 条（56 条超过 10 kb、2 条简并码），两种模式不共用分母；以作者标注为真值（分母 59，仅 weighted），一致 27 条（含 IncF 家族级 8 条）、多报 20、漏检 11，类别级召回 0.83、精确率 0.55，误差集中在 IncF 复制子组合的过度报告。文献线 75 篇题录已取，56 篇有开放全文，已取 24 篇并扫描。要凑 5 组"符合要求"，GenBank 线能稳给出 2–3 组，其余要靠文献线的 BioProject 反查。

## 检索口径

| 线 | 查询 | 命中 | 已取件 |
|---|---|---:|---|
| GenBank `nuccore` | `plasmid[Title]` + Inc 类型词（31 个）+ 环境词（30 个）+ `PDAT 2025-01-01..3000` | 525 | gb 126 MB + fasta 61 MB，14 次请求全部成功 |
| GenBank 子集 | 上述 + `"complete sequence"[Title]` | 432（525 的子集） | 同上 |
| PubMed | 质粒 + 分型工具 + 环境词 + `2025:2026[dp]`（三组） | 75 篇 | 题录与摘要 75 篇；开放全文 56 篇可取，已取 24 篇并扫描（Europe PMC 限速，分批续取） |
| PLSDB | 最新版本核对 | 仍为 2024_05_31_v2 | 项目已持有，2025 年只更新网页，排除 |

**严格分型口径。** 只认三处显式标注：DEFINITION 里的 `IncX3`、`/note` 里的 "incompatibility group"、COMMENT 里的 MOB-SUITE / PlasmidFinder 结果。`/product="IncF plasmid conjugative transfer protein"` 是 PGAP 自动注释的基因产物通用名，不计分型。525 条里 96 条过严格口径，95 条只有产物名。

**查重口径。** 用 E-utilities `esummary` 的 `CreateDate`（首次公开日期），不用 PDAT。PDAT 是最新发布日期，老记录改一版就会变成 2025。WGS contig 归并到主记录查。

**序列去重口径。** 96 条记录里原始 GenBank 记录与 RefSeq `NZ_` 副本各算一条，预测输入取原始记录优先，再按序列 MD5 去重，得 61 条。本文以下条数均为去重后的序列数。

## 已确认的查重事实

| 对象 | 条数 | 首次公开 ≥2025 | 首次公开 ≤2024 | 在 PLSDB 2024-05-31 |
|---|---:|---:|---:|---:|
| Z01-NCBIP-E（另一会话的批次） | 478 | 478 | 0 | 0 |
| Z02 严格分型 96 条记录 | 96 | 96 | 0 | 0 |
| Z02 去重后预测输入 | 61 | 61 | 0 | 0 |
| Z02 全部 525 条 | 525 | 518 | 7（美国临床 Citrobacter，剔除） | 0 |

Z01 作为新来源是干净的。这对正在 GX 上跑的 Z01 直接有用。

序列级训练集查重还没做：训练集 800,265 条记录的行表在本地没找到，只有矩阵文件。待主审提供位置后用序列 MD5 精确核。

## GenBank 线候选（按真实 BioProject / 提交机构）

RefSeq 的 `NZ_` 记录把 BioProject 都写成 PRJNA224116（NCBI 自动注释容器），要追到原始 GenBank 记录才看到真实归属。下表已追。

| 编号 | 来源 | 序列 | 序列状态 | 宿主 | 生境 | 作者分型 → IncFinder 类 | 首次公开 | 分级 |
|---|---|---:|---|---|---|---|---|---|
| Z02-C01 | PRJNA1150219，巴西 Ribeirão Preto 大学 | 6 | WGS contig | K. pneumoniae GKPN0133 | 医院原污水，2022-03 | 6 → 5 类 | 2026-08-26 | A |
| Z02-C02 | PRJNA1150201，同上 | 4 | WGS contig | K. pneumoniae GKPN0132 | 污水处理厂，2022-02 | 4 → 4 类 | 2026-08-26 | A |
| Z02-C03 | 中国 CDC，原始记录无 BioProject（项目页 PRJNA1283607） | 3 | 全部闭合 | K. ornithinolytica RO18432_P6 | 城市污水，2018-11 | 3 → 2 类（IncFIA(HI1)、IncFII、IncFII(pBK30683)） | 2025-07-14 | A |
| Z02-C04 | 中山大学公共卫生学院，原始记录无 BioProject | 18 | 全部闭合 | E. coli | 来源字段空 | 10 → 10 类（IncW 归 Inc_other） | 2026-02 | B，待追来源 |
| Z02-C05 | 布拉格兽医大学，原始记录无 BioProject | 4 | 全部闭合 | Citrobacter 2、uncultured 2 | 医院污水 2 + 粪便 2 | 3 → 3 类 | 2025-12 – 2026-04 | B |
| Z02-C657 | 英国 APHA，PRJNA1289657 | 5 | WGS contig | E. coli LREC4557 等 | 来源字段空 | 3 → 3 类 | 2025-10-01 | B，待追来源 |
| Z02-C06 | 英国 APHA，原始记录无 BioProject | 9 | 8 闭合 | E. coli | 鸡盲肠 6、肉 3 | 4 → 4 类 | 2025-06-10 | C，食源非环境 |
| Z02-C07 | 单条：尼日利亚禽场、印度表土、韩国废水、捷克废水、香港、墨西哥粪便 | 6 | 2 闭合（尼日利亚、香港） | 多 | 多 | 各 1 | 2025–2026 | C |
| 不适用 | PRJNA273513，加拿大 AAFC | 6 | 其他（WGS 主记录下的质粒 contig） | E. coli O157:H7 | 粪便 2002–2003 | 3 → 3 类 | 2026-10 | 2017 年提交后重注释 |

C01 + C02 是同一团队、同一城市、相邻月份、同一宿主、两个生境，各 1 株菌。Zagui 等 2026（Int J Antimicrob Agents 67(10)，DOI 10.1016/j.ijantimicag.2026.107914，PMID 42409131）不开放，Methods 读不到。DEFINITION 里 `IncFIB(pQil)`、`IncFII(K)`、`IncFIA(HI1)` 是 PlasmidFinder 复制子库的命名格式，分型工具据此推断为 PlasmidFinder。

61 条映射到 IncFinder 21 类中的 14 类：IncFIB 14、IncFIA 13、IncFII 10、IncN 8、IncFIC 6、IncX1 4、IncI 3、IncR 2、IncX3 2、IncQ 2、IncC 1、IncHI2 1、IncU 1、IncY 1，另有 Inc_other 9（作者写 IncF 父类名或 IncW）。10 条为多标签。Inc18、IncHI1、IncK、IncL、IncP、IncX_other 这 6 类在本批没有作者标注的记录。闭合序列长度 34.5–232.3 kb，中位 109.2 kb。

## 预测与作者分型对照（GX 服务器，P5.8，默认参数）

weighted 用时 451 s、direct 151 s，均 rc=0。weighted 预测 59 条、跳过 2 条（PX387660.1、PX387661.1，香港，作者标 IncX1，含 IUPAC 简并码，工具以 `invalid_character` 跳过）。

| 记录级判定 | 条数 |
|---|---:|
| 一致 | 19 |
| 一致（作者只写 IncF，预测为 F 家族成员组合） | 8 |
| 多报（作者标的全部命中，另多报；18 条多报的是 IncF 家族成员） | 20 |
| 部分漏检 | 3 |
| 全漏 | 8 |
| 作者标签不在 IncFinder 标签空间（IncW） | 1 |

类别级（20 个具体类）：召回 0.83（TP 55 / FN 11），精确率 0.55（FP 45）。漏检集中在 IncFIA(HI1) 变异型（2 条，概率 0.277、0.230，阈值 0.31）、2 条作者标 IncN 被报成 IncF 家族、1 条 IncQ 被报成 IncHI1、2 条一级门控未过。逐条表在 `Prediction_zcode_Z02_20261229\05_analysis\`。

## 文献线候选（全文确认中）

PubMed E-utilities 返回的 PMCID 有 55 篇是错的（取到了参考文献的编号），已用 Europe PMC 按 PMID 逐篇重核。重核后 56 篇有开放全文。

| 编号 | 论文 | 为什么值得追 | 状态 |
|---|---|---|---|
| Z02-L01 | Zheng 等 2026 Microbiome，PMID 41588461，DOI 10.1186/s40168-025-02297-2 | 废水处理厂质粒，MOB-typer 做 replicon family / relaxase / MPF，数据在 Zenodo，补充表含样本元数据 | 全文已取，待读 |
| Z02-L02 | He 等 2026，PMID 41572348，PMC12825282 | 欧洲多城市水体共享质粒组，废水 + 淡水 | 全文已取，待读 |
| Z02-L03 | Mao 等 2026，PMID 42294728，PMC13340213 | 颗粒附着 vs 游离细菌，同一水样的天然对照 | 全文已取，待读 |
| Z02-L04 | Debroas 等 2025，PMID 40108678，PMC11921664 | 全球 metaplasmidome，多生境 | 全文已取，待读 |
| Z02-L05 | Barrantes-Jiménez 等 2025，PMID 40184705 / 40867992 | 河流 plasmidome，沉积物 + 水 + 季节 | 前者无 PMC，后者 PMC12382643 待读 |
| Z02-L06 | Hwang 等 2026，PMID 43230190 | 长读宏基因组 vs 培养，废水 | 待正确 PMCID |
| 背景 | Cummins 等 2023 eLife，PMID 36961866 | Oxfordshire 1,458 株分离菌、四生境、COPLA + MOB-suite + PlasmidFinder、PRJNA605147。**序列 2016–2022 年，在训练集窗口内，不作独立确认** | 已读，记背景 |

已排除（项目已审）：Calderón-Oso 2025 深海（R2-M）、Fiamenghi 2025 全球土壤（R2-G）、Leroy 2026 冻土（R2-N）、Ciuchcinski 2025 波兰盐塔。

## 对七项科研增量的预期贡献

| 增量 | 本批能给什么 | 主审判定点 |
|---|---|---|
| 1 有效预测运行 | 2 次运行（weighted、direct）均 rc=0、COMPLETE，输入摘要与回执齐全，峰值内存 45.9 GB | 运行记录完整性 |
| 2 合格开发集 | 无。全部 ≥2025 公开，不在开发窗口 | — |
| 3 独立确认集 | 59 条有作者分型、首次公开 ≥2025 的预测记录与逐条对照表 | 分型是 PlasmidFinder 推断而非实验验证；序列级训练集查重待做；"独立参照"资格 |
| 4 有效环境关联 | C01 + C02 同源两生境（各 1 株菌，无法做统计）；C03 单生境 | 样本量不足以满足"分母有效" |
| 5 Q3 / 6 M2–M6 / 7 签收 | 不在 ZCode 范围 | — |

## 待办

1. 主审判定后，把对照表并入独立确认集；训练集行表到位后做序列级查重。
2. 其余 32 篇开放全文续取，筛出"有 replicon typing + 有数据编号 + 有补充分型表"的，反查 BioProject 拉记录。
3. Z02-C04 中山 18 条、Z02-C657 APHA 5 条追论文和来源。
4. 若要给 2 条含简并码的记录评分，另建把简并码替换为 N 的派生输入并单独标注，不改原件。

## 文件

原件、取件记录、解析脚本都在 `<本地路径>`。逐条表 `02_tables/genbank_strict_96.csv`，项目表 `02_tables/genbank_project_candidates.csv`，题录 `02_tables/pubmed_pool.json`，交接单 `report/handoff.md`。预测在同级 `Prediction_zcode_Z02_20261229\`，输入 `02_input/Z02S96_uniq.fasta`（SHA-256 `db2fa339864945e86f60ed0a2c4ac8b6f646d9c6fa86657725a95e9f5dc8f68d`），对照 `05_analysis/对照说明.md`。三个目录各是嵌套的独立 git 仓库。

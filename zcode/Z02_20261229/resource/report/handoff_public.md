# Z02 批交接单 · 带作者 Inc 分型的环境质粒记录（ZCode）

**ZCode（下载方 + 预测方）→ 主审 `_2`**。2026-12-29。本单记录本方交付内容、预测运行状态与作者分型对照结果；资源分类、独立确认资格与科研验收由主审另判。Codex 各对话继续维护 `Research_Hub`、`Prediction_management` 与 `stage_5_10_20261229` 台账，本批不写这些文件，只提供可合并的登记表。

## 本次变化

| 项目 | 内容 |
|---|---|
| 新增资料组 | **Z02-GBK-IE**：GenBank 严格分型记录 96 条，去重后 61 条（5,356,503 bp），首次公开全部 ≥2025，每条带作者的 Inc 标注 |
| 辅助资料 | Z02-LIT：PubMed 题录 75 篇，Europe PMC 正确全文 24 篇（另 8 篇错配全文不可用） |
| 候选清单 | `<本地路径>`：A 级 3 组（巴西 C01/C02 同团队两生境、中国 CDC C03），B 级 3 组，C 级 2 组，不适用 1 组 |
| 查重 | 首次公开按 esummary `CreateDate`；61 条全部 ≥2025；不在 PLSDB 2024-05-31 v2；与 Z01-NCBIP-E 重叠 11 条 |
| 预测输入 | 61 条 `Z02S96_uniq.fasta`（SHA-256 `db2fa339864945e86f60ed0a2c4ac8b6f646d9c6fa86657725a95e9f5dc8f68d`），GX 双端一致 |
| 预测运行 | `Prediction_zcode_Z02_20261229`：GX 服务器 P5.8，`incfinder predict` 默认参数（GPU 编码、CPU 随机森林），weighted 与 direct 均 rc=0、COMPLETE。**分模式报数，不共用分母**：weighted 预测 59 / 跳过 2（简并码）；direct 预测 3 / 跳过 58（56 条超过 10 kb、2 条简并码） |
| 作者分型对照 | 分母 59，仅 weighted：一致 19、IncF 家族级一致 8、多报 20、部分漏检 3、全漏 8、不在标签空间 1；类别级召回 0.83、精确率 0.55。完全一致占 32.2%，含家族级一致占 45.8%，两者并列报告 |

## 来源与许可

记录经 NCBI E-utilities（`esearch`、`efetch`、`esummary`，db=nuccore）取得，查询式与命中数见 [preflight.json](../01_metadata/preflight.json) 与 [fetch_gbk.py](../script/fetch_gbk.py)。许可依据 NCBI 政策："NCBI itself places no restrictions on the use or distribution of the data contained therein"。文献线经 PubMed E-utilities 与 Europe PMC REST 取得，全文只作方法与数据编号核查。

预测工具是 IncFinder MVP（`incfinder-mvp 0.5.0rc2+rebuild.1`），GX 上的 P5.8 层对应 GitHub 仓库 `IncFinder_MVP_GitHub` 的 `mvp/rebuild` 分支顶端提交 f16a875，该分支已完整并入 `main`。判定规则（一级门控 0.5、21 类阈值表、weighted 聚合）以 `main` 的 `incfinder/rules.py`、`config/thresholds.tsv`、`docs/mvp.md` 为准。

## 文件与完整性

原件只读，66 个文件共 215,867,030 B，逐件 SHA-256 在 [SHA256SUMS.txt](../SHA256SUMS.txt)。70 次请求全部入账 [attempts.csv](../01_metadata/attempts.csv) 与 [transfer.jsonl](../01_metadata/transfer.jsonl)：62 次成功（215,604,490 B 响应正文），8 次失败（Europe PMC 限速，均已在后续重试中补齐或列入待办）。

| 类别 | 文件数 | 字节 |
|---|---:|---:|
| 序列与元数据原件（Z02-GBK-IE） | 28 | 207,985,632 |
| 文献题录与全文（Z02-LIT） | 38 | 7,881,398 |
| 全部留存原件（含 18,534 B 脚本派生、未传输的登录号列表） | 66 | 215,867,030 |
| 实收传输量（台账已填 215,604,490 + 补记 244,006） | — | 215,848,496 |

**计量差额已闭合。** 留存原件与台账已填的差额 262,540 B 由四项构成：4 个脚本派生的登录号列表 18,534 B（无传输）、`esummary_dates.xml` 74,648 B（7 次 esummary 响应合并写出，台账第 21、22 行为无字节的占位行）、`pubmed_zagui2026.xml` 5,924 B（手工取件未入账）、`orig_records_gb.gb` 163,434 B（第 20 行少记）。66 件与台账的逐件对应在 [files.csv](../01_metadata/files.csv)（50 件按摘要对应、10 件按名称对应但当时未算摘要、1 件合并写出、4 件派生、1 件手工取件），13 行补记在 [ledger_supplement.jsonl](../01_metadata/ledger_supplement.jsonl)，`transfer.jsonl` 原样保留，说明见 [ledger_reconciliation.md](ledger_reconciliation.md)。

共享存量：期初 205,720,505 B（01+02 批）+ Z01 批约 100,656,663 B + 本批实收 215,848,496 B。单数据集远低于 700 GB；下载前 G 盘可用 1,243,647,836,160 B（>10 GB）。

**GX 镜像。** 本批原件、元数据、表、脚本与报告已于 2026-12-29 23 时镜像到 GX `<GX 批次根>/Resource_delivery_20261229_Z02/`（110 个文件，216,974,176 B），并在 GX 上按 `SHA256SUMS.txt` 核对 66/66 通过。预测运行目录本来就在 GX 的 `Prediction_zcode_Z02_20261229/`。至此本批的文献与数据集在本地和服务器各有一份。

本目录与预测目录、文献收集目录各是一个嵌套的独立 git 仓库（父仓库 `.gitignore` 忽略整个 `local_private/`），首次提交 2026-12-29 22:16；原件不入 git，靠 SHA256SUMS 保全。**GitHub**（用户 2026-12-29 决定作为分支推到现有仓库）：公开快照已作为分支 `zcode/delivery-20261229-Z02`（提交 f1502b2，基于 `research/reliability` 顶端 edbc415）推到 `chrisjack007/IncFinder_MVP_GitHub`。公开范围按研究分支 `AGENTS.md` 第 22 行：只放汇总、方法脚本和逐件文件索引（146 件里公开 47 件，其余 99 件只登记文件名、字节数、SHA-256 与不公开原因）；逐条结果、原件、服务器访问位置不公开；公开副本由 `script/publish_public.py` 按固定脱敏规则生成。主审引用时写 `zcode/delivery-20261229-Z02@f1502b2`，逐件索引在分支的 `zcode/Z02_20261229/manifest/index.csv`（含每件字节数，补上了 SHA256SUMS 没有字节列的不足）。

## 下载后核查

525 条记录 FASTA 与 GenBank 一一对应（[metadata_IE.csv](../02_tables/metadata_IE.csv)）。**严格分型口径**：只认 DEFINITION 里的类型名、`/note` 的 "incompatibility group"、COMMENT 里的 MOB-SUITE / PlasmidFinder 结果；`/product="IncF plasmid conjugative transfer protein"` 是 PGAP 自动注释的基因产物名，不计。525 条里 96 条通过，95 条只有产物名（[strict_scan_summary.json](../02_tables/strict_scan_summary.json)）。

**查重两步。** 第一次公开日期用 esummary `CreateDate`，不用 PDAT（PDAT 是最新发布日期，老记录改一版就会变成 2025）；WGS contig 归并到主记录。96 条全部 ≥2025，525 条里有 7 条 ≤2024（美国临床 Citrobacter）已剔除。序列去重取原始 GenBank 记录优先、不用 RefSeq `NZ_` 副本，再按序列 MD5 去重，96 条 → 61 条：闭合 35、WGS contig 17、其他 9；闭合长度 34.5–232.3 kb，中位 109.2 kb。

**RefSeq 副本的 BioProject 是容器。** `NZ_` 记录的 BioProject 一律写成 PRJNA224116，真实归属要追到原始记录的 `DBLINK` 行（[strict_records_origin.json](../02_tables/strict_records_origin.json)）。按真实归属：PRJNA1150219（巴西，医院原污水）6 条、PRJNA1150201（巴西，污水处理厂）4 条、PRJNA1289657（英国 APHA）5 条、PRJNA273513（加拿大 O157 粪便）6 条、4 个单条项目各 1 条；36 条原始记录无 BioProject，按提交者分：中山大学公共卫生学院 18 条闭合、英国 APHA 9 条（鸡盲肠 6、肉 3）、布拉格兽医大学 4 条（医院污水 2、粪便 2）、中国 CDC 3 条（城市污水）、香港大学 1 条、尼日利亚 1 条。

**IncFinder 读取器只接受 ACGTN。** 61 条里 2 条（PX387660.1、PX387661.1，香港，作者标 IncX1）含 IUPAC 简并码，工具以 `invalid_character` 跳过。本方不修改原件和输入；若要评分需另建把简并码替换为 N 的派生输入并单独标注。

## 预测运行（GX 服务器，P5.8，默认参数）

驱动 [gx_driver_z02.sh](../../Prediction_zcode_Z02_20261229/script/gx_driver_z02.sh) 直接调用 P5.8 安装层的 `incfinder predict`，不传 `--device`（配置 `app/config/local.json` 为 cuda），只顺序执行并记录起止与退出码，不做后置断言。weighted 22:04:55–22:12:26（451 s），direct 22:12:26–22:14:57（151 s）；峰值驻留内存 45.9 GB；编码 CUDA（V100），RF 两级 CPU。运行编号、R/M/N/G/V、记录状态、输入摘要、模型身份清单与代码哈希见各 `04_run/*/run.json`；结果、日志、QC 已回收本地。与另一会话同期的 Z01 CPU 运行互不干扰。

## 作者分型对照

逐条表与说明在 `Prediction_zcode_Z02_20261229/05_analysis/`（[对照说明.md](../../Prediction_zcode_Z02_20261229/05_analysis/对照说明.md)、[Z02S96_author_vs_predict.csv](../../Prediction_zcode_Z02_20261229/05_analysis/Z02S96_author_vs_predict.csv)）。要点：非 F 类型在作者标注范围内基本报对；误差集中在 IncF 复制子组合的过度报告（45 个多报标签里 43 个是 F 家族成员）和 IncFIA(HI1) 变异型漏检（2 条，概率 0.277 与 0.230，阈值 0.31）；2 条因整条一级门控未过而 Unclassified，正确标签都在候选里；2 条作者标 IncN 的闭合质粒被报成 IncF 家族，IncN 概率接近 0，是真漏。

## 交主审判断的限制

1. 真值来自作者提交时的分型工具推断（DEFINITION 的 `IncFIB(K)`、`IncFIA(HI1)` 是 PlasmidFinder 命名格式），不是实验验证；作者只写裸 `IncF` 的 8 条按家族级比对，IncW 不在 IncFinder 标签空间。
2. 独立性只核到首次公开日期与 PLSDB；训练集 800,265 条记录的行表本地没有，序列级训练集查重未做，需主审提供位置。
3. 带环境来源且成组的只有 C01 + C02（同团队、同城市、各 1 株菌、医院原污水 vs 污水处理厂）和 C03（城市污水，3 条闭合），不足以做"分母有效"的环境关联；中山大学 18 条与英国 APHA 5 条的来源字段为空，论文待追。
4. Zagui 等 2026（C01/C02 的来源论文）不开放，分型工具是从命名格式推断的。
5. 样本小且偏 F 家族，类别级指标不能外推。

## 通知与回执

ZCode 不能向 Codex 对话发消息，本单即为交付通知。请主审回复：资源分类、独立确认资格、预测结果的用途、训练集行表的位置。

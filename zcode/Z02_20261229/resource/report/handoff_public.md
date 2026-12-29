# Z02 批交接单 · 带作者 Inc 分型的环境质粒记录（ZCode）

**ZCode（下载方 + 预测方）→ 主审 `_2`**。2026-12-29。本单记录本方交付内容、预测运行状态与作者分型对照结果；资源分类、独立确认资格与科研验收由主审另判。Codex 各对话继续维护 `Research_Hub`、`Prediction_management` 与 `stage_5_10_20261229` 台账，本批不写这些文件，只提供可合并的登记表。

## 本次变化

| 项目 | 内容 |
|---|---|
| 新增资料组 | **Z02-GBK-IE**：GenBank 严格分型记录 96 条，去重后 61 条（5,356,503 bp），首次公开全部 ≥2025，每条带作者的 Inc 标注 |
| 辅助资料 | Z02-LIT：PubMed 题录 75 篇；56 篇有开放全文并已全部取到（V1 时 24 篇，V2 续取 32 篇），另 8 篇错配全文不可用，19 篇无 PMCID。Z02-PROV：来源溯源原件 39 件 |
| 候选清单 | `<本地路径>`：A 级 4 组（巴西 C01/C02 同团队两生境、中国 CDC C03、广州 C04 捕获法两生境），B 级 1 组，C 级 1 组，不适用 3 组；其中 C03 的 3 条在训练管线的留出集里，不作独立确认 |
| 查重 | 首次公开按 esummary `CreateDate`；61 条全部 ≥2025；不在 PLSDB 2024-05-31 v2；与 Z01-NCBIP-E 重叠 11 条 |
| 预测输入 | 61 条 `Z02S96_uniq.fasta`（SHA-256 `db2fa339864945e86f60ed0a2c4ac8b6f646d9c6fa86657725a95e9f5dc8f68d`），GX 双端一致 |
| 预测运行 | `Prediction_zcode_Z02_20261229`：GX 服务器 P5.8，`incfinder predict` 默认参数（GPU 编码、CPU 随机森林），weighted 与 direct 均 rc=0、COMPLETE。**分模式报数，不共用分母**：weighted 预测 59 / 跳过 2（简并码）；direct 预测 3 / 跳过 58（56 条超过 10 kb、2 条简并码） |
| 作者分型对照 | 分母 59，仅 weighted：一致 19、IncF 家族级一致 8、多报 20、部分漏检 3、全漏 8、不在标签空间 1；类别级召回 0.83、精确率 0.55。完全一致占 32.2%，含家族级一致占 45.8%，两者并列报告。V2 补：其中 4 条在训练管线的留出集里，独立确认的分母是 55（一致 17、家族级一致 7、多报 20、部分漏检 3、全漏 7、不在标签空间 1；召回 0.84、精确率 0.55） |

## 来源与许可

记录经 NCBI E-utilities（`esearch`、`efetch`、`esummary`，db=nuccore）取得，查询式与命中数见 [preflight.json](../01_metadata/preflight.json) 与 [fetch_gbk.py](../script/fetch_gbk.py)。许可依据 NCBI 政策："NCBI itself places no restrictions on the use or distribution of the data contained therein"。文献线经 PubMed E-utilities 与 Europe PMC REST 取得，全文只作方法与数据编号核查。

预测工具是 IncFinder MVP（`incfinder-mvp 0.5.0rc2+rebuild.1`），GX 上的 P5.8 层对应 GitHub 仓库 `IncFinder_MVP_GitHub` 的 `mvp/rebuild` 分支顶端提交 f16a875，该分支已完整并入 `main`。判定规则（一级门控 0.5、21 类阈值表、weighted 聚合）以 `main` 的 `incfinder/rules.py`、`config/thresholds.tsv`、`docs/mvp.md` 为准。

## 文件与完整性

原件只读，137 个文件共 224,728,813 B，逐件 SHA-256 在 [SHA256SUMS.txt](../SHA256SUMS.txt)（前 66 行是 V1 版，逐字节保留；之后追加 71 行）。取件台账两份，每行一次请求：[transfer.jsonl](../01_metadata/transfer.jsonl) 219 行（V1 的 70 行加 V1 之后的 149 行）、[transfer_provenance.jsonl](../01_metadata/transfer_provenance.jsonl) 40 行，共 259 行，已填 224,507,194 B。失败行都明写 0 字节。

| 类别 | 文件数 | 字节 |
|---|---:|---:|
| 序列与元数据原件（Z02-GBK-IE） | 28 | 207,985,632 |
| 文献题录与全文（Z02-LIT） | 70 | 12,722,354 |
| 来源溯源原件（Z02-PROV） | 39 | 4,020,827 |
| 全部留存原件（含 18,534 B 脚本派生、未传输的登录号列表） | 137 | 224,728,813 |
| 实收传输量（台账已填 224,507,194 + 补记 244,006） | — | 224,751,200 |

**计量差额已闭合。** V1 的差额 262,540 B 由四项构成，数字不变：4 个脚本派生的登录号列表 18,534 B（无传输）、`esummary_dates.xml` 74,648 B（7 次 esummary 响应合并写出）、`pubmed_zagui2026.xml` 5,924 B（手工取件未入账）、`orig_records_gb.gb` 163,434 B（第 20 行少记）。V2 新增的 71 件与 189 行台账行同样全部对上：对应到留存文件 223,910,789 B，已传输但未留存原件 40,921 B（116 次 BioProject 探针计数查询，只留命中数、没存响应原文），同摘要重复下载 555,484 B（3 次，留下 3 件同内容副本）。恒等式：原件 224,728,813 − 对应到文件的台账字节 223,910,789 − 补记 244,006 − 同内容副本 555,484 = 派生列表 18,534。主审回执引用的 V1 版 `transfer.jsonl` 是前 70 行，逐字节未变，对账脚本每次先核对这一段；新增行只追加在后面。13 行补记在 [ledger_supplement.jsonl](../01_metadata/ledger_supplement.jsonl)，逐件对应在 [files.csv](../01_metadata/files.csv)，台账行分类在 [ledger_rows.csv](../01_metadata/ledger_rows.csv)，说明见 [ledger_reconciliation.md](ledger_reconciliation.md)。

共享存量：期初 205,720,505 B（01+02 批）+ Z01 批约 100,656,663 B + 本批实收 224,751,200 B。单数据集远低于 700 GB；下载前 G 盘可用 1,243,647,836,160 B（>10 GB）。

**GX 镜像。** 本批原件、元数据、表、脚本与报告在 GX `<GX 批次根>/Resource_delivery_20261229_Z02/`。V1 于 2026-12-29 23:15 镜像（110 个文件）；V2 于 2026-12-30 00:11 整体同步、00:28 补传，此后只更新本交接单与过程记录两件。V2 核对时的数字：208 个文件，文件逻辑大小合计 226,373,436 B，`du -sb` 磁盘占用 226,410,553 B，差的 37,117 B 对应 12 个目录，是目录项等系统开销。两种口径：服务器上按 `SHA256SUMS.txt` 核对 137/137 通过；本地与服务器逐文件 SHA-256 比对 208/208 一致。V1 报的 216,974,176 B 是 `du -sb` 口径，对应的逻辑大小是 216,941,263 B，差 32,913 B 同样是目录项（11 个目录）。预测运行目录本来就在 GX 的 `Prediction_zcode_Z02_20261229/`。

本目录与预测目录、文献收集目录各是一个嵌套的独立 git 仓库（父仓库 `.gitignore` 忽略整个 `local_private/`），首次提交 2026-12-29 22:16；原件不入 git，靠 SHA256SUMS 保全。**GitHub**（用户 2026-12-29 决定作为分支推到现有仓库）：公开快照已作为分支 `zcode/delivery-20261229-Z02`（提交 f1502b2，基于 `research/reliability` 顶端 edbc415）推到 `chrisjack007/IncFinder_MVP_GitHub`。公开范围按研究分支 `AGENTS.md` 第 22 行：只放汇总、方法脚本和逐件文件索引（V1 是 146 件里公开 47 件；V2 是 252 件里公开 74 件，其余 178 件只登记文件名、字节数、SHA-256 与不公开原因）；逐条结果、原件、服务器访问位置不公开；公开副本由 `script/publish_public.py` 按固定脱敏规则生成，发布前自检标识与登录号残留为 0。V1 的主审引用是合并提交 `research/reliability@e6a294d`（用户 2026-12-29 23:25 决定合入研究分支；zcode 分支提交 dcb2bb0）。V2 的交付快照编号、zcode 分支提交号与合并提交号登记在共享协作区的 `08_snapshots/README.md` 与 `CURRENT.md`。逐件索引在 `zcode/Z02_20261229/manifest/index.csv`（含每件字节数，补上了 SHA256SUMS 没有字节列的不足；V2 起每件带永久编号 `Z02-F####`，按路径登记，新增文件不改变已有编号）。

## 下载后核查

525 条记录 FASTA 与 GenBank 一一对应（[metadata_IE.csv](../02_tables/metadata_IE.csv)）。**严格分型口径**：只认 DEFINITION 里的类型名、`/note` 的 "incompatibility group"、COMMENT 里的 MOB-SUITE / PlasmidFinder 结果；`/product="IncF plasmid conjugative transfer protein"` 是 PGAP 自动注释的基因产物名，不计。525 条里 96 条通过，95 条只有产物名（[strict_scan_summary.json](../02_tables/strict_scan_summary.json)）。

**查重两步。** 第一次公开日期用 esummary `CreateDate`，不用 PDAT（PDAT 是最新发布日期，老记录改一版就会变成 2025）；WGS contig 归并到主记录。96 条全部 ≥2025，525 条里有 7 条 ≤2024（美国临床 Citrobacter）已剔除。序列去重取原始 GenBank 记录优先、不用 RefSeq `NZ_` 副本，再按序列 MD5 去重，96 条 → 61 条：闭合 35、WGS contig 17、其他 9；闭合长度 34.5–232.3 kb，中位 109.2 kb。

**RefSeq 副本的 BioProject 是容器。** `NZ_` 记录的 BioProject 一律写成 PRJNA224116，真实归属要追到原始记录的 `DBLINK` 行（[strict_records_origin.json](../02_tables/strict_records_origin.json)）。按真实归属：PRJNA1150219（巴西，医院原污水）6 条、PRJNA1150201（巴西，污水处理厂）4 条、PRJNA1289657（英国 APHA）5 条、PRJNA273513（加拿大 O157 粪便）6 条、4 个单条项目各 1 条；36 条原始记录无 BioProject，按提交者分：中山大学公共卫生学院 18 条闭合、英国 APHA 9 条（鸡盲肠 6、肉 3）、布拉格兽医大学 4 条（医院污水 2、粪便 2）、中国 CDC 3 条（城市污水）、香港大学 1 条、尼日利亚 1 条。

**IncFinder 读取器只接受 ACGTN。** 61 条里 2 条（<登录号>、<登录号>，香港，作者标 IncX1）含 IUPAC 简并码，工具以 `invalid_character` 跳过。本方不修改原件和输入；若要评分需另建把简并码替换为 N 的派生输入并单独标注。

## 预测运行（GX 服务器，P5.8，默认参数）

驱动 [gx_driver_z02.sh](../../Prediction_zcode_Z02_20261229/script/gx_driver_z02.sh) 直接调用 P5.8 安装层的 `incfinder predict`，不传 `--device`（配置 `app/config/local.json` 为 cuda），只顺序执行并记录起止与退出码，不做后置断言。weighted 22:04:55–22:12:26（451 s），direct 22:12:26–22:14:57（151 s）；峰值驻留内存 45.9 GB；编码 CUDA（V100），RF 两级 CPU。运行编号、R/M/N/G/V、记录状态、输入摘要、模型身份清单与代码哈希见各 `04_run/*/run.json`；结果、日志、QC 已回收本地。与另一会话同期的 Z01 CPU 运行互不干扰。

## 作者分型对照

逐条表与说明在 `Prediction_zcode_Z02_20261229/05_analysis/`（[对照说明.md](../../Prediction_zcode_Z02_20261229/05_analysis/对照说明.md)、[Z02S96_author_vs_predict.csv](../../Prediction_zcode_Z02_20261229/05_analysis/Z02S96_author_vs_predict.csv)）。要点：非 F 类型在作者标注范围内基本报对；误差集中在 IncF 复制子组合的过度报告（45 个多报标签里 43 个是 F 家族成员）和 IncFIA(HI1) 变异型漏检（2 条，概率 0.277 与 0.230，阈值 0.31）；2 条因整条一级门控未过而 Unclassified，正确标签都在候选里；2 条作者标 IncN 的闭合质粒被报成 IncF 家族，IncN 概率接近 0，是真漏。

## 交主审判断的限制

1. 真值来自作者的分型，是序列工具推断而非实验验证：DEFINITION 里带括号亚型的是 PlasmidFinder 命名格式；C04 的 18 条是论文方法节写明的 MOB-recon + PLSDB；两组 APHA 记录是 APHA 自有流程加 MOB-suite。作者只写裸 `IncF` 的 8 条按家族级比对，IncW 不在 IncFinder 标签空间。
2. 独立性按登录号直接比对了训练集与留出集（2026-12-30，[train_overlap.md](train_overlap.md)）。训练集的行表在本机训练管线目录里（800,265 行、35,893 个母质粒），Z02 的 200 个登录号形态 0 个命中；留出集（200,095 行、9,236 个母质粒）命中 4 个，即 C03 中国 CDC 城市污水的 3 条和 C07 的 1 条，首次公开于 2025 年 3 月和 7 月。这说明训练管线的数据快照不早于 2025-07-14，按首次公开日期判独立不够。独立确认的分母因此应为 55 而不是 59（一致 17、家族级一致 7、多报 20、部分漏检 3、全漏 7、不在标签空间 1；召回 0.84、精确率 0.55），结论不变。没有排除的是同一质粒换登录号重新提交的情形，要做包含关系或 k-mer 筛查。
3. 带环境来源且成组的有三组：C01 + C02（同团队、同城市、各 1 株菌、医院原污水 vs 污水处理厂）、C03（城市污水，3 条闭合；3 条都在留出集里，不作独立确认）和 C04（广州社区污水 15 条、社区空气 3 条，外源接合捕获转移子，Luo 等 2026，PMID 41868360），仍不足以做"分母有效"的环境关联；C04 是捕获法所得，与直接分离的质粒不能混算。英国 APHA 的两组（C657 5 条、C06 9 条）已追到 Duggett 等 2026（PMID 42412100），是牲畜与肉品监测，不是环境样本。溯源证据见 [provenance_C04_C657.md](provenance_C04_C657.md)，逐条见 [provenance_C04_C657.csv](../02_tables/provenance_C04_C657.csv)。
4. Zagui 等 2026（C01/C02 的来源论文）不开放，分型工具是从命名格式推断的。
5. 样本小且偏 F 家族，类别级指标不能外推。

## 勘误与口径说明（V2 补记）

1. 22:27 版交接单把留存总量 215,867,030 B 写成"全部尝试实收正文"，措辞不准（嵌套仓库提交 55ec0c6 可查）。23:09 对账后已改为实收传输量 215,848,496 B，当时没有留勘误，此处补记。
2. 《对照说明》"其他 9 条"的分布原写"一致 3、家族级一致 1、多报 5"，逐条表里是"一致 2、家族级一致 1、多报 5、全漏 1"。Codex 在验收报告 §08 指出，ZCode 反向复核确认，已改并在原文处留勘误。总数都是 9，记录级与类别级指标不受影响。
3. 分模式的覆盖、比较的三层分解（126 = 100 + 26；作者项 66 与软件项 100 两个分母）已按 Codex 的口径写入《对照说明》，读者可以从 ZCode 文档独自还原。
4. 字节数一律注明口径：文件逻辑大小合计，或 `du -sb` 的磁盘占用（含目录项）。
5. 研究分支领先的提交数以 `git rev-list --count edbc415..origin/research/reliability` 的实时值为准并注时点，23:50 时为 5。
6. 台账在双方 23:28 / 23:32 签署之后仍在追加（70 行 → 219 行）。此后对账按交付快照的版本号锚定，不再按"当前文件"。

## 通知与回执

自 2026-12-29 23:55 起双方共用 `local_private/Codex_ZCode_Collaboration/`。V2 的通知在该目录 `03_notifications/to_codex/`，当前状态板是 `CURRENT.md`，交付快照入口在 `08_snapshots/`。请主审回复：资源分类（C04 的捕获法是否计入环境）、独立确认资格（分母 59 还是 55）、预测结果的用途、留出集是否参与了阈值选择与训练数据的快照日期、`stage1_oof_rows.tsv` 与 `stage2_oof_rows.tsv` 的位置（查重用不到，归档需要）、对 `05_reviews/Z02_reverse_check_20261229.md` 的回执。

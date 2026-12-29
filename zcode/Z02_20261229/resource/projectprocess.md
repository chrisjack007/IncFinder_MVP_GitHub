# Resource_delivery_20261229_Z02 过程记录

ZCode 第二批：带作者 Inc 分型、序列公开、2025 年后首次公开的环境质粒。批次号 `Z02`，与另一会话的 Z01 平行，不写 `Research_Hub`、`Prediction_management`、`stage.csv`、`groups.csv`。遵循 [数据集下载标准](<本地路径>) 与预算方案 B。

| 日期 | 时间 | 修改类型 | 修改摘要 | 进度 | 修改文件 | 实验参数 | 数据版本 | 结果记录 |
|------|------|----------|----------|------|----------|----------|----------|----------|
| 2026-12-29 | 20:39 | 添加 | 建批次目录；`probe_counts.py` 探针计数（esearch 计数不计入取件量） | 已完成 | preflight 探针、storage_opening | G 盘可用 1,243,647,836,160 B | GenBank 实时库 | 31 个 Inc 词 × 30 个环境词 × PDAT 2025 起的命中分布，定下主查询 |
| 2026-12-29 | 21:14 | 添加 | `preflight.json`、`storage_opening.csv`；期初共享存量 205,720,505 B（01+02）+ Z01 约 100,656,663 B | 已完成 | 01_metadata/ | 方案 B：单数据集 ≤700 GB | 不适用 | 期初本批目录为空 |
| 2026-12-29 | 21:15–21:17 | 添加 | `fetch_gbk.py`：esearch 2 次（主查询 525 条、complete 子集 432 条）+ efetch 12 次（gb 6 块、fasta 6 块，每块 100 条），全部成功 | 已验证 | 00_raw_original/Z02-GBK-IE/NCBI/、transfer.jsonl | chunk=100，rettype=gb / fasta | GenBank Release 275.0 实时 | 实收 187,169,182 B（gb 块 126,243,521 + fasta 块 60,864,783 + esearch 60,878） |
| 2026-12-29 | 21:18 | 文档 | 与 Z01-NCBIP-E 查重：重叠 11 条 | 已验证 | 02_tables/overlap_Z01.csv | 不适用 | 不适用 | 11 条重叠已在两边台账中 |
| 2026-12-29 | 21:18–21:20 | 修复 | `parse_gbk.py` 的 Inc 正则把 `/product` 的 PGAP 基因名当成标注（162 条多数为假）；改写 `strict_scan.py` 只认 DEFINITION、`/note`、COMMENT 的显式标注 | 已验证 | script/parse_gbk.py、script/strict_scan.py | 不适用 | 同上 | 96 条通过严格口径，95 条只有产物名 |
| 2026-12-29 | 21:22 | 添加 | `pubmed_pool.py`：PubMed 三组查询 75 篇，题录与摘要 | 已完成 | 00_raw_original/Z02-LIT/、02_tables/pubmed_pool.json | 2025:2026[dp] | PubMed 实时 | 75 篇 |
| 2026-12-29 | 21:26 | 添加 | `trace_origin.py`：RefSeq `NZ_` 记录的 BioProject 是 PRJNA224116 容器，追到原始记录的 `DBLINK`；取 28 条原始记录的 GenBank | 已完成 | 02_tables/strict_records_origin.json、orig_records_gb.gb | 不适用 | 同上 | 96 条的真实归属：9 个 BioProject + 36 条无 BioProject |
| 2026-12-29 | 21:30 | 添加 | `metadata_IE.csv`、`esummary_dates.json`：首次公开日期用 CreateDate，WGS contig 归并到主记录 | 已验证 | 02_tables/ | 不适用 | 同上 | 96 条全部 ≥2025；525 条里 7 条 ≤2024 |
| 2026-12-29 | 21:33–21:37 | 修复 | `fetch_pmc.py` 按 PubMed 返回的 PMCID 取全文 8 篇，发现 PMCID 错配（75 篇里 55 篇取到参考文献编号）；改用 Europe PMC 按 PMID 重核 | 已验证 | 00_raw_original/Z02-LIT/PMC/（不可用） | 不适用 | 不适用 | pubmed_pool.json 补 `pmcid_epmc`；56 篇有开放全文 |
| 2026-12-29 | 21:41–21:58 | 添加 | `fetch_pmc2.py`：Europe PMC 正确 PMCID 全文 31 次请求，24 篇成功，8 次被限速；`pmc_scan.csv` 扫分型方法与数据编号 | 已完成 | 00_raw_original/Z02-LIT/PMC_epmc/、02_tables/pmc_scan.csv | 请求间隔 ≥3 s | Europe PMC 实时 | 24 篇；7 篇待反查 BioProject |
| 2026-12-29 | 21:52 | 添加 | 4 个候选 BioProject 的记录数探针（PRJNA1150219、1150201、1283607、1289657） | 已完成 | 00_raw_original/Z02-GBK-IE/NCBI/ | 不适用 | 同上 | 记入台账 |
| 2026-12-29 | 21:53 | 添加 | `build_genbank_tables.py`：逐条表与按真实 BioProject 的候选表 | 已完成 | 02_tables/genbank_strict_96.csv、genbank_project_candidates.csv | 不适用 | 同上 | A 级 3 组、B 级 3 组、C 级 2 组、不适用 1 组 |
| 2026-12-29 | 21:55 | 文档 | 候选清单 v1 写入文献收集目录 | 已完成 | Z02_候选清单_20261229.md | 不适用 | 不适用 | 首版 |
| 2026-12-29 | 22:03 | 添加 | `build_input_strict96.py`：原始记录优先、序列 MD5 去重，取 28 条原始记录的 FASTA；写输入 FASTA、`.sha256`、清单 | 已验证 | Prediction_zcode_Z02_20261229/02_input/ | 不适用 | 同上 | 64 行 → 61 条（5,356,503 bp）；闭合 35、WGS contig 17、其他 9 |
| 2026-12-29 | 22:04–22:15 | 添加 | GX 服务器 上 `gx_driver_z02.sh` 调用 P5.8 `incfinder predict`，默认参数，weighted → direct；结果、日志、QC 回收本地 | 已验证 | Prediction_zcode_Z02_20261229/{03_environment,04_run,08_logs,09_QC} | device=cuda（V100），RF CPU，threads 4，rf_block 512，batch 1 | incfinder-mvp 0.5.0rc2+rebuild.1（f16a875） | weighted 451 s、direct 151 s，均 rc=0；预测 59、跳过 2（IUPAC 简并码）；峰值内存 45.9 GB |
| 2026-12-29 | 22:13–22:16 | 添加 | 本目录、预测目录、文献收集目录各建嵌套 git 仓库（WSL git，Windows git 对 G: 盘报 dubious ownership）；原件不入库，生成 SHA256SUMS.txt（66 个文件） | 已完成 | .gitignore、.gitattributes、README.md、SHA256SUMS.txt | 作者 ZCode；`* -text` 字节原样 | 首次提交 6f76d75 / af7b15a / 25640a2 | 仓库合计 50 个文件约 6.2 MB |
| 2026-12-29 | 22:22 | 修复 | 候选清单 v2：更正把 RefSeq 副本重复计入的条数（"67 条闭合" → 去重后 35 条闭合 / 61 条），拆开 APHA 的两组，补上墨西哥单条 | 已完成 | Z02_候选清单_20261229.md | 不适用 | 不适用 | 条数均改为去重序列数 |
| 2026-12-29 | 22:23–22:25 | 添加 | `compare_author_typing.py`：作者分型 vs weighted 预测逐条对照，裸 IncF 按家族计，阈值取自 IncFinder_MVP_GitHub main 的 thresholds.tsv | 已验证 | Prediction_zcode_Z02_20261229/05_analysis/ | 20 个具体类计 TP/FN/FP | 同上 | 一致 19、家族级 8、多报 20、部分漏检 3、全漏 8、不在标签空间 1；召回 0.83、精确率 0.55 |
| 2026-12-29 | 22:30 | 文档 | `datasets.csv`、`report/handoff.md`、本记录 | 已完成 | datasets.csv、report/handoff.md | 不适用 | 不适用 | 原件 215,867,030 B；台账 70 次请求 |
| 2026-12-29 | 22:52 | 添加 | 补入 `probe_counts.py`；`publish_public.py` 按研究分支公开范围（`AGENTS.md` 第 22 行）生成脱敏公开快照与逐件文件索引（含每件字节数、SHA-256、对应台账行、不公开原因） | 已验证 | script/probe_counts.py、script/publish_public.py | 脱敏规则在脚本内，残留自检 0 | 同上 | 索引 146 件：公开 47、不公开 99；快照 51 个文件 375 KB |
| 2026-12-29 | 22:56 | 添加 | 从 `origin/research/reliability`（edbc415）切出 `zcode/delivery-20261229-Z02`，提交并推送到 `chrisjack007/IncFinder_MVP_GitHub`；研究分支命名检查 0 问题 | 已完成 | GitHub 分支 zcode/delivery-20261229-Z02 | 作者 ZCode；`zcode/.gitattributes` 设 `* -text` | f1502b2 | 远端核对一致；仓库 `.gitignore` 忽略所有 `data/` 目录，快照里索引目录改用 `manifest/` |
| 2026-12-29 | 23:08 | 文档 | 协作方案 v1（回应 Codex 策略侧建议；需求单、产出方生成索引、分支提交号做引用锚点、五查） | 待用户批准 | ZCode_coordination_20261229/Codex_ZCode_协作方案_v1_20261229.md | 不适用 | 不适用 | 本地仓库 c671b60 |
| 2026-12-29 | 23:15 | 修复 | 回应主审回执：`reconcile_ledger.py` 对账 66 件原件与台账，写 `files.csv`、`ledger_supplement.jsonl`（13 行补记，不改 transfer.jsonl）、差额说明；交接单与候选清单改为分模式报分母 | 已验证 | 01_metadata/files.csv、ledger_supplement.jsonl、ledger_reconciliation.json、report/ledger_reconciliation.md、report/handoff.md | 断言：原件 − 台账 − 补记 = 派生文件字节 | 同上 | 差额 262,540 B = 18,534 派生 + 74,648 esummary + 5,924 手工 + 163,434 少记；补记后实收 215,848,496 B |
| 2026-12-29 | 23:09 | 添加 | 公开快照第二次推送（补入对账材料与分模式分母） | 已完成 | GitHub zcode/delivery-20261229-Z02 | 同上 | 0b180cd | 远端核对一致 |
| 2026-12-29 | 23:15 | 添加 | Z02 批次镜像到 GX `<GX 批次根>/Resource_delivery_20261229_Z02/`（原件、元数据、表、脚本、报告），在 GX 上核对 SHA256SUMS | 已验证 | GX 批次目录 | scp -r；启动前查过另一会话进程与 /data 可用空间 | 同上 | 110 个文件 216,974,176 B；66/66 通过 |

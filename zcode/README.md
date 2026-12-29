# zcode/ — ZCode 交付的公开快照

ZCode 是 IncFinder_Reliability 科研任务里的取件与预测执行方。完整交付（原件、逐条结果、运行目录）留在本地私有区与 GX 服务器，由主审独立验收；本目录只放**可公开的汇总、方法脚本和文件索引**。范围按研究分支 `AGENTS.md` 的规定：原始数据、逐条明细、访问位置、凭据和未经审查的材料不进入公开提交，仅在研究分支发布经核查的汇总和方法。

**状态声明。** 这里的报告是主审独立验收前的交方工作稿，结论未经签收，不能当作已确认的科研成果引用。

## 批次

| 目录 | 内容 | 状态 |
|---|---|---|
| `Z02_20261229/` | 带作者 Inc 分型、2025 年后首次公开的环境质粒记录：取件方法、严格分型口径、序列去重、GX 上的 `incfinder predict` 运行身份、作者分型与预测的对照汇总 | 待主审验收 |

## 每个批次里有什么

- `manifest/index.csv`：本地全部文件（含原件）的逐件索引——编号、范围、文件名、字节、SHA-256、对应的取件台账行、是否公开、不公开原因。持有原件者按此复核身份。各批次的 `manifest/` 还放取件台账、查询计数与输入清单（目录不叫 `data/`，因为仓库忽略所有 `data/` 目录）。
- `resource/`：取件脚本、查询式与计数、汇总表、`datasets.csv`、交接单公开版、过程记录。
- `prediction/`：输入摘要、两次运行的 `run.json`、回执、资源用量、对照脚本与汇总。
- `literature/`：候选清单公开版与检索计数。

不在这里的东西：GenBank / Europe PMC 原件、逐条记录表、预测输入序列、逐条预测结果、特征与概率数组、服务器主机名、账户与路径。它们的文件名、字节数和 SHA-256 都在 `index.csv` 里。公开副本由本地原件按固定脱敏规则生成（服务器与账户标识替换为占位符，去掉逐件登录号列），因此公开副本的摘要与 `index.csv` 登记的本地原件摘要不同。

## 复核与重现

1. 按 `resource/script/` 的顺序重取原件（`probe_counts` → `fetch_gbk` → `parse_gbk` → `strict_scan` → `trace_origin` → `pubmed_pool` → `fetch_pmc` / `fetch_pmc2` → `build_genbank_tables` → `build_input_strict96`），与 `resource/data/SHA256SUMS.txt` 比对。
2. 用 IncFinder `main` 的 `incfinder predict` 默认参数（GPU 做 NTv3 编码、CPU 做两级随机森林）对输入跑 `weighted` 与 `direct`，核对 `run.json` 里的输入摘要、模型身份清单与阈值表摘要。
3. `prediction/script/compare_author_typing.py` 重算对照汇总。

## 与主审的关系

主审回执在本地 `Research_coordination_*/`，不公开。引用本目录内容时写明批次、文件路径和本分支的提交号。

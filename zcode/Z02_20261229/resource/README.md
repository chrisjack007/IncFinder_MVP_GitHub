# Resource_delivery_20261229_Z02 — ZCode 独立下载批次

带作者 Inc 分型、序列公开、2025 年后首次公开的环境质粒候选批次。只读引用项目规则，不改 `Research_Hub`、`Prediction_management`、`stage.csv`、`groups.csv`。

## 目录

- `script/`：探针、取件、解析、严格分型筛选、溯源、建表、建预测输入。按文件名前缀顺序运行：`probe_counts` → `fetch_gbk` → `parse_gbk` → `strict_scan` → `trace_origin` → `pubmed_pool` → `fetch_pmc` / `fetch_pmc2` → `build_genbank_tables` → `build_input_strict96`。读取下载件的脚本一律 `python -I` 运行。
- `01_metadata/`：运行前检查、取件台账。`transfer.jsonl` 逐请求记端点、起止时间、字节数、SHA-256。
- `02_tables/`：逐条表（`genbank_strict_96.csv`、`metadata_IE.csv`）与汇总表（`genbank_project_candidates.csv`、`strict_by_origin_bioproject.csv`、`pmc_scan.csv`、`pubmed_pool.json`）。
- `00_raw_original/`：NCBI 与 Europe PMC 原件。**不入 git**，见 `.gitignore`；完整性看根目录 `SHA256SUMS.txt`。
- `report/`：交接说明与候选清单正式版。

## git 约定

本目录是嵌套在 `IncFinder_Reliability/local_private/` 下的独立仓库；父仓库按项目规则忽略整个 `local_private/`（私有明细不进公开提交），两者互不干扰。用 WSL 侧 git 操作（Windows git 对 G: 盘报 dubious ownership）。提交信息格式 `类型: 摘要`，类型取 添加 / 修复 / 更新 / 重构 / 文档 / 优化。`.gitattributes` 设 `* -text`，不做任何换行转换。

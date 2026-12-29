# Z02S96 作者分型 vs IncFinder 预测 — 对照说明

2026-12-29 ｜ 独立确认集草案，不是准确率结论

**结论。** 61 条去重序列在 GX 服务器（P5.8，`incfinder predict` 默认参数：GPU 做 NTv3 编码、CPU 做两级随机森林）上 weighted 模式预测 59 条、跳过 2 条（含 IUPAC 简并码，`invalid_character`）。以作者在 GenBank 记录里的标注为真值：59 条里一致 19 条、IncF 家族级一致 8 条、多报 20 条、部分漏检 3 条、全漏 8 条、作者标签不在标签空间 1 条。20 个具体类上召回 0.83（TP 55 / FN 11）、精确率 0.55（FP 45）。多报的 45 个标签里 43 个是 IncF 家族成员。非 F 类型（IncC、IncX3、IncN、IncR、IncI、IncQ、IncHI2、IncY、IncX1）在作者标注的范围内基本报对；误差集中在两处：IncF 复制子组合被过度报告，IncFIA(HI1) 变异型被漏检。

## 运行

| 项目 | weighted | direct |
|---|---|---|
| 运行编号 | `Z02S96_uniq_weighted_20261229T140455Z-W-00fa82ce-b8ee-4ab4-aba6-6e095bd20517` | `Z02S96_uniq_direct_20261229T141226Z-D-69ee5c40-093a-49c6-928c-9b2df87239bc` |
| 起止（GX 本地时间） | 22:04:55 – 22:12:26，451 s | 22:12:26 – 22:14:57，151 s |
| R / M / N / G / V | 61 / 559 / 557 / 522 / 522 | 61 / 61 / 3 / 3 / 3 |
| 记录 | 预测 59，跳过 2 | 预测 3，跳过 58（`above_maximum_length` 56，`invalid_character` 2） |
| 峰值驻留内存 | 45.9 GB | 45.9 GB |
| 退出码 / 状态 | 0 / COMPLETE | 0 / COMPLETE |

输入 `Z02S96_uniq.fasta`（61 条，5,356,503 bp，SHA-256 `db2fa339864945e86f60ed0a2c4ac8b6f646d9c6fa86657725a95e9f5dc8f68d`），GX 驱动日志核过两端摘要一致；`run.json` 记录 device=cuda、模型身份清单 `eb30a139…`、阈值表 `29d6b719…`、代码逐文件哈希。两条运行各有一份独立回执在 `04_run/*/receipts/`。direct 只对 200–10,000 bp 的整条记录评分，本批仅 3 条符合，与 weighted 在这 3 条上的标签完全相同。

## 判定口径

真值是作者写法的归并：带括号亚型归父类（`IncFIB(K)` → IncFIB），裸写 `IncF` 视为 IncF 家族（预测含 FIA/FIB/FIC/FII 任一即命中，家族内其他成员不算多报），`IncW` 不在 IncFinder 的 21 个标签里，不计入类别级指标。预测取 weighted 正式标签 `result`；`Inc Unclassified` 视为空集；`candidate_labels` 只用来标注"漏检但在候选"。记录级判定：一致、多报（作者标的都中、但多报）、部分漏检、全漏。类别级只在 20 个具体类上计 TP/FN/FP。

规则依据：IncFinder_MVP_GitHub `main`（f40c4bc）的 `incfinder/rules.py`、`config/thresholds.tsv` 与 `docs/mvp.md`。weighted 把超过 10 kb 的记录切成 10,000 bp 片段，一级分数按片段长度加权，整条一级 ≥0.5 才进入二级；各标签分数以原长为分母，未过片段门控的片段按缺失计，所以 `below_full_length_label_threshold` 的记录表示有片段支持但整条分数没到阈值。

## 结果表

逐条表 [Z02S96_author_vs_predict.csv](Z02S96_author_vs_predict.csv)，汇总 [Z02S96_author_vs_predict_summary.json](Z02S96_author_vs_predict_summary.json)，脚本 [compare_author_typing.py](../script/compare_author_typing.py)。

| 记录级判定 | 条数 | 说明 |
|---|---:|---|
| 一致 | 19 | 标签集合完全相同 |
| 一致（家族级） | 8 | 作者只写 IncF，预测为 F 家族成员组合 |
| 多报 | 20 | 作者标的全部命中，另多报；18 条多报的是 IncF 家族成员 |
| 部分漏检 | 3 | 命中一部分、漏一部分 |
| 全漏 | 8 | 作者标注一个都没中：2 条一级门控未过（预测 Inc Unclassified）、2 条作者标 IncN 被报成 IncF 家族、2 条 IncFIA(HI1) 被报成 IncFII、1 条 IncQ 被报成 IncHI1、1 条 IncFII 被报成 IncFIA;IncFIC |
| 作者标签不在标签空间 | 1 | 作者只写 IncW，预测 Inc Unclassified |
| 跳过 | 2 | PX387660.1、PX387661.1（香港，作者 IncX1），含 IUPAC 简并码 |

| 类别级（20 个具体类） | 值 |
|---|---:|
| TP / FN / FP | 55 / 11 / 45 |
| 召回率 | 0.833 |
| 精确率 | 0.550 |

多报标签计数：IncFIB 14、IncFIC 13、IncFII 8、IncFIA 8、IncR 1、IncHI1 1。漏检标签计数：IncFIA 2、IncFII 2、IncN 2、IncFIB 1、IncX1 1、IncI 1、IncY 1、IncQ 1。按序列状态：闭合 35 条里一致 10、家族级一致 7、多报 7、部分漏检 3、全漏 5、不在标签空间 1；WGS contig 17 条里一致 7、多报 8、全漏 2；其他 9 条里一致 3、家族级一致 1、多报 5。

## 漏检 11 条标签的明细

| 记录 | 组 | 序列状态 | 作者 | 预测 | 漏检标签的概率 / 阈值 | 在候选 | 一级门控 |
|---|---|---|---|---|---|---|---|
| JBGNWS010000026.1 | C02 | WGS contig | IncFIA(HI1) | IncFII;IncR | IncFIA 0.277 / 0.31 | 是 | 过 |
| CP195526.1 | C03 | 闭合 | IncFIA(HI1) | IncFII | IncFIA 0.230 / 0.31 | 是 | 过 |
| PX560922.1 | C04 | 闭合 | IncFIA;IncFII | IncFIA;IncFIC | IncFII 0.287 / 0.33 | 是 | 过 |
| PV686679.1 | C06 | 闭合 | IncQ | IncHI1 | IncQ 0.110 / 0.17 | 是 | 过 |
| PX560924.1 | C04 | 闭合 | IncI;IncY | IncI | IncY 0.059 / 0.18 | 是 | 过 |
| PV686673.1 | C06 | 闭合 | IncN | IncFIA;IncFIB;IncFIC | IncN 0.045 / 0.21 | 是 | 过 |
| PX560863.1 | C04 | 闭合 | IncFIA;IncFIB;IncFIC;IncX1 | IncFIA;IncFIB;IncFIC | IncX1 0.042 / 0.15 | 是 | 过 |
| PX560925.1 | C04 | 闭合 | IncN | IncFIB | IncN 0.006 / 0.21 | 否 | 过 |
| MWVK01000067.1 | 加拿大 O157 | 其他 | IncFII | IncFIA;IncFIC | IncFII 0.120 / 0.33 | 否 | 过 |
| PX560866.1 | C04 | 闭合 | IncI | Inc Unclassified | 无二级分数 | 是（候选 IncI） | 未过 |
| JBREGC010000004.1 | C657 | WGS contig | IncFIB | Inc Unclassified | 无二级分数 | 是（候选 IncFIB） | 未过 |

两条是整条一级门控没过（0.5）而直接给了 Unclassified，正确的标签都在候选里；两条 IncFIA(HI1) 的概率离阈值 0.03–0.08；两条作者标 IncN 的闭合质粒被报成 IncF 家族，IncN 概率接近 0，是真漏。8 条漏检记录的漏检标签都出现在 `candidate_labels`。

## 多报的模式

20 条多报里 18 条是 IncF 家族：作者只标 FIB 或 FII 的 Klebsiella WGS contig（巴西 C01/C02、英国 C657），预测都是 IncFIB;IncFII 成对出现；作者标 FIA/FIC 或 FIB 的闭合质粒与加拿大 O157 contig，预测补齐成 IncFIA;IncFIB;IncFIC 三件套。两种解释并存：这些质粒确实携带多个 F 复制子而作者只报了一部分（PlasmidFinder 对 contig 的报告方式），或模型的二级多输出随机森林对 F 家族复制子存在共激活。本批数据分不开这两种解释，需要主审结合 PlasmidFinder 原始输出判断。

## 对七项科研增量的意义

| 增量 | 能给的 | 判定点 |
|---|---|---|
| 1 有效预测运行 | 2 次运行（weighted、direct）均 rc=0、COMPLETE、输入摘要与回执齐全，峰值内存 45.9 GB、用时 451 s + 151 s | 运行记录完整性 |
| 3 独立确认集 | 59 条有作者分型、首次公开 ≥2025 的预测记录，逐条对照表可直接并入 | 真值是 PlasmidFinder 推断；序列级训练集查重未做；"独立参照"资格由主审定 |
| 4 环境关联 | 无新增。带环境来源的只有 C01/C02 各 1 株菌、C03 单生境 | 样本量不足 |

## 限制

1. 真值来自作者提交时的分型工具推断（PlasmidFinder 命名格式），不是实验验证；同一质粒上作者标注与 IncFinder 标签空间的对应靠规则归并。
2. 独立性只核到首次公开日期 ≥2025 和不在 PLSDB 2024-05-31；训练集 800,265 条记录的行表本地没有，序列级查重未做。
3. 2 条含简并码的记录被工具跳过；按规则不改原件、不改输入，若要评分需另建把简并码替换为 N 的派生输入并单独标注。
4. 样本小且偏（F 家族占多数，9 个候选组），类别级的精确率、召回率不能外推到总体。

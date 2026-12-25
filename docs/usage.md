# IncFinder MVP 使用与迁移

[首页](../README.md)提供 Linux / Python 3.12 首装、免模型 `demo.fa` 和模型登记步骤。日常使用 `incfinder predict`，自动化可用 `python -m incfinder run`。两者共用 `pipeline.run` 和同一套判断规则。

## 核对版本

激活本版环境，检查命令、包版本和导入路径。版本应为 `0.5.0rc2+rebuild.1`。命令应来自本环境，导入路径应指向本次安装的 `incfinder` 包。切换工程后也要重新确认。

```bash
command -v incfinder
python -c 'from importlib.metadata import version; import incfinder; print(version("incfinder-mvp"), incfinder.__file__)'
incfinder predict --help
python -m incfinder --help
```

## 选择入口

| 项目 | `incfinder predict` | `python -m incfinder run` |
|---|---|---|
| 输入与模式 | `--input` 必填，默认 `weighted`，可选 `--mode direct` | `--input`、`--mode`、`--out-dir` 必填 |
| 结果目录 | 输出根下的 `<名称>_<模式>_<唯一后缀>/` | 输出根下的 `results/<run_id>/` |
| 成功输出 | 中文摘要、主表及回执绝对路径 | 标准输出 JSON，含 `directory`、`receipt`、`run_id`、`counts`、`records` |
| 模型配置 | 使用本版工程的安装登记与公开配置，见[首页](../README.md) | 有可计算单位时显式传独立 `--config` 文件，模型目录均为绝对路径 |

`predict` 使用的 `--device` 和 `--batch-size` 不适用于模块 `run`。模块不会自动选用公开入口的 `config/local.json`、`run_root` 或设备默认值。有可计算单位时，按以下格式将独立设置保存在仓库外，路径改为自己已核实的 13 件材料所在目录。

```json
{
  "nt_dir": "/absolute/path/to/ntv3",
  "vendor_dir": "/absolute/path/to/vendor",
  "rf_dir": "/absolute/path/to/rf",
  "device": "cpu"
}
```

## 复核当次运行

`predict` 成功后，把下列变量换成原输入和终端打印的两个绝对路径。`--source` 指向主表所在的目录。`--receipt` 指向结果目录外的 `.sha256` 文件。

```bash
INPUT=/absolute/path/to/sample.fasta.gz
CSV=/absolute/path/to/run/sequence_results.csv
RECEIPT=/absolute/path/to/receipts/run.sha256
python -m incfinder verify \
  --source "$(dirname "$CSV")" \
  --input "$INPUT" \
  --receipt "$RECEIPT"
```

核验成功时，JSON 中 `verified` 为 `true`。`verify` 使用原输入、运行清单及当前代码重读映射与判定，不加载模型。独立回执保存 `run.json` 的 SHA-256，请另存一份可信副本。回执和结果一起被替换时，仅靠二者无法证明来源。

### 脚本自动取得路径

以下 Bash 例子独立运行，不依赖首页变量。每次创建新的 `demo.fa`，仅在 `run` 成功后从本次 JSON 提取路径。核验通过才打印主表位置。

```bash
(
  set -euo pipefail
  WORK="$(mktemp -d)"
  INPUT="$WORK/demo.fa"
  printf '>short\nACTG\n>ambiguous\nNNNN\n' > "$INPUT"
  RUN="$(python -m incfinder run \
    --input "$INPUT" \
    --mode weighted \
    --out-dir "$WORK")"
  RESULT="$(python -c 'import json,sys; print(json.load(sys.stdin)["directory"])' <<< "$RUN")"
  RECEIPT="$(python -c 'import json,sys; print(json.load(sys.stdin)["receipt"])' <<< "$RUN")"
  python -m incfinder verify \
    --source "$RESULT" \
    --input "$INPUT" \
    --receipt "$RECEIPT"
  printf '%s\n' "$RESULT/sequence_results.csv"
)
```

用于真实数据时，将 `INPUT` 改为原文件路径，并在 `run` 中增加 `--config /absolute/path/to/settings.json`。`verify` 仍使用同一份原输入，核验命令不接收模型配置。

## 读懂输出

- `run.json` 中的 `R` 是输入记录数，`M` 是映射行数，`N` 是计算单位数，`G` 是过片段一级门控的单位数，`V` 是有效二级输出数。`COMPLETE` 表示运行已完整发布，具体记录状态仍需逐行检查。
- 主表按零起点 `row_index` 排列，重复标题也按行区分。`skipped` 表示不符合处理条件，`unscoreable` 表示无法评分，`incomplete` 表示只有部分有效证据，`failed` 表示计算未能给出有效结果。后两类请检查 `reason`、`failed_unit_ids` 和不完整片段证据。
- `weighted` 中 `gate_pass` 对应整条门控，`scored_length_ratio` 表示进入二级评分的片段长度占比。`direct` 不填加权分数列。正式结果、候选及未分型的区别见[验收约定](mvp.md)。
- `details/records.jsonl` 按记录保存 `parts`，依次为起点、终点和零起点的数组行索引。坐标从 1 开始，包含两端。索引为 `null` 的片段无法计算。`N > 0` 时，`features.npy` 每行 1,536 列，`probabilities.npy` 首列为一级概率，后 21 列按主表标签顺序保存二级概率，缺失用 `NaN`。

## 失败与切回旧版

`predict` 的常用退出码如下。失败时先查看标准错误，勿从已有目录猜测本次结果。

| 退出码 | 含义 |
|---|---|
| 0 | 成功 |
| 2 | 命令或参数用法错误 |
| 10 | 输入缺失或格式错误 |
| 11 | 配置、模型登记、依赖或设备问题 |
| 12 | 输出路径或状态冲突 |
| 20 | 完整性核验失败 |
| 30 | 计算失败 |
| 31 | 资源不足 |
| 32 | 文件读写错误 |

模块 `run` 和 `verify` 保留 0 成功、1 运行失败、2 用法错误的约定。安装器 `--check` 的 1 表示尚未就绪。

本版 wheel 只安装 `incfinder`。旧版预测脚本和 `tests/` 保留作历史回归。旧 `step`、`resume`、`export`、大于 1 的编码批量及旧目录中的分阶段文件不能直接迁入。新任务中断时保留 `.work`，解决原因后从原输入新开运行。

需要核查历史结果或继续旧版支持的任务时，退出本版环境，进入原工程并激活对应版本环境，核对原命令、配置、输入与回执。保留旧结果和工作目录原样。切回本版时重新执行本页的版本核对。旧版操作记录见[高级说明](../ADVANCED.md)及[示例附录](../examples/README.md)。

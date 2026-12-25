# 高级操作与回溯

> **旧版历史记录。** 下文中的“本版”指旧版标准工程。分步命令、恢复操作、安装方式和目录树仅用于原环境复核。当前候选请从[首页](README.md)开始，脚本与核验见[使用与迁移](docs/usage.md)。

[首页](README.md)提供日常完整预测，以下长程序仅供学习源码或开发复核，日常运行无需执行。本页保留显式指定模式的分步练习、原有 JSON 自动化与核验方法。先在本版工程根完成首页第 1、2 节。本页从第 3 节接续，使用同一 Bash 终端。只想读结果时，请直接打开新入口本次返回的 CSV。

`incfinder predict` 默认输出到 `outputs/完整编号/`。下文使用的 `python scripts/cli.py run` 要求显式模式，默认输出到 `runs/results/原编号/`。本页文件树采用脚本默认设置。若在私人配置中写了 `run_root`，请以实际返回的目录为准。脚本的 `step predict` 只运行 RF 步骤。保留原有结果与工作目录，按原计划恢复，不要自行改名。

## 3　运行 T6 并自动取得本次目录

以下各块在同一个 Bash 终端依次执行。请先核实 `--check` 退出 0。默认把结果放到工程下的 `runs`。先复制这一段，它只在当前终端定义取目录的函数，不生成文件。它将本次的完整 JSON 显示在终端，核对返回码、编号和运行回执后只把本次相对路径交给变量。新终端先重新激活环境并执行本段。

```bash
incfinder_dir() {
  local reply
  reply=$(python scripts/cli.py "$@") || return
  printf '%s\n' "$reply" >&2
  python -c '
import json, sys
from pathlib import Path
r = json.load(sys.stdin)
p = Path(r["directory"])
if r["code"] != 0 or p.name != r["run_id"] or not (p / "run.json").is_file():
    raise SystemExit("没有可用的本次运行目录")
print(p.resolve().relative_to(Path.cwd()))
' <<< "$reply"
}
```

从这里开始，`incfinder_dir run` 调用的就是 `python scripts/cli.py run`。默认使用 GPU。显式 CPU 时在下面两处模式名后、右括号前分别追加 `--device cpu`。没有显卡可直接复制文末的 CPU 示例。不要在单独的终端粘贴下游命令。看到错误即停止，修复后从当前整块重新运行。

```text
Incfinder/                              # 两次运行前
├── inputs/T6.fasta                   # 首页的六条合成记录
├── examples/expected/                  # T6 的 direct、weighted 参考主表，供只读比对
└── runs/results/                       # 脚本交付目录，每次以返回的完整路径为准
```

```bash
unset DIRECT WEIGHTED
DIRECT=$(incfinder_dir run \
  --input inputs/T6.fasta \
  --mode direct) &&
WEIGHTED=$(incfinder_dir run \
  --input inputs/T6.fasta \
  --mode weighted) &&
python scripts/cli.py verify \
  --source "$DIRECT" \
  --input inputs/T6.fasta &&
python scripts/cli.py verify \
  --source "$WEIGHTED" \
  --input inputs/T6.fasta
```

```text
Incfinder/                              # 两次运行后，verify 不增加文件
└── runs/results/
    ├── direct 的本次编号/               # 新增 8 件，结构同下
    └── weighted 的本次编号/
        ├── run.json                    # 新增，输入、规则、设备及各阶段摘要
        ├── sequence_results.csv        # 新增，6 行 38 列
        └── details/
            ├── prepared/record_map.tsv # 新增，原记录到单位
            ├── features/               # 新增，feature_index.tsv、features.npy、features.json
            └── prediction/             # 新增，probabilities.npz、prediction.json
```

两次运行和两次核验都应退出 0，返回 `"status":"SUCCESS"`、`"flow_status":"COMPLETE"`、`"files":8`。逐对核对 `run_id`，带原输入的核验还应有 `external_input=true`。下面三种状态取自 `summary.records`，`failed` 和 `incomplete` 都为 0。

| mode | record_count | map_count | unit_count | predicted | skipped | unscoreable |
|---|---:|---:|---:|---:|---:|---:|
| direct | 6 | 6 | 3 | 3 | 2 | 1 |
| weighted | 6 | 7 | 5 | 4 | 1 | 1 |

## 4　和固定答案比对

`verify` 只核本次交付与原始输入，无法单凭自有摘要判断软件输出是否符合参考值。下面只读取第 3 节结果及随附基准，文件树不变。

**比对预期。** `verify` 不读取参考答案。下面用 Python 标准库把两份新主表与随包的 [direct 参考表](examples/expected/direct/sequence_results.csv) 和 [weighted 参考表](examples/expected/weighted/sequence_results.csv) 分别比对。参考表由固定模型按本版计算规则生成，仅用于复现公开合成样例，见[来源与使用条件](THIRD_PARTY.md)。T6 原文件 SHA-256 为 `90288ba01b90a85af4d8e8247e739f3e77b76d5703aed396357c9dcbe4260b57`。其他练习或同名异内容的文件不能替代 T6。

在工程根复制整块，包含最后一行 `PY`。逐表核对表头、列序、原行序和 6×38 个值。空字段与字面量 `NA` 分开。仅 weighted 的有效长度占比、一级加权值和 21 个有效分数用有限数值比较，绝对差不超过 `1e-7`。其余逐字段精确匹配。

```bash
python - "${DIRECT:?请先完成第3节}" "${WEIGHTED:?请先完成第3节}" <<'PY'
import csv, math, sys
from pathlib import Path

def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, strict=True))
    if len(rows) != 7 or any(len(r) != 38 for r in rows):
        raise SystemExit(f"{path} 需要 1 行表头和 6 行数据，每行 38 列")
    return rows

for mode, root in zip(("direct", "weighted"), sys.argv[1:], strict=True):
    actual = Path(root) / "sequence_results.csv"
    ref = Path("examples/expected") / mode / actual.name
    if not root or actual.resolve() == ref.resolve():
        raise SystemExit("请使用本次运行的 directory")
    want, got = read_table(ref), read_table(actual)
    if want[0] != got[0]:
        raise SystemExit(f"{mode} 表头或列序不同")
    worst = 0.0
    for i, (a, b) in enumerate(zip(want[1:], got[1:])):
        for k, (x, y) in enumerate(zip(a, b)):
            where = f"{mode} row_index={i} {want[0][k]}"
            if mode == "weighted" and (k in (7, 8) or 12 <= k < 33) and x not in ("", "NA"):
                try:
                    value = float(y)
                except ValueError:
                    raise SystemExit(f"{where} 应为数值，实际 {y!r}")
                delta = abs(value - float(x))
                if not math.isfinite(value) or delta > 1e-7:
                    raise SystemExit(f"{where} 预期 {x}，实际 {y}")
                worst = max(worst, delta)
            elif x != y:
                raise SystemExit(f"{where} 预期 {x!r}，实际 {y!r}")
    print(f"{mode} PASS 6 x 38  max_abs={worst:g}")
PY
```

成功时输出 `direct PASS 6 x 38` 和 `weighted PASS 6 x 38`，每行还列出最大绝对差。两版 T6 主表对照均为 `max_abs=0`。失败时按首处差异排查输入字节、模式、版本、配置和设备。保留现场，不要改表、填空或放宽容差。该比对只检查这两份主表，无法证明中间数组完全相同，也不能评价预测准确率。

## 5　用自己的文件运行

下例先用公开的[酿酒酵母天然质粒 J01347.1](examples/J01347.1.fasta) 演练工程外来文件的用法。它来自 [ENA](https://www.ebi.ac.uk/ena/browser/view/J01347.1)，全长 6,318 bp。真实问题是如何从一条有原始登录号的记录核实模型输入、计算单位和最终输出。它不提供细菌 Inc 标签的真值。请保留标题和原始字节。

```text
Incfinder/                              # 演练前
└── examples/J01347.1.fasta             # 公开天然记录，原件不变
```

先在干净副本演练。目标已存在时此块停止，不覆盖已有文件。正式使用时跳过复制，自己把获准的 FASTA 放在 `data/query.fasta`。FASTQ 或 gzip 输入保留原扩展名，并在运行和核验两处使用同一真实相对路径。不要提交私人文件。

```bash
mkdir -p data &&
test ! -e data/query.fasta &&
cp -n examples/J01347.1.fasta data/query.fasta
```

```text
Incfinder/                              # 复制后，也是本次运行前
└── data/query.fasta                    # 新增，已在工程忽略范围内
```

使用第 3 节同一 Bash 终端。输入替换后应得到新的编号。自己的文件不与 T6 作数值比对。

```bash
unset RESULT
RESULT=$(incfinder_dir run \
  --input data/query.fasta \
  --mode weighted) &&
python scripts/cli.py verify \
  --source "$RESULT" \
  --input data/query.fasta
```

```text
Incfinder/                              # 运行后，以本次酵母原件为例
├── data/query.fasta                    # 未改动
└── runs/results/本次编号/               # 新增 8 件，细目同第 3 节
    ├── sequence_results.csv            # 新增，1 行 38 列
    ├── run.json                        # 新增，核验用的原始字节摘要
    └── details/                        # 新增，1 个单位和 1 行特征及相关材料
```

## 6　检查本次结果

- [ ] 正式运行和带原输入的核验均退出 0。两次 `run_id`、模式、记录数与目录一致，`flow_status=COMPLETE` 且核验返回 `external_input=true`。检查 `summary.records` 的各状态数之和与原输入记录数一致。
- [ ] 查看 `sequence_results.csv` 和 `run.json`。主表一条输入一行、38 列，`row_index` 从 0 连续递增。同名记录也各占一行。用只读方式查看，避免电子表格改写标识、空字段或精度。
- [ ] 对照 `details/prepared/record_map.tsv` 与 `map_count`。有计算单位时还应有 `details/features/` 下的 `feature_index.tsv`、`features.npy`、`features.json` 及 `details/prediction/` 下的 `probabilities.npz`、`prediction.json`。默认 8 件，零单位时只有主表、运行回执和映射共 3 件。可选导出另计。
- [ ] 逐条看 `status` 与 `reason`。对 `skipped`、`unscoreable` 核实输入及长度。对 `failed`、`incomplete` 追查 `failed_unit_ids`、`prediction.json` 的 `failures` 和错误输出。`COMPLETE` 表示交付完成，仍需判断每条结果能否使用。

## 7　从一行主表追溯到输入和版本

回到第 3 节的 `WEIGHTED`。用 `row_index=1` 定位第二条 `A second`，不能只搜 `record_id=A`。用映射中的 `unit_id` 和 `unit_sha256` 核对特征索引，再用零基 `feature_index` 读取矩阵和七个数组的对应行。以下只读取已有结果。

```bash
python - "${WEIGHTED:?请先完成第3节}" <<'PY'
import csv, json, sys
from pathlib import Path
import numpy as np

root = Path(sys.argv[1])
def rows(name, sep="\t"):
    with (root / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=sep))

row = rows("sequence_results.csv", ",")[1]
print(row["row_index"], row["header"], row["result"])
parts = rows("details/prepared/record_map.tsv")
index = rows("details/features/feature_index.tsv")
units = {}
for part in parts:
    if part["row_index"] == row["row_index"] and part["plan_status"] == "ready":
        units[part["unit_id"]] = part["unit_sha256"]
        print(part)
positions = []
for item in index:
    if item["unit_id"] in units:
        if units[item["unit_id"]] != item["unit_sha256"]:
            raise SystemExit("单位摘要不符")
        positions.append(int(item["feature_index"]))
        print(item)
if positions != [1, 2]:
    raise SystemExit("请检查是否为 T6 的 weighted 结果")
x = np.load(root / "details/features/features.npy", allow_pickle=False)
print(x.shape)
with np.load(root / "details/prediction/probabilities.npz", allow_pickle=False) as data:
    print(data.files)
    print(data["stage1"][positions].tolist(), data["gate"][positions].tolist())
    print(np.isnan(data["stage2"][positions]).sum())
run = json.loads((root / "run.json").read_text(encoding="utf-8"))
print(run["run_id"], run["input_sha256"], run["flow_status"])
PY
```

这条记录共 20,000 bp。两个单位 `R000001_S001`、`R000001_S002` 的闭区间分别为 1 至 10,000 和 10,001 至 20,000，各占 0.5。特征矩阵形状为 `(5, 1536)`，对应第 1、2 号行。一级值 `0.20000000298023224` 和 `0.17800000309944153` 的加权和为 `0.18900000303983688`。两片都未过门，二级 42 个位置均缺失，主表为 `predicted`、`gate_pass=0`、`Inc Unclassified`、命中数 0。direct 同一行因 `above_maximum_length` 跳过。自己的输入按实际行号、映射与就绪单位查找，不能套用这两个索引。

长期复核请一起保留以下材料，私有路径和回执仅在本机保存。

1. 原输入字节、运行命令、终端回显和**整个结果目录**。在 `run.json` 核 `input_sha256`、`input_info`、`length_mode`、`plan`、`environment` 及 `files`。重压缩会改变输入摘要。
2. 当时的配置、环境文件及实际包版本。查 `stages.encode` 和 `stages.predict` 的 `config_source`、`plan`、`rules_sha256` 与 `implementation`。按实际阶段查，零单位时没有编码和预测。
3. 对应工程的成功安装回执 `.install/receipts/<install_id>.json` 和当时的资产、分发、计算清单及阈值。按 `location`、`items`、各文件摘要和配置核对登记，保存对应 `install_id` 与 `run_id` 的关系。运行回执不能单独确定唯一的安装编号或源码提交。
4. 软件提交号或下载包及其摘要。另存文件清单与校验值，在有权保留的范围内保存外部材料或其固定来源。跨机时重新登记，先用原输入核验旧结果，再在新目录复跑比较。

## 实测范围和常见问题

此前在 WSL Ubuntu 用独立环境完成自备 NTv3 的 7 个文件和 4 份配套源码后的 RF 冷获取、校验登记、离线复用、T6 双模式与带原输入核验。原生 Linux 已验证复用已有文件和独立登记，T6 在 CPU 及 V100 上以 FP32、批量 1 编码，RF 使用 CPU。原生环境未重复在线冷取，此前脚本的 Linux 缺省路径在 WSL Ubuntu 的 RTX 5070 Ti Laptop GPU 实测。原生 V100 记录来自先前显式 GPU 运行。结论限所测环境与输入。

| 现象 | 处理 |
|---|---|
| 依赖求解失败或找不到模块 | 核对平台、Conda 环境、Python 版本和当前目录。不要混用别的工程解释器 |
| 检查退出 1 或业务退出 11 | 先排查配置空值、目录及版本，再按 `--check` 提示补缺或登记。配置错误时不要手工修改回执 |
| CUDA unavailable | 核实设备可见性、驱动和支持该卡的 PyTorch 构建。需要 CPU 时新建任务并显式选择。此前失败的 GPU 任务要恢复 GPU 条件后才能继续 |
| 网络中断、安装未启用 | 保留缓存和标记，按同一来源重试。若已合法备齐全部原件，可在无未完成事务的独立目标离线登记 |
| 业务退出 20 或 21 | 保留失败现场，检查输入及依赖文件摘要，找回原件或新建运行。不要覆盖旧结果 |
| 资源不足或目录忙 | 检查主机内存、磁盘和设备占用，等已有写入结束。未完成的工作按下文恢复 |

## 逐模块跟做

使用第 3 节的 `incfinder_dir`，保留同一个 Bash 终端。下面只处理 `examples/J01347.1.fasta`。每个树形图展示相关业务文件。路径中的“本次编号”来自返回值，命令由 `REVIEW` 传递。树上的说明字和编号不需要输入。切到 CPU 时只在 `step encode` 追加 `--device cpu`。每步成功再做下一步。

### read　看第 0 条。预览检查格式，没有交付物。

```text
Incfinder/                       # read 执行前，只列此练习
└── examples/J01347.1.fasta      # 只读
```

```bash
python scripts/cli.py step read \
  --input examples/J01347.1.fasta \
  --row-index 0
```

```text
Incfinder/                       # read 执行后，新增 0 件，只列此练习
└── examples/J01347.1.fasta      # 只读
```

### prepare　建练习号。保留原序、坐标和单位身份。

```text
Incfinder/                       # prepare 执行前，只列此练习
└── examples/J01347.1.fasta      # 只读
```

```bash
unset REVIEW
REVIEW=$(incfinder_dir step prepare \
  --input examples/J01347.1.fasta \
  --mode weighted)
```

```text
Incfinder/                       # prepare 执行后，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 2 件
    ├── run.json   # 新增
    └── details/prepared/record_map.tsv   # 新增
```

### encode　按索引编码。预期 1 行、1,536 个 float32。

```text
Incfinder/                       # encode 执行前，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 2 件
    ├── run.json
    └── details/prepared/record_map.tsv
```

```bash
python scripts/cli.py step encode \
  --source "${REVIEW:?请先完成 prepare}"
```

```text
Incfinder/                       # encode 执行后，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 5 件
    ├── run.json   # 更新阶段及摘要
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv   # 新增
    ├── details/features/features.npy   # 新增
    └── details/features/features.json   # 新增
```

### predict　两阶段 RF 使用 CPU。未过门的位置保留缺失。

```text
Incfinder/                       # predict 执行前，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 5 件
    ├── run.json
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    └── details/features/features.json
```

```bash
python scripts/cli.py step predict \
  --source "${REVIEW:?请先完成 prepare}"
```

```text
Incfinder/                       # predict 执行后，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 7 件
    ├── run.json   # 更新阶段及摘要
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    ├── details/features/features.json
    ├── details/prediction/probabilities.npz   # 新增
    └── details/prediction/prediction.json   # 新增
```

### aggregate　按整条长度汇总，保留中间判断。

```text
Incfinder/                       # aggregate 执行前，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 7 件
    ├── run.json
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    ├── details/features/features.json
    ├── details/prediction/probabilities.npz
    └── details/prediction/prediction.json
```

```bash
python scripts/cli.py step aggregate \
  --source "${REVIEW:?请先完成 prepare}"
```

```text
Incfinder/                       # aggregate 执行后，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 8 件
    ├── run.json   # 更新阶段及摘要
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    ├── details/features/features.json
    ├── details/prediction/probabilities.npz
    ├── details/prediction/prediction.json
    └── record_results.jsonl   # 新增
```

### write　写一行 38 列的主表，保留明细。

```text
Incfinder/                       # write 执行前，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 8 件
    ├── run.json
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    ├── details/features/features.json
    ├── details/prediction/probabilities.npz
    ├── details/prediction/prediction.json
    └── record_results.jsonl
```

```bash
python scripts/cli.py step write \
  --source "${REVIEW:?请先完成 prepare}"
```

```text
Incfinder/                       # write 执行后，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 9 件
    ├── run.json   # 更新阶段及摘要
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    ├── details/features/features.json
    ├── details/prediction/probabilities.npz
    ├── details/prediction/prediction.json
    ├── record_results.jsonl
    └── sequence_results.csv   # 新增
```

### verify　带原输入逐项核验，external_input 应为 true。

```text
Incfinder/                       # verify 执行前，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 9 件
    ├── run.json
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    ├── details/features/features.json
    ├── details/prediction/probabilities.npz
    ├── details/prediction/prediction.json
    ├── record_results.jsonl
    └── sequence_results.csv
```

```bash
python scripts/cli.py verify \
  --source "${REVIEW:?请先完成 prepare}" \
  --input examples/J01347.1.fasta
```

```text
Incfinder/                       # verify 执行后，新增 0 件，只列此练习
├── examples/J01347.1.fasta      # 只读
└── runs/review/本次编号/        # 9 件
    ├── run.json
    ├── details/prepared/record_map.tsv
    ├── details/features/feature_index.tsv
    ├── details/features/features.npy
    ├── details/features/features.json
    ├── details/prediction/probabilities.npz
    ├── details/prediction/prediction.json
    ├── record_results.jsonl
    └── sequence_results.csv
```

**练习与正式运行。** 完整练习保留 9 件，零单位练习跳过编码和预测，保留 4 件。练习内重算同一步时需明确加 `--replace`，由程序核对登记上游、替换本组并使下游失效。正式交付不接受该参数。输入或模式改变时重新 prepare。若留下 `.committing`，隔离该目录，保留备份，从可信副本恢复。

## 保留原件再复算

使用第 5 节成功返回的 `RESULT`。以下操作只复用该编号，从汇总开始建立新编号，给正式结果额外保留一份逐条 JSONL。仅在 weighted 重新准备片段时才能加 `--export fragments`。从写表开始时需已有经核验的 JSONL。

```text
Incfinder/                              # 复算前
└── runs/results/原编号/                 # 已核验 8 件
```

```bash
unset DETAIL
DETAIL=$(incfinder_dir run \
  --source "${RESULT:?请先完成第5节}" \
  --from-stage aggregate \
  --export record-results) &&
python scripts/cli.py verify \
  --source "$DETAIL" \
  --input data/query.fasta
```

```text
Incfinder/                              # 复算后
└── runs/results/
    ├── 原编号/                          # 保留不动
    └── 新编号/                          # 新增 9 件
        ├── record_results.jsonl         # 新增，汇总明细
        └── 第 5 节相同结构的 8 件         # 新编号独立留存
```

### 中断恢复

`resume` 只接续原正式任务的 `.work`。先恢复计划依赖的环境。原来计划在 GPU 运行时不能在恢复命令上切换为 CPU。若改用 CPU，需从输入另起新任务。下面给出单独演练，只有在已知当前工程没有其他任务，且本段运行产生了唯一新工作目录时，才设置 `WORK`。在发生错误的同一终端使用，运行成功或无法确认时不会选择旧目录。外部直接终止整个终端时需依据保留的运行号和原件另行确认，不能按时间猜目录。

```text
Incfinder/                              # 开始前
├── inputs/T6.fasta
└── runs/.work/                         # 本例要求没有任务
```

```bash
unset WORK FINISHED
if python -c 'from pathlib import Path; p=Path("runs/.work"); raise SystemExit(p.exists() and any(d.is_dir() for d in p.iterdir()))'; then
  if ! FINISHED=$(incfinder_dir run \
    --input inputs/T6.fasta \
    --mode direct); then
    WORK=$(python - <<'PY'
import hashlib, json
from pathlib import Path
folders = [p for p in Path("runs/.work").glob("*") if p.is_dir()]
if len(folders) != 1:
    raise SystemExit("无法锁定唯一目录")
p = folders[0]
r = json.loads((p / "run.json").read_text())
if (p.name != r["run_id"] or r["length_mode"] != "direct"
        or r["input_sha256"] != hashlib.sha256(Path("inputs/T6.fasta").read_bytes()).hexdigest()):
    raise SystemExit("任务与输入不符")
print(p)
PY
)
  fi
else
  echo "已有任务，停止本例"
fi
```

```text
Incfinder/                              # 编码失去设备时，亦为恢复前
└── runs/.work/原编号/
    ├── run.json                        # 新增，原计划
    ├── details/prepared/record_map.tsv  # 新增，已完成阶段
    └── failure.json                    # 检测到设备错误时新增
```

如果第一次就成功，直接核验 `FINISHED`，跳过下面的恢复命令。若确属可恢复故障且已排除原因，保留同一终端变量。

```bash
if [ -n "${WORK:-}" ]; then
  FINISHED=$(incfinder_dir resume \
    --source "$WORK") &&
  unset WORK
fi
if [ -n "${FINISHED:-}" ]; then
  python scripts/cli.py verify \
    --source "$FINISHED" \
    --input inputs/T6.fasta
fi
```

```text
Incfinder/                              # 恢复完成后
└── runs/results/原编号/                 # 原编号交付，补齐第 3 节的 8 件
```

只从 `write` 复算后若中断，保留来源正式目录及其中的 `record_results.jsonl`，对原 `.work` 目录使用上面的恢复命令。无论写表前中断，还是写完尚未发布，恢复均先锁定并核验来源，再用同一份明细核对进度和最终主表。新回执记录 `from_stage`，旧回执用已复用的汇总阶段和来源证据识别。缺证或损坏会停止恢复，原进度保留。可用的来源恢复后再续跑。若需要重新汇总，请另从 `aggregate` 发起复算。独立 `verify` 仍可只读核查已交付的默认结果，无须原始明细。

核查支持 `--scope all` 或任一产物阶段。默认只检查已登记材料，加 `--input` 可比对原件。终端状态 0 表示本次动作成功。分步或核验成功仍可能处于 INCOMPLETE。正式交付同时确认 COMPLETE、记录计数和独立核验。返回 1 表示内部错误，2 参数，10 原件，11 环境或配置，12 当前状态，20 一致性损坏，21 缺证，30 计算，31 资源，32 读写，40 目录忙。外部终止单列。分步不能跳过前置，两个模式均不支持在正式目录替换。每个动作和 step 均提供 `--help`。

## 结果解释和核对

- `row_index` 从 0 开始，同名和相同内容照常独立计算。单位编号含原始位置和从 1 开始的片段号。坐标两端包含。仅 ready 分配连续的 feature_index，重复内容仍有独立行。映射为 13 列，索引 4 列，矩阵为 N×1536 的 float32，概率包含七个按特征行对齐的数组。禁止依赖 ID 去重或仅比较文件名。
- 读取支持折行、gzip、大小写和缺标题。FASTQ 的质量总长须与序列一致。边界损坏停止整次运行。已知空为 0，可靠定位但序列无法解码时跳过，长度记未知。原始标题或 ID 中的 NA 仍是原文。
- `status=predicted` 且无正式命中时结果为 Inc Unclassified，查看 gate_pass 区分未过门控和通过后无命中。后者单位状态为 Inc_no_call。其余状态 skipped、unscoreable、incomplete、failed 的正式三格为 NA。全 N 不属于计算失败。已知空列表写空字段，未知或不适用写 NA。多标签按固定列序用半角分号连接。候选和不完整证据不增加正式计数。
- weighted 保持全长分母。仅在全长门控通过且完整时报告 21 个分数。direct 对应列为 NA。CSV 采用 UTF-8 BOM，有限浮点按 binary64 最短可回读十进制写出。不要根据电子表格显示位数重新判定。表头及固定顺序见 [计算定义](config/contract.json)。
- 异常检查可以在已有结果上运行 `verify` 并选取未生成的阶段，预期返回 12。回执能核对登记与实际文件，无法独自证明整套材料未被替换。需要独立归档外部摘要。

能定位到单个单位的无效概率或明确的单位错误会记入 `prediction.json` 的 `failures`。已有的第一阶段概率及门控保留，未知标签保留缺失。其他单位继续计算。整条没有有效结论时标为 failed，有有效片段但不完整时标为 incomplete。若全部计划单位失败，或出现共享模型错误、缺少正常对照且无法归因的模型异常，返回 30，停止发布。可查 `.work` 内已完成的阶段和失败记录。

## 可选的 CPU 示例

如果已经在第 2 节登记好材料，且明确要在 CPU 上编码，可直接运行下面的完整命令。仍在同一工程根，使用第 3 节定义的取目录函数。输入是第 5 节同一份酵母原件。命令覆盖当前设备选择，不会改个人配置，也不会恢复旧 GPU 任务。

```text
Incfinder/                         # 开始前
└── examples/J01347.1.fasta         # 已随附
```

```bash
unset CPU_RESULT
CPU_RESULT=$(incfinder_dir run \
  --input examples/J01347.1.fasta \
  --mode weighted \
  --device cpu) &&
python scripts/cli.py verify \
  --source "$CPU_RESULT" \
  --input examples/J01347.1.fasta
```

```text
Incfinder/                         # 完成后
└── runs/results/本次编号/          # 新增 8 件，原输入核验不增加文件
    ├── run.json                   # 本次编码计划为 cpu
    ├── sequence_results.csv       # 1 行，门控 0
    └── details/                   # 映射、特征和预测共 6 件
```


另见[七份示例](examples/README.md)和[材料来源](THIRD_PARTY.md)。

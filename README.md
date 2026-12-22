# IncFinder MVP · GitHub 标准版

本地 Linux 命令行工具，处理 FASTA、FASTQ 及其 gzip 文件。`direct` 对整条记录评分，`weighted` 按片段长度汇总。每次正式运行先看终端返回的 `directory`，再打开其中的 `sequence_results.csv`。同名记录不会合并。

**第一次使用**　获取源码和创建环境 → 准备模型 → 运行 T6 两种模式 → 核验并对照主表 → 换成自己的输入 → 检查文件 → 追溯单行。没有模型时也能先做环境自检和零单位练习。训练、批次级续跑和集群调度不在本版范围内。

## 1　获取源码和创建环境

以下命令在 **Linux x86-64 或 WSL Ubuntu 的 Bash** 中执行。先安装支持 SHA-256 仓库的 Git 和已初始化 Bash 的 Conda。也可在本仓库选择 Code → Download ZIP，解压后从包含 `environment.yml`、`scripts/` 和 `tools/` 的目录开始。用 ZIP 时请保存下载地址、对应提交和 ZIP 摘要。请勿在浏览器预览页复制源码。

在可写的父目录执行一次。目标目录须尚不存在。后文始终从工程根目录运行。

```bash
git clone https://github.com/chrisjack007/IncFinder_MVP_GitHub.git
cd IncFinder_MVP_GitHub
git rev-parse HEAD
```

首次使用时按[环境文件](environment.yml)创建环境。已有同名环境时先确认版本，不要覆盖。两版独立安装时可把 `IncFinder_Reconstruct` 换成各自的新环境名，同时改下方的激活命令。

```bash
conda env create \
  --name IncFinder_Reconstruct \
  --file environment.yml
conda activate IncFinder_Reconstruct
python --version
python scripts/cli.py --help
python tools/model_install.py --help
python -m pytest -p no:cacheprovider -q tests
```

已装好环境后，新终端只需回到工程根并激活该环境。参考版本为 Python 3.12.15，完整回归为 596 项通过。测试用小型受控数据和本地回环，不验证真实模型是否就绪。[直接依赖](requirements.txt)不能单独固定 CUDA 或数学库构建。环境文件指定 PyTorch 的 Linux CUDA 12.9 构建，默认运行用 CPU。其他平台、替换构建或 GPU 组合需另验。

**可选的无模型检查。** 第一个命令预览零基位置 1，第二个生成结果。Z 的两条记录均无可计算单位，预期 `record_count=2`、`unit_count=0`、`files=3`。它不能替代 T6。

```bash
python scripts/cli.py step read \
  --input examples/Q0.fastq \
  --row-index 1
python scripts/cli.py run \
  --input examples/Z.fasta \
  --mode weighted
```

## 2　模型准备

**默认路径**　使用工程内三个目录，不创建配置、不传 `--config`。先核实条款，自备下面的 7＋4 件。若只缺 RF，运行 `python tools/model_install.py`。已有全部 13 件则运行 `python tools/model_install.py --offline`。两种情况最后都运行 `python tools/model_install.py --check`，退出 0 后再跑 T6。

三类材料合计约 25.48 GiB。已有 7＋4 件时，首次补齐 RF 需传输约 23.05 GiB，在 RF 所在卷为两件成品和 22 卷缓存预留约 44.34 GiB **额外空间**，另留环境、临时文件和输出余量。主机内存也要容纳约 22.86 GB 的第二阶段整件及加载开销。下方实测配置仅供参考。


### 获取文件

使用前请阅读 [LICENSE](LICENSE) 和 [第三方材料说明](THIRD_PARTY.md)。请分别按两个 Hugging Face 仓库的要求取得访问资格，核实适用条款和用途。项目不随源码分发模型及上游实现。安装器只核对技术条件，不代办授权或要求再次接受上游许可。向他人转交、建立镜像、提供对外服务或商用前须另行核实权利。

| 材料与官方来源 | 默认目录 | 准备方式 |
|---|---|---|
| [NTv3 权重及随附文件](https://huggingface.co/InstaDeepAI/NTv3_650M_pre/tree/5e6050bed864a5a8fb32481096bf555495316b31) | `models/ntv3/` | 自行取得固定修订的 7 件原件。本版未开放自动下载 |
| [NTv3 配套源码](https://huggingface.co/InstaDeepAI/ntv3_base_model/tree/27682ed2f537a4c4fcc356b6b8201e7dfceca602) | `vendor/ntv3/` | 自行取得固定修订的 4 份原件。安装器在任何模式下都不会联网探测或下载这些文件 |
| [IncFinder RF 权重](https://github.com/chrisjack007/IncFinder_showcase/releases/tag/v0.5.0rc2) | `models/rf/` | 复用两份完整权重，或允许安装器按需从原发行页获取缺件 |

从[分发清单](config/model_delivery.json)查固定修订和发行标签，从[资产清单](config/assets.json) 查原始文件名、大小及 SHA-256。请按[权重说明](models/README.md)和[源码说明](vendor/README.md)放好文件，保留来源与许可文本。不要加载来历不明的源码或 joblib 文件。不要将凭据交给安装器、写入配置或放入仓库。

### 选择目录

使用上表默认位置时无需另建配置。外置模型可参照[配置示例](config/local.example.json)设置 `nt_dir`、`vendor_dir`、`rf_dir`，分别指向同一版本的三个专用目录。三个键须全给或全省略。不要使用链接、重叠路径或混入无关文件。

安装、检查与业务命令使用同一份配置。显式 `--config FILE` 优先，其次为工程的 `config/local.json`，两者都没有才用默认值。只选整份配置，指定文件缺失、重复字段、部分目录键或解析错误都会停止。安装器不写回配置。命令参数中的相对路径以启动目录为准，配置内的相对路径以工程根为准。工程外的目录请使用绝对路径。

**可选的自定义路径。** 如果文件已放在工程外，推荐在当前工程使用一份私有配置。只在第一次且没有现成配置时执行以下命令。打开新文件，把三个目录全部改成实际绝对路径，保留 CPU 和 `batch_size=1` 即可。不要公开这个文件。后续命令直接使用它，无需配置变量。

```bash
cp -n config/local.example.json config/local.json
```

### 安装或复用

用 `python tools/model_install.py --help` 查看说明。根据文件所在位置选择一种方式，以下示例互为替代。

**已有完整文件，原地登记。** 只核验目标目录，不联网、不复制、不写模型。首次登记不要求旧回执。

```bash
python tools/model_install.py \
  --offline
```

**从自备目录离线导入。** 将路径换成自己的材料根目录，目录下应有上表所列三个子目录。安装器先核对来源的全部 13 件，再按需复制到目标。同址免复制，来源缺损立即停止，离线模式不会转为联网。

```bash
python tools/model_install.py \
  --offline /data/IncFinder_Offline/0.5.0rc2
```

**只缺 RF 权重，允许联网补齐。** 安装器先核验自备文件，复用合格材料，只在缺少 RF 文件时按需从原发行页获取。若 NTv3 材料缺失，请先按提示补齐再重试。

```bash
python tools/model_install.py
```

**仅在配置文件本身也位于工程外时使用。** 将填好的配置文件绝对路径读入 `SETTINGS`，输入时不加引号。`--offline DIR` 指定材料来源，`--config` 选择目标配置。以下以原地登记为例。没有外部配置文件就跳过本段，传入空字符串会报错。

```bash
read -r -p '外部配置文件的绝对路径 ' SETTINGS
```

```bash
python tools/model_install.py \
  --config "$SETTINGS" \
  --offline
```

### 只读检查与退出码

安装器核对 Python 3.12 和 `requirements.txt` 中的运行依赖版本（不含测试用的 pytest），不加载模型。回执仅在本机、当前系统用户和本工程目录下有效。换机器、换用户或复制工程后，请用自己的合规材料重新核验和登记。保留旧回执供追溯，旧格式不能用作新登记。

```bash
python tools/model_install.py --check
```

仅当上一节选择了工程外的配置文件时改用下列命令。

```bash
python tools/model_install.py \
  --config "$SETTINGS" \
  --check
```

检查完整材料需读取约 27.36 GB，分别报告文件完整性、兼容性、本工程登记和技术就绪情况。`--check` 不联网、不加载、不交互、不写入、不启用，与两种 `--offline` 形式互斥。业务结果用 `scripts/cli.py verify` 核查。

| 退出码 | 含义和处理 |
|---|---|
| 0 | 安装或登记成功。纯检查返回 0 表示技术就绪，文件完整、兼容且登记有效，安装事务允许使用 |
| 1 | 安装失败，或检查未就绪、核查失败。**文件完整、兼容但未登记时也返回 1**。此时按上面的原地登记示例保留相同配置，登记后重新检查 |
| 2 | 参数用法错误。检查选项组合与所需路径 |

### 回执、重试与迁移

安装或复用时，每个工程在自己的 `.install/receipts/` 下保存技术回执。回执按工程阈值、7 个 NTv3 模型文件、4 份配套源码、2 份 RF 权重的顺序列出明细，区分来源允许的获取方式、实际传输、文件校验和启用结果。未发出网络请求时，不能从本机文件推断上游访问是否可用。帮助、参数错误和纯检查不生成回执。`run.json` 另记业务运行。回执含本机位置，请勿公开。

安装中断后保留 `.incfinder-cache/` 和事务标记 `.incfinder-pending`，修复原因后按原配置、来源和联网方式重跑原命令。只有来源、偏移、已收摘要、强 ETag 和响应区间匹配时才续传。每次尝试使用新编号，有依据才关联前一次。已损坏或版本不符的目标不会被覆盖，请保留原件，在新的专用目录准备正确版本。

若最终写回执失败，新文件不能启用。原有合格且已登记的模型仍可用。请核对写权限后按原命令重试，不要手工删除事务标记或用原地登记跳过失败步骤。加载前再次核实登记、版本、事务和所需文件的大小及摘要。

同一用户可在不同工程复用自己的合格文件，每个工程都须独立核验并登记。旧版回执、另一工程的回执或迁移前的记录均不能代替本次登记。更换机器时请重新核实适用条款和文件。不同用户应隔离工程、配置、模型和回执，本版不支持多人共用私人模型或共同写入工程。

### 配置键

| 键 | 含义 |
|---|---|
| nt_dir、vendor_dir、rf_dir | 依次直接包含 7 件 NTv3 模型文件（`models/ntv3`）、4 件配套源码（`vendor/ntv3`）、`models/rf` 下的 stage1.joblib 与 stage2.joblib 的目录。阈值使用工程内的 config/thresholds.tsv |
| run_root | 输出根目录，默认 runs。配置中的相对目录以工程根为准，命令行的相对输入和输出路径以启动目录为准 |
| device、batch_size | cpu 或 cuda，正整数为同时编码的上限，缺省 cpu 和 1。相同补齐宽度的单位允许合批 |
| threads、rf_block、max_batch_bases | PyTorch 主机线程数、RF 分块行数、编码批次碱基预算。缺省 4、512、10112。单个单位独立成批时仍会尝试计算，资源不足会停止 |

参考环境使用 CUDA 12.9、禁用 TF32，本地 12 GiB 显存、约 46 GiB WSL 可见内存。第二阶段权重约 22.86 GB，加载和预测会用到更多主机内存。整卡占用、进程 RSS 和框架显存不能相互替代。后台重定向 stderr 可留日志。结果目录不自动增加日志文件。模型只从本地读，命令执行时不需要旧工程或教学版。

进度中的速度取本阶段最近约 60 秒的工作量差和时间差。稀疏更新保留窗口前沿的一个样本，实际间隔见 `window`。阶段切换后重新采样。编码和预测分别显示实际批量、units/s 和 bp/s，两段预测的分母分别为全部计划单位数和实际通过第一段门控的单位数。观测不足、总量未知或零工作量时 ETA 可为 NA。交互终端最快每秒刷新一次，后台每分钟追加摘要，阶段切换即时输出。资源每 2 或 5 秒采样一次，取不到的值记为 NA。累计有效时间不含恢复前的等待。

## 3　用 T6 跑通两种模式

使用原始 [T6.fasta](examples/T6.fasta)，保留标题、折行和换行符。请在同一 Bash 终端逐块执行。下文默认从本工程读取配置。采用工程外配置文件时，给每条 `run` 命令追加相同的 `--config "$SETTINGS"`。每次看标准输出最后一行 JSON，复制 `directory` 的值，去掉 JSON 引号。默认路径为 `runs/results/<run_id>/`，两次编号不同。`--out-dir` 可改输出根，不要指向已有结果目录。

```bash
python scripts/cli.py run \
  --input examples/T6.fasta \
  --mode direct
```

```bash
read -r -p '粘贴 direct 的 directory 值 ' DIRECT
```

```bash
python scripts/cli.py run \
  --input examples/T6.fasta \
  --mode weighted
```

```bash
read -r -p '粘贴 weighted 的 directory 值 ' WEIGHTED
```

两次均应退出 0，返回 `"code":0`、`"status":"SUCCESS"`、`"flow_status":"COMPLETE"`、`"files":8`。对照以下实测值，后三列来自 `summary.records`。两种模式的 `failed` 和 `incomplete` 均为 0。

| mode | record_count | map_count | unit_count | predicted | skipped | unscoreable |
|---|---:|---:|---:|---:|---:|---:|
| direct | 6 | 6 | 3 | 3 | 2 | 1 |
| weighted | 6 | 7 | 5 | 4 | 1 | 1 |

## 4　先核验本次交付，再比对参考主表

**核验原件和交付。** 分别检查目录、登记文件、摘要和原始输入。两条命令都应退出 0，返回的 `run_id` 与各自运行相同，`flow_status` 为 `COMPLETE`，`external_input` 为 `true`。省略 `--input` 无法确认手边的原文件。

```bash
python scripts/cli.py verify \
  --source "$DIRECT" \
  --input examples/T6.fasta
python scripts/cli.py verify \
  --source "$WEIGHTED" \
  --input examples/T6.fasta
```

**比对预期。** `verify` 不读取参考答案。下面用 Python 标准库把两份新主表与随包的 [direct 参考表](examples/expected/direct/sequence_results.csv) 和 [weighted 参考表](examples/expected/weighted/sequence_results.csv) 分别比对。参考表来自同版计算规则及固定模型的 WSL Ubuntu、CPU、批量 1 实跑，仅用于复现公开合成样例，见[来源与使用条件](THIRD_PARTY.md)。T6 原文件 SHA-256 为 `90288ba01b90a85af4d8e8247e739f3e77b76d5703aed396357c9dcbe4260b57`。随包 D0 练习或其他同名文件不能替代 T6。

在工程根复制整块，包含最后一行 `PY`。逐表核对表头、列序、原行序和 6×38 个值。空字段与字面量 `NA` 分开。仅 weighted 的有效长度占比、一级加权值和 21 个有效分数用有限数值比较，绝对差不超过 `1e-7`。其余逐字段精确匹配。

```bash
python - "$DIRECT" "$WEIGHTED" <<'PY'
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

成功时输出 `direct PASS 6 x 38` 和 `weighted PASS 6 x 38`，每行还列出最大绝对差。两版 CPU 参考运行均为 `max_abs=0`。失败时按首处差异排查输入字节、模式、版本、配置和设备。保留现场，不要改表、填空或放宽容差。该比对只检查这两份主表，无法证明中间数组完全相同，也不能评价预测准确率。

## 5　运行自己的数据

先完成上面的样例。将获准处理的单份 FASTA、FASTQ 或其 gzip 原件放在工程外，保留原文件。输入路径时直接粘贴绝对路径，路径含空格也不要加引号。以下以 weighted 为例。需要逐整条评分时将模式改为 direct，超出长度上限的记录会跳过。

```bash
read -r -p '输入文件的绝对路径 ' INPUT
```

```bash
python scripts/cli.py run \
  --input "$INPUT" \
  --mode weighted
```

记录这次的 `run_id` 和 `directory`，不要沿用 T6 的目录。将这次返回的路径读入 `RESULT`，再核查原输入。自己的样本没有随包预期表，不要用 T6 的数值作判据。

```bash
read -r -p '本次自有输入的 directory 值 ' RESULT
```

```bash
python scripts/cli.py verify \
  --source "$RESULT" \
  --input "$INPUT"
```

## 6　检查本次结果

- [ ] 正式运行和带原输入的核验均退出 0。两次 `run_id`、模式、记录数与目录一致，`flow_status=COMPLETE` 且核验返回 `external_input=true`。检查 `summary.records` 的各状态数之和与原输入记录数一致。
- [ ] 查看 `sequence_results.csv` 和 `run.json`。主表一条输入一行、38 列，`row_index` 从 0 连续递增。同名记录也各占一行。用只读方式查看，避免电子表格改写标识、空字段或精度。
- [ ] 对照 `details/prepared/record_map.tsv` 与 `map_count`。有计算单位时还应有 `details/features/` 下的 `feature_index.tsv`、`features.npy`、`features.json` 及 `details/prediction/` 下的 `probabilities.npz`、`prediction.json`。默认 8 件，零单位时只有主表、运行回执和映射共 3 件。可选导出另计。
- [ ] 逐条看 `status` 与 `reason`。对 `skipped`、`unscoreable` 核实输入及长度。对 `failed`、`incomplete` 追查 `failed_unit_ids`、`prediction.json` 的 `failures` 和错误输出。`COMPLETE` 表示交付完成，仍需判断每条结果能否使用。

## 7　从一行主表追溯到输入和版本

回到第 3 节的 `WEIGHTED`。用 `row_index=1` 定位第二条 `A second`，不能只搜 `record_id=A`。用映射中的 `unit_id` 和 `unit_sha256` 核对特征索引，再用零基 `feature_index` 读取矩阵和七个数组的对应行。以下只读取已有结果。

```bash
python - "$WEIGHTED" <<'PY'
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

Linux x86-64 下已在 WSL Ubuntu 用独立环境完成自备 7＋4 件后的 RF 冷获取、校验登记、离线复用、T6 双模式与带原输入核验。原生 Linux 已验证复用已有文件和独立登记，T6 在 CPU 及 V100 上以 FP32、批量 1 编码，RF 使用 CPU。原生环境未重复在线冷取，其他 GPU、系统、任意样本及外部科学性能不在这些结论内。

| 现象 | 处理 |
|---|---|
| 依赖求解失败或找不到模块 | 核对平台、Conda 环境、Python 版本和当前目录。不要混用别的工程解释器 |
| 检查退出 1 或业务退出 11 | 先排查配置空值、目录及版本，再按 `--check` 提示补缺或登记。配置错误时不要手工修改回执 |
| 网络中断、安装未启用 | 保留缓存和标记，按同一来源重试。若已合法备齐全部原件，可在无未完成事务的独立目标离线登记 |
| 业务退出 20 或 21 | 保留失败现场，检查输入及依赖文件摘要，找回原件或新建运行。不要覆盖旧结果 |
| 资源不足或目录忙 | 检查主机内存、磁盘和设备占用，等已有写入结束。未完成的工作按下文恢复 |

## 可选导出和复算

以下 `RESULT` 应指向通过核验、有计算单位的完整结果。仅在实际汇总时可加 `--export record-results` 生成 `record_results.jsonl`。仅在 weighted 实际准备时可选 `--export fragments`。两个导出可一起使用。片段文件不参与下一步输入。

```bash
python scripts/cli.py verify \
  --source "$RESULT"
python scripts/cli.py run \
  --source "$RESULT" \
  --from-stage aggregate \
  --export record-results
```

复算的起点可选 prepare、encode、predict、aggregate、write。新编号下完整复制受信上游，原目录只读。上例新增的正式目录有 9 件。只从 write 开始时，必须已有核验通过的 JSONL，本次不再导出该输入。写表直接核对来源、依赖、摘要、顺序、身份和状态，用同一明细逐行回读。只写表的正式结果仍为 8 件，零单位为 3 件。需要另做汇总时从 aggregate 开始。

## 分步练习

外置配置文件用户请给 prepare、encode、predict 和 resume 追加同一 `--config "$SETTINGS"`。先 prepare。把返回的目录设为 `REVIEW`。同一次练习沿用同一个目录，direct 可把首次命令的模式改为 direct。read 仅预览，不代替 prepare 的全量预检。

```bash
python scripts/cli.py step prepare \
  --input examples/T6.fasta \
  --mode weighted
```

```bash
read -r -p '粘贴 prepare 的 directory 值 ' REVIEW
```

```bash
python scripts/cli.py step encode \
  --source "$REVIEW"
python scripts/cli.py step predict \
  --source "$REVIEW"
python scripts/cli.py step aggregate \
  --source "$REVIEW"
python scripts/cli.py step write \
  --source "$REVIEW"
python scripts/cli.py verify \
  --source "$REVIEW" \
  --scope write
```

正常累计 0、2、5、7、8、9 件。没有可计算单位时跳过 encode 和 predict，累计 0、2、3、4 件。练习必须保留汇总 JSONL。需要重新写表时可执行下例。

```bash
python scripts/cli.py step write \
  --source "$REVIEW" \
  --replace
```

练习写表保留 JSONL，完整时为 9 件，零单位为 4 件。每一步的实际资源条件和配置来源在 `run.json` 的 `stages` 中查阅。预测块大小以 `stages.predict.plan.rf_block` 和 `prediction.json` 的 `plan.rf_block` 为准。起始计划单独保留，修改本机设置不会改写已有上游回执。

已有练习产物必须显式指定 `--replace`，不再询问。成功替换当前组，保留可信上游并失效下游，内容相同也执行。换输入或模式另建练习。失败保留上一完整组。切换前检查原登记、常规文件、单一链接、大小及摘要。目录、链接、缺失或内容变化会阻止替换，用户笔记请使用结果清单之外的名称。若断电留下 `.committing`，应隔离该目录、保留备份并从可信副本恢复。不可直接删标记后混用。一个练习只在一台机器继续写。跨机应比对 run_id、revision 与 history。不同分支分别留存，无自动合并。

## 中断恢复与迁移

将原任务的 `.work/<run_id>` 目录作为 `WORK`。仅接续同一计划的完整阶段，未完成阶段重算。保留原环境和设备批量条件。若输入移位，可在需要原件的步骤加 `--input`。显式地址错误不回退。摘要针对原文件字节，重新压缩也会改变身份。未完成准备且没有可信输入摘要时返回 21，需另起运行。指定的文件不存在返回 10，已有身份与新字节不一致返回 20。

```bash
read -r -p '粘贴未完成的工作目录路径 ' WORK
```

```bash
python scripts/cli.py resume \
  --source "$WORK"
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

## 维护和来源

唯一业务命令入口为 [cli.py](scripts/cli.py)。在 VS Code 的 WSL 窗口使用本项目解释器，选择该入口和对应 step，在业务函数内放断点。独立函数测试直接导入模块。除两份 T6 参考主表外，运行结果和本地核查记录均不纳入源码分发。外部模型、真实数据和私有配置也不随附。示例输入为人工合成测试材料，不能据此判断真实样本上的性能。详见 [许可原文](LICENSE) 和 [来源与修改](THIRD_PARTY.md)。

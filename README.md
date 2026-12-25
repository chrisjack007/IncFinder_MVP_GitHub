# IncFinder MVP

**Linux · Python 3.12 · 包版本 `0.5.0rc2+rebuild.1`**

输入一份 FASTA、FASTQ 或相应的 gzip 文件，`incfinder predict` 会按原顺序生成 38 列的 `sequence_results.csv`。默认 `weighted` 支持长记录。需要整条评分时显式选择 `direct`。

第一次使用可先完成下方的免模型示例，检查命令、主表和独立回执。
`direct` 和 `weighted` 均已通过真实模型验收，
各自完成两次独立全量运行。
详见[验收记录](docs/mvp.md#本版验收记录)。

## 1　在 Linux 安装

在 Linux x86-64 或 WSL Ubuntu 中打开 Bash，进入含 [pyproject.toml](pyproject.toml)、[environment.yml](environment.yml)、`incfinder/`、`config/` 和 `tools/` 的本版工程根目录。以下命令使用同一终端。将旧版和本版放在不同目录，使用独立环境，避免同名命令相互覆盖。

首次用随版清单创建环境。已经创建过本版环境时，从激活开始。

```bash
conda env create \
  -n IncFinder_MVP_Rebuild \
  -f environment.yml
```

```bash
conda activate IncFinder_MVP_Rebuild
python -m pip install \
  --no-build-isolation \
  --no-deps \
  -e .
incfinder predict --help
```

帮助应列出 `--input`、`--mode`、`--out-dir`、`--config`、`--device` 和 `--batch-size`。安装后请保留源码目录。[脚本使用与版本核对](docs/usage.md)说明如何检查命令和导入路径。

## 2　免模型示例与核验

下面在新的临时目录创建 `demo.fa`。第一条只有 4 bp，第二条全为 N。两条都不需要编码，因此无需模型或 GPU。

```bash
WORK="$(mktemp -d)"
INPUT="$WORK/demo.fa"
printf '>short\nACTG\n>ambiguous\nNNNN\n' > "$INPUT"
incfinder predict \
  --input "$INPUT" \
  --out-dir "$WORK/outputs"
```

**预期结果**　终端显示 `交付完成`，模式为 `weighted`，输入 2 条，计算单位 0 个。跳过和无法评分各 1 条。最后两行分别给出**主表**和**回执**的绝对路径。请打开本次打印的主表。

| row_index | record_id | status | reason |
|---|---|---|---|
| 0 | short | skipped | below_minimum_length |
| 1 | ambiguous | unscoreable | all_n_sequence |

仅在命令成功后，在同一终端核验。下面利用本次新建的目录定位唯一结果。重复练习时从新建 `WORK` 开始，避免混用两次运行。

```bash
python -m incfinder verify \
  --source "$WORK"/outputs/demo_weighted_* \
  --input "$INPUT" \
  --receipt "$WORK"/outputs/receipts/*.sha256
```

返回 JSON 中应有 `"verified": true`。`run.json` 的 `state` 应为 `COMPLETE`。本例 `R=2`、`M=2`、`N=G=V=0`，不会生成特征或概率数组。[结果字段和复核方式](docs/usage.md)列出真实任务的核验方法。

## 3　准备模型

请先阅读[项目许可](LICENSE)和[第三方来源及使用条件](THIRD_PARTY.md)，仅使用获准取得的文件。安装登记只核实文件和环境。源码包和 wheel 均不提供模型。正常预测不会下载模型。

| 默认目录 | 所需材料 | 来源 |
|---|---|---|
| `models/ntv3/` | 权重、配置、词表及随附文件，共 7 件 | [NTv3 固定修订](https://huggingface.co/InstaDeepAI/NTv3_650M_pre/tree/5e6050bed864a5a8fb32481096bf555495316b31) |
| `vendor/ntv3/` | 配套 Python 源码，共 4 件 | [配套源码固定修订](https://huggingface.co/InstaDeepAI/ntv3_base_model/tree/27682ed2f537a4c4fcc356b6b8201e7dfceca602) |
| `models/rf/` | `stage1.joblib` 和 `stage2.joblib` | [RF 权重发行页](https://github.com/chrisjack007/IncFinder_showcase/releases/tag/v0.5.0rc2) |

按[材料清单](config/assets.json)及[分发清单](config/model_delivery.json)核对原文件名和修订。先自行准备 NTv3 和配套源码。13 件成品合计约 25.48 GiB。在线补齐两份 RF 时，若二级分卷和成品同时保留，RF 所在磁盘可能占用约 44.34 GiB。请另留环境、输入和结果空间。

**使用已有原件**　目录与上表一致时可直接登记。原件在其他位置时，先参照[配置示例](config/local.example.json)填写本机的 `config/local.json`。`nt_dir`、`vendor_dir`、`rf_dir` 三项同时填写或同时省略。相对目录从工程根解析，外部目录建议填绝对路径。三个目录应独立，不嵌套、不用符号链接。

13 件齐全时，用离线方式原地登记。

```bash
python tools/model_install.py --offline
```

**仅缺 RF 时**，可改用下面的联网安装命令补齐缺件并登记。无需同时执行两种安装。

```bash
python tools/model_install.py
```

登记完成后运行只读检查。

```bash
python tools/model_install.py --check
```

退出码 0 且显示 `readiness=ready` 表示本工程已就绪。退出码 1 时核对缺件、版本和登记状态，2 表示参数错误。安装回执位于 `.install/receipts/`。使用外部配置时，登记、检查和预测均加同一个 `--config FILE`。请勿将模型、凭据、私人配置或安装回执提交到代码仓库。

## 4　使用自己的输入

在有本版 `config/` 清单、`requirements.txt` 和 `.install/` 登记的工程根目录运行。先把变量改为实际文件路径。省略模式时按 `weighted` 处理。

```bash
INPUT=/absolute/path/to/sample.fasta.gz
incfinder predict \
  --input "$INPUT"
```

只对 200 至 10,000 bp 的整条记录评分时，改用下面的命令。这里也示范了显式选择 CPU 和输出根目录。

```bash
incfinder predict \
  --input "$INPUT" \
  --mode direct \
  --device cpu \
  --out-dir outputs
```

**配置优先级**　指定 `--config` 时只读该文件，否则读取当前目录的 `config/local.json`。两者均未指定或提供时采用默认值。显式指定的配置文件缺失会报错。

| 设置 | 生效顺序或限制 |
|---|---|
| 输出根目录 | `--out-dir` 优先，其次 `run_root`，默认当前目录下的 `outputs/` |
| 编码设备 | `--device` 优先，其次 `device`，默认 `cuda`。有计算单位时才检查设备可用性。没有 CUDA 时请显式选择 `cpu` |
| 编码批量 | `--batch-size` 或 `batch_size` 仅支持 1，`max_batch_bases` 仅支持 10112 |
| CPU 与 RF | `threads` 默认 4，控制 PyTorch CPU 线程。`rf_block` 默认 512，控制每块 RF 评分的单位数。两级 RF 均在 CPU 运行 |

## 5　打开本次结果

`predict` 会从输入名去掉常见序列扩展名和 `.gz`，加上模式及唯一后缀组成运行编号。例如 `demo.fa` 的目录名以 `demo_weighted_` 开头。以下路径相对于输出根目录，以本次终端打印的绝对路径为准。

```text
<运行编号>/
├── sequence_results.csv
├── run.json
└── details/
    ├── records.jsonl
    ├── features.npy         仅 N > 0
    └── probabilities.npy    仅 N > 0
receipts/
└── <运行编号>.sha256
```

主表先看 `status`。只有 `predicted` 有正式判断，`Inc Unclassified` 表示没有正式命中。多个正式标签以分号分隔。`candidate_labels` 是片段支持的其他候选，不计入正式阳性。空串表示已知为空，`NA` 表示缺失或不适用。

若命令失败，按[退出码和迁移说明](docs/usage.md)排查。保留原输入、完整结果目录、独立回执、当次版本及环境。历史结果请切回原环境核验。旧版的分步、恢复和导出命令不适用于本版。判定规则和测试范围见[验收约定](docs/mvp.md)。

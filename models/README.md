# 模型目录

本目录只随工程提供说明。请先阅读 [LICENSE](../LICENSE) 与 [第三方材料第 2、3、7 节](../THIRD_PARTY.md)。按[分发清单](../config/model_delivery.json)确定官方来源和固定修订，按[资产清单](../config/assets.json)逐件核对文件名、大小和 SHA-256。[计算定义](../config/contract.json)记录模型版本及原计算依据。

## NTv3 权重与随附文件

获得官方访问资格后，从 `InstaDeepAI/NTv3_650M_pre` 的 `sources.ntv3.revision` 指定修订自行取得下列权重、模型配置、分词文件及许可和说明共 7 个文件，放到 `nt_dir` 直接指向的目录。默认布局如下。

```text
models/ntv3/
├── model.safetensors
├── config.json
├── tokenizer_config.json
├── special_tokens_map.json
├── vocab.json
├── MODEL-LICENSE.md
└── README.md
```

这里的 `README.md` 是上游模型说明，与当前目录的说明分开存放。保留上游许可和文件原名。`official_download` 标明官方来源获取方式，本版未开放 NTv3 自动取件。缺件时请自行补齐。还需单独准备 [vendor_dir 下的四份配套源码](../vendor/README.md)。

## 两阶段 RF 权重

`rf_dir` 默认是 `models/rf/`，最终应有两个完整文件。

| 文件 | 来源与校验 |
|---|---|
| `stage1.joblib` | 原发行的单个文件，核对整件 |
| `stage2.joblib` | 原发行的 `stage2.joblib.part-001` 至 `part-022`，按序逐卷核对，拼接后再核对整件 |

安装器可从指定发行页按需取得缺失的 RF 权重。第二阶段末卷较短，按分发清单中的卷序和摘要校验，再按资产清单核对整件字节数和摘要。请为分卷缓存和合并后的文件同时留足空间。若所有材料在同一磁盘，`models/ntv3/` 的 7 个文件、`vendor/ntv3/` 的 4 个源码文件和 `models/rf/` 的 stage1.joblib、stage2.joblib 合计约 25.48 GiB。若同时保留 22 个二级分卷，合计约 46.77 GiB，另需预留临时空间。离线导入时还要计算来源所占空间。

已有完整权重时可直接原地核验登记。自备离线来源目录应提供两份完整权重，不能只放分卷。不要加载来历不明的 joblib 文件，不要提交权重、分卷、缓存或凭据。向他人转交前须另行核实权利。

## 目录配置和登记

使用工程内默认目录时无需额外配置。外置文件请参照[配置示例](../config/local.example.json)，同时设置 `nt_dir`、`vendor_dir` 和 `rf_dir`。安装和业务运行使用同一份配置。原地登记、离线导入、联网补齐 RF 及只读检查见[标准版说明](../README.md)。文件齐全但未登记时，`--check` 返回 1，检查本身不会启用模型。

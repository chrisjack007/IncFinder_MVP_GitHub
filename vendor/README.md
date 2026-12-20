# NTv3 配套源码

此目录只随工程提供说明。请先阅读 [LICENSE](../LICENSE) 和 [第三方材料第 2 节](../THIRD_PARTY.md)。获得访问资格后，从所列 Hugging Face 官方获取修订取用原件。保留来源、适用许可及文件原名。不要将另一 GitHub 仓库的代码许可套用于这四份文件。

将 `vendor_dir` 指向含有以下四件原件的目录，例如 `vendor/ntv3/` 或合法的外部目录。

- `__init__.py`
- `configuration_ntv3_pretrained.py`
- `modeling_ntv3_pretrained.py`
- `tokenization_ntv3.py`

这些是加载时可能执行的代码。使用前对照 [资产清单](../config/assets.json) 逐件核对来源、字节数和 SHA-256。原计算修订与获取修订仅在这四件上核实了内容一致。保持原件不变，不把副本或修改版随工程提交。转交或另行分发前须单独核权。

按 [模型目录说明](../models/README.md) 同时配置 `nt_dir` 和 `rf_dir`。三键全缺时按工程内默认目录核对。使用资格待核时不获取或启用。模型准备见[标准版说明](../README.md)，业务运行不会触发下载。

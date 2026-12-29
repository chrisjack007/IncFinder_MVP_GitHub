# Prediction_zcode_Z02_20261229 — Z02 批次的 IncFinder 预测

本地镜像，对应 GX 服务器 上的 `<GX 批次根>/Prediction_zcode_Z02_20261229/`。输入是 `Resource_delivery_20261229_Z02` 的 61 条去重序列。

## 运行方式

`script/gx_driver_z02.sh` 在 GX 上调用 P5.8 安装层的 `incfinder predict`，**默认参数**：GPU（`--device cuda`，配置 `app/config/local.json`）做 NTv3 编码，CPU 做两阶段随机森林；先 `weighted` 后 `direct`。驱动只顺序执行并记录起止与退出码，不做后置断言。完整命令与起止时间见 `08_logs/driver.log`，资源用量见 `08_logs/*.time`。

## 目录

- `02_input/`：输入 FASTA、`.sha256` 旁证、逐条清单 `Z02S96_manifest.csv`、`input_manifest.json`
- `03_environment/`：GX 环境身份
- `04_run/Z02S96_{weighted,direct}_1/`：预测结果
- `08_logs/`：驱动日志与 stdout / stderr
- `09_QC/`：结束标记 `STATE` 与核对记录

## git 约定

同批次仓库：嵌套独立仓库，WSL 侧 git，提交信息 `类型: 摘要`，`* -text` 不做换行转换。

import argparse
import csv
import json
from pathlib import Path
import sys

from .pipeline import code_id, digest, run, verify


def predict_main(argv=None):
    """Console entry point. Keep the module run/verify protocol independent."""
    from . import installation as install

    parser = argparse.ArgumentParser(prog="incfinder", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    predict = commands.add_parser("predict", help="Predict from FASTA/FASTQ[.gz]", allow_abbrev=False)
    predict.add_argument("--input", required=True, type=Path, help="FASTA/FASTQ[.gz]")
    predict.add_argument("--mode", choices=["weighted", "direct"], default="weighted",
                         help="length policy (default: weighted)")
    predict.add_argument("--out-dir", type=Path, help="output root (config run_root or outputs/)")
    predict.add_argument("--config", help="configuration file (default: config/local.json)")
    predict.add_argument("--device", choices=["cpu", "cuda"], help="NTv3 device (config or cuda)")
    predict.add_argument("--batch-size", type=int, choices=[1], help="Rebuild supports batch size 1")
    args = parser.parse_args(argv)
    try:
        # A wheel may run the model-free demo outside a checkout. Never borrow
        # an older checkout's model registration or its default output paths.
        if (install.CFG / "model_delivery.json").exists():
            package = install.ROOT / "incfinder"
            install.setup(all((package / name).is_file() and digest(package / name) == expected
                              for name, expected in code_id().items()),
                          "Project version mismatch. Activate the matching IncFinder environment.")
        settings = install.config(args)
        install.setup(settings["batch_size"] == 1 and settings["max_batch_bases"] == 10112,
                      "Rebuild requires batch_size=1 and max_batch_bases=10112")
        root = args.out_dir
        if root is None:
            configured = "run_root" in settings["config_source"].get("keys", ())
            root = install.path_for(settings["run_root"] if configured else "outputs")
        install.require(args.input.is_file(), f"Missing input file: {args.input}", 10)
        for directory in install.model_dirs(settings).values():
            install.require(not root.resolve().is_relative_to(directory),
                            "Cannot write results inside a model directory", 12)
        result = run(args.input, args.mode, root, settings, named=True)
    except (install.Error, csv.Error, OSError, MemoryError, ImportError, RuntimeError, ValueError) as error:
        code = install.error_code(error)
        if isinstance(error, ImportError):
            code = 11
        elif isinstance(error, (csv.Error, ValueError)):
            code = 20
        elif isinstance(error, RuntimeError) and code == 1:
            code = 30
        print(f"{install.CODES[code]} ({code}) {error}", file=sys.stderr)
        return code
    counts, states = result["counts"], result["records"]
    print(f"交付完成  模式 {args.mode}  输入 {counts['R']} 条  计算单位 {counts['N']} 个")
    if not counts["N"]:
        print("NTv3 编码、RF 一级和二级均未执行")
    else:
        print(f"NTv3 编码 {settings['device'].upper()}，RF 一级 CPU，RF 二级 {counts['G']} 个单位")
    print(f"已预测 {states['predicted']}  跳过 {states['skipped']}  无法评分 {states['unscoreable']}  "
          f"失败 {states['failed']}  不完整 {states['incomplete']}")
    print(f"主表  {Path(result['directory']) / 'sequence_results.csv'}")
    print(f"回执  {result['receipt']}")
    return 0


def main():
    parser = argparse.ArgumentParser(prog="incfinder", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("run", allow_abbrev=False)
    check = commands.add_parser("verify", allow_abbrev=False)
    for command in (start, check):
        command.add_argument("--input", type=Path, required=True)
    start.add_argument("--out-dir", type=Path, required=True)
    start.add_argument("--mode", choices=["direct", "weighted"], required=True)
    start.add_argument("--config", type=Path)
    check.add_argument("--source", type=Path, required=True)
    check.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "run":
            result = run(args.input, args.mode, args.out_dir, args.config)
        else:
            result = verify(args.source, args.input, args.receipt)
    except (csv.Error, OSError, EOFError, ValueError, KeyError, TypeError, ImportError, RuntimeError) as error:
        print(f"{args.command} failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

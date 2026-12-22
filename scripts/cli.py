"""Linux CLI. NTv3 defaults to CUDA. Use --device cpu for CPU encoding. RF runs on CPU."""

import argparse
import sys
from pathlib import Path

if __package__ == "incfinder_mvp":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    CODES,
    F_META,
    P_META,
    CSV,
    ROOT,
    read_json,
    STAGES,
    Progress,
    compact,
    config,
    error_code,
    utc,
)


def parse(argv=None, *, installed=False):
    parser = argparse.ArgumentParser(
        prog="incfinder" if installed else None, description=__doc__, allow_abbrev=False
    )
    actions = parser.add_subparsers(dest="action", required=True)
    fields = dict(
        input="FASTA/FASTQ[.gz] or relocated original",
        mode="length policy",
        source="existing run directory",
        out_dir="new run root (default: local run_root)",
        config="local settings (default: config/local.json)",
        device="NTv3: explicit option, config, then cuda. Use --device cpu explicitly. RF uses CPU.",
        batch_size="encoding cap (default: config, then 1)",
        from_stage="first stage to recompute",
        scope="verification prefix (default: all)",
        export="repeat for more exports",
        row_index="preview a zero-based record",
        replace="replace this practice stage without prompting",
    )
    choices = dict(
        mode=["direct", "weighted"],
        device=["cpu", "cuda"],
        from_stage=STAGES,
        scope=(*STAGES, "all"),
        export=["fragments", "record-results"],
    )
    parser.set_defaults(**dict.fromkeys(fields))
    parser.set_defaults(scope="all", export=[], replace=False, step=None)

    def command(tree, name, description, keys, required=()):
        sub = tree.add_parser(name, description=description, help=description, allow_abbrev=False)
        for key in keys.split() + ["config"]:
            params = dict(help=fields[key], required=key in required, default=argparse.SUPPRESS)
            if key in choices:
                params["choices"] = choices[key]
            if key in ("row_index", "batch_size"):
                params["type"] = int
            if key == "replace":
                params["action"] = "store_true"
            if key == "export":
                params["action"] = "append"
                if name == "prepare":
                    params["choices"] = ["fragments"]
            sub.add_argument("--" + key.replace("_", "-"), **params)
        return sub

    if installed:
        fields.update(mode="weighted (default) or direct", out_dir="new root (default: outputs/)")
        sub = command(
            actions, "predict", "完整预测，默认 weighted，NTv3 用 CUDA，RF 用 CPU",
            "input mode out_dir device batch_size", ["input"],
        )
        sub.set_defaults(mode="weighted")
        args = parser.parse_args(argv)
        if args.batch_size is not None and args.batch_size <= 0:
            parser.error("batch-size must be positive")
        return args

    command(
        actions,
        "run",
        "New --input + --mode, or --source + --from-stage in a new directory",
        "input mode source out_dir device batch_size from_stage export",
    )
    command(
        actions,
        "resume",
        "Continue an interrupted .work run without changing the plan",
        "source input",
        ["source"],
    )
    command(
        actions,
        "verify",
        "Read-only evidence verification, optionally check original bytes",
        "source scope input",
        ["source"],
    )
    steps = actions.add_parser(
        "step", help="Run just one practice stage", allow_abbrev=False
    ).add_subparsers(dest="step", required=True)
    command(
        steps, "read", "Preview records without creating a directory", "input row_index", ["input"]
    )
    command(
        steps,
        "prepare",
        "Start with --input + --mode or replace with --source + --replace",
        "input mode source out_dir replace export",
    )
    command(
        steps,
        "encode",
        "Read original again and encode with NTv3",
        "source input device batch_size replace",
        ["source"],
    )
    for key, detail in (
        ("predict", "Apply frozen RF"),
        ("aggregate", "Generate trusted JSONL"),
        ("write", "Write and reread CSV"),
    ):
        command(steps, key, detail, "source replace", ["source"])
    args = parser.parse_args(argv)
    if args.batch_size is not None and args.batch_size <= 0:
        parser.error("batch-size must be positive")
    if args.row_index is not None and args.row_index < 0:
        parser.error("row-index must be nonnegative")
    if args.action == "run" or args.step == "prepare":
        if args.source:
            if args.mode:
                parser.error("mode is inherited")
            if args.step and (not args.replace or args.out_dir):
                parser.error("prepare --source requires --replace in place")
            if not args.step:
                if not args.from_stage:
                    parser.error("recompute requires --from-stage")
                if args.from_stage not in ("prepare", "encode") and (
                    args.device or args.batch_size or args.input
                ):
                    parser.error("No input or encoding resource options at this stage")
                if args.from_stage == "write" and args.export:
                    parser.error("write cannot export upstream artifacts")
                if args.from_stage != "prepare" and "fragments" in args.export:
                    parser.error("Fragment export requires prepare")
        elif not (args.mode and args.input) or args.from_stage or args.replace:
            parser.error("Specify --input and --mode for new runs")
    if args.mode == "direct" and "fragments" in args.export:
        parser.error("Fragment export is weighted only")
    return args


def show_result(info):
    folder = Path(info["directory"])
    counts = info["summary"]["records"]
    units = info["unit_count"]
    if units:
        features = read_json(folder / F_META)
        gates = read_json(folder / P_META)["gate_count"]
        encoding = features["device"].upper()
        second = f"处理 {gates} 个单位" if gates else "未触发"
        phases = f"NTv3 编码 {encoding}，RF 一级 CPU，RF 二级 {second}（CPU）"
    else:
        phases = "NTv3 编码、RF 一级和二级均未执行"
    print(f"交付完成  模式 {info['mode']}  输入 {info['record_count']} 条  计算单位 {units} 个")
    print(f"读取与准备完成，{phases}，主表已写入并核验")
    print(f"已预测 {counts['predicted']}  跳过 {counts['skipped']}  无法评分 {counts['unscoreable']}  "
          f"失败 {counts['failed']}  不完整 {counts['incomplete']}")
    print(f"主表  {folder / CSV}")


def main(argv=None, *, installed=False):
    args = parse(argv, installed=installed)
    if installed and Path.cwd().resolve() != ROOT:
        print(f"当前环境的 incfinder 关联 {ROOT}，请进入该工程根或切换到本版环境。", file=sys.stderr)
        return 11
    try:
        import mode_control

        with Progress() as monitor:
            info = mode_control.dispatch(args, config(args), monitor)
        if installed:
            show_result(info)
            return 0
        print(compact(dict(command=args.action, step=args.step, code=0, status=CODES[0], **info)))
        return 0
    except Exception as exc:
        code = 11 if isinstance(exc, ImportError) else error_code(exc)
        if installed:
            phase = monitor.phase if "monitor" in locals() else "初始化"
            print(f"未完成  阶段 {phase}  退出码 {code}", file=sys.stderr)
        print(f"{utc()} ERROR {code} {CODES[code]} {exc}", file=sys.stderr)
        if code == 1:
            import traceback

            traceback.print_exc()
        return code


def predict_main():
    return main(installed=True)


if __name__ == "__main__":
    raise SystemExit(main())

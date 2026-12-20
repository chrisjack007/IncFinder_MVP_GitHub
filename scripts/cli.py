"""One entry point for formal runs, inspection, and independent practice steps."""

import argparse
import sys

from common import (
    CODES,
    STAGES,
    Progress,
    compact,
    config,
    error_code,
    utc,
)


def parse(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True)
    fields = dict(
        input="FASTA/FASTQ[.gz] or relocated original",
        mode="length policy",
        source="existing run directory",
        out_dir="new run root (default: local run_root)",
        config="local settings (default: config/local.json)",
        device="encoding device (default: config, then cpu)",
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


def main(argv=None):
    args = parse(argv)
    try:
        import mode_control

        with Progress() as monitor:
            info = mode_control.dispatch(args, config(args), monitor)
        print(compact(dict(command=args.action, step=args.step, code=0, status=CODES[0], **info)))
        return 0
    except Exception as exc:
        code = 11 if isinstance(exc, ImportError) else error_code(exc)
        print(f"{utc()} ERROR {code} {CODES[code]} {exc}", file=sys.stderr)
        if code == 1:
            import traceback

            traceback.print_exc()
        return code


if __name__ == "__main__":
    raise SystemExit(main())

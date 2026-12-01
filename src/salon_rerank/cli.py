from argparse import ArgumentParser
from pathlib import Path
import json
import sys

from .bench_borrow import service as bench_borrow
from .comparison import compare
from .documents import (
    SCENARIOS,
    read_borrow_scenario,
    read_file,
    read_scenario,
    read_stream,
)
from .receipt import verify
from .workflow import STAGES, WorkflowError, probe, run


def decision(args):
    values = (
        read_stream(sys.stdin)
        if args.input == "-"
        else read_file(Path(args.input))
        if args.input
        else read_scenario(args.case)
    )
    return run(values, stop_at=args.stop_at, summary=args.summary)


def parser():
    cli = ArgumentParser(prog="salon_rerank", description="发型师培训排班重排")
    sub = cli.add_subparsers(dest="command", required=True)
    action = sub.add_parser("allocate-workbenches", help="运行门店学徒实操培训申请裁决")
    case = action.add_mutually_exclusive_group()
    case.add_argument("--case", choices=SCENARIOS, default="regular")
    case.add_argument("--input")
    action.add_argument("--stop-at", choices=STAGES)
    action.add_argument("--summary", action="store_true")
    review = sub.add_parser("inspect")
    review.add_argument("stage", choices=STAGES)
    review.add_argument("--input", type=Path)
    check = sub.add_parser("verify")
    check.add_argument("receipt", type=Path)
    check.add_argument("--input", type=Path)
    amend = sub.add_parser("compare")
    amend.add_argument("original", type=Path)
    amend.add_argument("amendment", type=Path)
    borrow = sub.add_parser("borrow-bench", help="为同期争用工位的两班签发借台单")
    borrow_source = borrow.add_mutually_exclusive_group()
    borrow_source.add_argument("--case", choices=("regular", "exception"), default="regular")
    borrow_source.add_argument("--input")
    return cli


def main(argv=None):
    task = parser().parse_args(argv)
    try:
        match task.command:
            case "allocate-workbenches":
                result = decision(task)
            case "inspect":
                result = probe(
                    task.stage, read_file(task.input) if task.input else None
                )
            case "compare":
                result = compare(read_file(task.original), read_file(task.amendment))
            case "borrow-bench":
                result = bench_borrow.inspect(
                    read_stream(sys.stdin)
                    if task.input == "-"
                    else read_file(Path(task.input))
                    if task.input
                    else read_borrow_scenario(task.case)
                )
            case "verify":
                result = verify(
                    read_file(task.receipt),
                    read_file(task.input) if task.input else None,
                )
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError) as exc:
        if isinstance(exc, WorkflowError):
            problem = exc.payload
        elif isinstance(exc, bench_borrow.StageInputError):
            problem = {
                "code": "STAGE_INPUT_REJECTED",
                "stage": exc.stage,
                "fields": exc.fields,
            }
        else:
            problem = str(exc)
        print(json.dumps({"error": problem}, ensure_ascii=False), file=sys.stderr)
        return 2
    return int(task.command == "verify" and not result["valid"])


if __name__ == "__main__":
    raise SystemExit(main())

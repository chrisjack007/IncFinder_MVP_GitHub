"""Check new UTF-8 text in Git, or explicitly named local outputs, without writing."""
import argparse
import csv
import gzip
import io
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OLD_NAME = re.compile(r"(?<![A-Za-z0-9])(?:No_Inc|NO_Inc|Inc_Unclassified)(?![A-Za-z0-9])")  # naming: legacy-input
HUNK = re.compile(rb"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
FROZEN = {
    "research/R1.2_reference_labels/" + name for name in (
        "report/report.md", "script/README.md", "table/cohorts.csv", "table/columns.csv"
    )
}


def legacy_reference(path: str, line: str) -> bool:
    """Exceptions are single lines, never whole files or data rows."""
    if path == "tools/research_naming.py":
        return line.startswith(("LEGACY_EMPTY =", "LEGACY_UPPER =", "NONCANONICAL =")) and (
            line.endswith("# naming: legacy-input"))
    if path == "tools/check_naming.py":
        return line.startswith("OLD_NAME = re.compile(") and line.endswith("# naming: legacy-input")
    if path == "tests/test_naming.py":
        return line.endswith("# naming: fixture")
    return path.endswith(".md") and line.endswith("<!-- naming: history -->")


def additions(patch: bytes):
    """Yield post-image line numbers. Skip headers, deleted lines and context."""
    number = None
    for raw in patch.split(b"\n"):
        match = HUNK.match(raw)
        if match:
            number = int(match[1])
        elif number is not None and raw.startswith(b"+"):
            yield number, raw[1:].decode("utf-8").rstrip("\r")
            number += 1
        elif number is not None and raw.startswith(b" "):
            number += 1


def git(root, *args):
    return subprocess.check_output(["git", "--literal-pathspecs", *args], cwd=root)


def git_issues(root: Path, base: str | None = None, head: str = "HEAD"):
    revisions = ["--cached"]
    if base is not None:
        revisions = [git(root, "rev-parse", "--verify", "--end-of-options", rev + "^{commit}")
                     .decode("ascii").strip() for rev in (base, head)]
    diff = ["diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color", *revisions]
    changes = git(root, *diff, "--name-status", "-z", "--").split(b"\0")
    for status, raw in zip(changes[::2], changes[1::2]):
        path = raw.decode("utf-8")
        if path in FROZEN:
            yield f"{path}: archived reference file changed; publish a separate revision"
            continue
        if status == b"D":
            continue
        if path.lower().endswith((".csv.gz", ".tsv.gz", ".txt.gz")):
            revision = "" if base is None else revisions[-1]
            blob = git(root, "cat-file", "blob", f"{revision}:{path}")
            with gzip.open(io.BytesIO(blob), "rt", encoding="utf-8-sig") as stream:
                yield from output_issues(path, stream)
            continue
        patch = git(root, *diff, "--unified=0", "--", path)
        for number, line in additions(patch):
            if OLD_NAME.search(line) and not legacy_reference(path, line):
                yield f"{path}:{number}: use Inc Unclassified in new outputs"


def output_issues(path: str, stream):
    name = path.lower().removesuffix(".gz")
    if name.endswith((".csv", ".tsv")):
        rows = csv.reader(stream, delimiter="\t" if name.endswith(".tsv") else ",", strict=True)
        header = next(rows, [])
        # Literal IDs and original titles are never status values.
        indices = [i for i, field in enumerate(header) if field not in {"record_id", "header", "parent_id"}]
        if OLD_NAME.search(" ".join(header)):
            yield f"{path}:1: unexpected legacy column name"
        for row in rows:
            if len(row) != len(header):
                raise ValueError(f"{path}:{rows.line_num}: inconsistent field count")
            if any(OLD_NAME.search(row[i]) for i in indices):
                yield f"{path}:{rows.line_num}: use Inc Unclassified in new outputs"
    else:
        for number, line in enumerate(stream, 1):
            if OLD_NAME.search(line):
                yield f"{path}:{number}: use Inc Unclassified in new outputs"


def file_issues(path: Path):
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        yield from output_issues(str(path), stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--base", help="Compare a committed base to HEAD (default: staged diff)")
    group.add_argument("--files", type=Path, nargs="+", help="Entire local UTF-8 or gzip outputs")
    parser.add_argument("--head", help="End commit for --base")
    args = parser.parse_args()
    if args.head and not args.base:
        parser.error("--head requires --base")
    try:
        issues = (issue for path in args.files for issue in file_issues(path)) if args.files else (
            git_issues(ROOT, args.base, args.head or "HEAD"))
        count = 0
        for count, issue in enumerate(issues, 1):
            if count <= 20:
                print(issue, file=sys.stderr)
    except (OSError, EOFError, ValueError, csv.Error, subprocess.CalledProcessError) as exc:
        print(f"Naming check incomplete: {exc}", file=sys.stderr)
        return 2
    print(f"Naming check: {count} issue(s)" + (" (first 20 shown)" if count > 20 else ""))
    return int(count > 0)


if __name__ == "__main__":
    sys.exit(main())

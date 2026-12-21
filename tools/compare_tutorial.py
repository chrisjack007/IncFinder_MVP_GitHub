"""Compare two checked-out public snapshots without importing or changing either."""

import argparse
import ast
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ("scripts", "tools", "tests", "config", "examples", "environment.yml", "requirements.txt")


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


def snapshot(root):
    names = git(root, "ls-files", "-z", "--", *SCOPE).split("\0")
    if not all((root / item).exists() for item in SCOPE):
        raise ValueError(f"Incomplete snapshot: {root}")
    result = {}
    for name in filter(None, names):
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Missing or linked file: {name}")
        if path.suffix == ".py":
            tree = ast.parse(path.read_bytes(), filename=name)
            result[name] = ast.dump(tree)
        else:
            result[name] = path.read_bytes()
    return result


def compare(standard, tutorial):
    for label, root in (("standard", standard), ("tutorial", tutorial)):
        if not (root / ".git").exists():
            raise ValueError(f"Not checked: {label} Git snapshot unavailable")
        print(label, git(root, "rev-parse", "HEAD"))
        if git(root, "--no-optional-locks", "status", "--porcelain", "--", *SCOPE):
            raise ValueError(f"Not checked: {label} snapshot has local changes")
    a, b = snapshot(standard), snapshot(tutorial)
    different = sorted(name for name in a.keys() | b.keys() if a.get(name) != b.get(name))
    for name in different:
        print("standard only" if name not in b else "tutorial only" if name not in a else "changed", name)
    print(f"{len(different)} differences, {len(a)} standard / {len(b)} tutorial files")
    return int(bool(different))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tutorial", type=Path)
    options = parser.parse_args()
    try:
        raise SystemExit(compare(ROOT, options.tutorial.resolve()))
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Not checked: {exc}\n")

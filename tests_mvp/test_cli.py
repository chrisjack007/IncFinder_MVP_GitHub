import csv
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from incfinder.reader import records
from incfinder.rules import intervals, planned


def cli(*args, ok=True):
    p = subprocess.run([sys.executable, "-m", "incfinder", *args],
                       text=True, capture_output=True, timeout=60)
    assert (p.returncode == 0) == ok, p.stderr
    return json.loads(p.stdout) if ok else p.stderr


def inspect(path, folder, ok=True):
    def snapshot():
        return {p: hashlib.sha256(p.read_bytes()).digest()
                for p in folder.rglob("*") if p.is_file()}
    before = snapshot()
    result = cli("verify", "--source", folder, "--input", path, ok=ok)
    assert before == snapshot()
    return result


@pytest.mark.parametrize("mode", ["direct", "weighted"])
def test_two_runs(tmp_path, mode):
    path = tmp_path / "sample"
    path.write_bytes(b">id first\nAcgt\n>id second\n>n\nNNN\n>bad\nAB!\n")
    args = ("run", "--input", path, "--mode", mode, "--out-dir", tmp_path)
    a, b = (Path(cli(*args)["directory"]) for _ in range(2))
    assert a != b
    for folder in a, b:
        assert inspect(path, folder)["counts"] == dict(R=4, M=4, N=0, G=0, V=0, failed_units=0)
    table = a / "sequence_results.csv"
    assert table.read_bytes() == (b / table.name).read_bytes()
    assert b"\r\n" not in table.read_bytes()
    with table.open(encoding="utf-8-sig") as f:
        head, *data = csv.reader(f)
    assert len(set(head)) == 38 and all(len(r) == 38 for r in data)
    assert [r[0:2] for r in data] == [["0","id"],["1","id"],["2","n"],["3","bad"]]
    assert [r[5] for r in data] == ["skipped","skipped","unscoreable","skipped"]
    original = path.read_bytes()
    path.write_bytes(original.replace(b"Acgt", b"Acga"))
    assert "input" in inspect(path, a, False)
    path.write_bytes(original)
    inspect(path, a)
    table.write_bytes(table.read_bytes().replace(b"first", b"other"))
    assert table.name in inspect(path, a, False)
    (b / "details").rename(tmp_path / "moved")
    assert "records.jsonl" in inspect(path, b, False)


@pytest.mark.parametrize("text", [b"@id\nAA\n+\n!!\n", b">id\na\na\n"])
def test_compressed(tmp_path, text):
    path = tmp_path / "any"
    path.write_bytes(gzip.compress(text))
    assert list(records(path)) == [("id", b"AA")]


@pytest.mark.parametrize("text", [b"", b"@a\nAA\n+\n!", b"@a\nA\n+\n!!", b"@a\nAC",
                                  b">a\n" + b"A" * 200])
def test_no_publication(tmp_path, text):
    path = tmp_path / "input"
    path.write_bytes(text)
    cli("run", "--input", path, "--mode", "direct", "--out-dir", tmp_path, ok=False)
    assert not (tmp_path / "results").exists()


@pytest.mark.parametrize("size,lengths", [
    (200,[200]), (10000,[10000]), (10001,[5000,5001]), (10199,[5000,5199]),
    (10200,[10000,200]), (20199,[10000,5000,5199]),
])
def test_intervals(size, lengths):
    pos = 1
    for (a,b), expected in zip(intervals(size), lengths, strict=True):
        assert a == pos and b - a + 1 == expected
        pos = b + 1
    assert pos == size + 1


def test_order(tmp_path):
    p = tmp_path / "x"
    p.write_bytes(b">x\n" + b"T"*199 + b"\n>x\n" + b"T"*200)
    short, valid = [r for r, _ in planned(p, "direct")]
    assert short["reason"] == "below_minimum_length"
    assert valid["parts"] == [[1,200,0]]

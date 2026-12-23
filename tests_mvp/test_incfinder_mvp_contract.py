"""Regression cases for the input and result conventions of reference 7bada307."""
import gzip
import subprocess
import sys

from incfinder.reader import records
from incfinder.rules import planned
from incfinder.table import render


def test_broken_fastq_cannot_publish(tmp_path):
    """缺少加号时禁止吞掉下一行标题，哪怕剩余质量字符数恰好匹配。"""
    path = tmp_path / "broken.fq"
    path.write_bytes(b"@a\nA\n@b\nC\n+\n!!!!\n")
    out = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, "-m", "incfinder", "run", "--input", str(path),
         "--mode", "weighted", "--out-dir", str(out)],
        capture_output=True, text=True, timeout=20, check=False,
    )
    assert proc.returncode != 0, "Malformed FASTQ was reported as successful"
    assert "fastq" in proc.stderr.casefold() or "missing_plus" in proc.stderr.casefold()
    assert not list(out.glob("results/*"))

    # Quality lines can legitimately start with either marker.
    path.write_bytes(b"@one\nAC\n+\n@!\n@two\nGT\n+\n+!\n")
    assert list(records(path)) == [("one", b"AC"), ("two", b"GT")]


def single_record(tmp_path, content):
    """将独立构造的字节串交给新程序的计划函数。"""
    source = tmp_path / "one.fa"
    source.write_bytes(content)
    record, = planned(source, "direct")
    return record[0]


def test_bom_before_first_header(tmp_path):
    row = single_record(tmp_path, b"\xef\xbb\xbf>x\nAC\n")
    assert (row["header"], row["length_bp"]) == ("x", 2)
    path = tmp_path / "reads.gz"
    path.write_bytes(gzip.compress(b"\xef\xbb\xbf@ x  \r\nA\r\nC\r\n+\r\n!!\r\n"))
    assert list(records(path)) == [(" x  ", b"AC")]


def test_keep_header_whitespace(tmp_path):
    row = single_record(tmp_path, b">  name   test   \nAC\n")
    assert row["header"] == "  name   test   "
    assert render(row, "direct", None)["record_id"] == "name"
    for title in ("", "   ", "NA"):
        row = single_record(tmp_path, b">" + title.encode() + b"\nAC\n")
        fields = render(row, "direct", None)
        assert fields["header"] == title
        assert fields["record_id"] == title.strip()


def test_do_not_strip_sequence_into_eligibility(tmp_path):
    """序列边缘空格不可被无声删除并使输入变成可计算状态。"""
    row = single_record(tmp_path, b">x\n " + b"A" * 200 + b"\n")
    assert row["reason"] == "invalid_character"
    assert not row["parts"]
    row = single_record(tmp_path, b"@x\nA \n+\n!!\n")
    assert row["length_bp"] == 2 and row["reason"] == "invalid_character"


def test_undecodable_length_is_unknown(tmp_path):
    row = single_record(tmp_path, b">x\nA\xffT\n")
    assert row["reason"] == "invalid_character"
    csv = render(row, "direct", None)
    assert csv["length_bp"] == "NA", "Byte count cannot establish base count"
    assert single_record(tmp_path, b">empty\n")["length_bp"] == 0
    assert single_record(tmp_path, ">bad\nAéT\n".encode())["length_bp"] == 3


def two_units():
    """用两个等长单位构造纯表格测试，不调用推理。"""
    return dict(row_index=0, header="sample", length_bp=20000, reason="",
                parts=[[1, 10000, 0], [10001, 20000, 1]])


def test_formal_call_and_separate_candidate():
    """一类正式命中时，另一类只有局部证据，仍应保留候选。"""
    values = [[.75, .875, .375] + [0.] * 19,
              [.75, .875, 0.] + [0.] * 19]
    out = render(two_units(), "weighted", values)
    assert out["result"] == "Inc18"
    assert out["predicted_label_count"] == "1"
    assert out["candidate_labels"] == "IncC"
    assert out["fragment_support_reason"] == "below_full_length_label_threshold"
    values[0][2] = 0.
    formal = render(two_units(), "weighted", values)
    assert formal["candidate_labels"] == formal["fragment_support_reason"] == ""


def test_one_record_fully_failed():
    """一条记录的两个单位都失败，假定同一任务中其他记录可正常交付。"""
    scores = [[.75] + [float("nan")] * 21 for _ in range(2)]
    out = render(two_units(), "weighted", scores)
    assert out["status"] == "failed" and out["result"] == "NA"
    assert out["candidate_labels"] == "NA"
    assert out["incomplete_fragment_labels"] == "NA"
    assert out["fragment_support_reason"] == ""
    assert out["failed_unit_ids"] == "R000000_S001;R000000_S002"
    scores[0] = [.75] + [0.] * 21
    partial = render(two_units(), "weighted", scores)
    assert partial["status"] == "incomplete"
    assert partial["incomplete_fragment_labels"] == ""
    assert partial["fragment_support_reason"] == "full_length_incomplete"

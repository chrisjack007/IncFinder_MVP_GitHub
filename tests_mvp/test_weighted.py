import pytest

from incfinder.table import render


def weighted(a, b):
    row = dict(row_index=7, header="duplicate", reason="", length_bp=20000,
               parts=[[1,10000,0],[10001,20000,1]])
    return render(row, "weighted", [a,b])


def test_denominator_and_equality():
    nan = float("nan")
    result = weighted([.75, .80] + [0]*20, [.25] + [nan]*21)
    assert result["stage1_weighted"] == "0.5"
    assert result["scored_length_ratio"] == "0.5"
    assert result["Inc18"] == "0.4" and result["result"] == "Inc18"


@pytest.mark.parametrize("p,reason", [(.1,"full_length_gate_rejected"),
                                      (.5,"below_full_length_label_threshold")])
def test_candidate(p, reason):
    result = weighted([.6, .5] + [0]*20, [p]+([0] if p >= .5 else [float("nan")])*21)
    assert result["candidate_labels"] == "Inc18"
    assert result["predicted_label_count"] == "0"
    assert result["fragment_support_reason"] == reason
    assert result["result"] == "Inc Unclassified"


def test_incomplete():
    result = weighted([.9, .9]+[0]*20, [.8]+[float("nan")]*21)
    assert result["incomplete_fragment_labels"] == "Inc18"
    assert result["status"] == "incomplete" and result["result"] == "NA"
    assert result["failed_unit_ids"] == "R000007_S002"
    assert result["candidate_labels"] == result["Inc18"] == "NA"

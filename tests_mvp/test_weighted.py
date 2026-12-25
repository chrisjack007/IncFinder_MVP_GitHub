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


def equal_parts(scores):
    parts = [[i * 10_000 + 1, (i + 1) * 10_000, i] for i in range(len(scores))]
    row = dict(row_index=0, header="boundary", reason="", length_bp=parts[-1][1], parts=parts)
    return render(row, "weighted", scores)


@pytest.mark.parametrize("first,passed", [
    (0.5 - 2**-25, False), (0.5, True), (0.5 + 2**-24, True),
])
def test_weighted_gate_boundary(first, passed):
    # The first unit is the adjacent binary32 value or the exact cutoff.
    scores = [[0.5, 0.875] + [0] * 20 for _ in range(33)]
    scores[0][0] = first
    if first < 0.5:
        scores[0][1:] = [float("nan")] * 21
    out = equal_parts(scores)
    assert out["status"] == "predicted"
    assert float(out["stage1_weighted"]) == (16 + first) / 33
    assert out["gate_pass"] == str(int(passed))
    assert out["result"] == ("Inc18" if passed else "Inc Unclassified")
    assert out["predicted_label_count"] == str(int(passed))
    assert out["Inc18"] == ("0.875" if passed else "NA")
    assert out["candidate_labels"] == ("" if passed else "Inc18")
    assert out["fragment_support_reason"] == ("" if passed else "full_length_gate_rejected")


@pytest.mark.parametrize("second,called", [
    (0.25 - 2**-26, False), (0.25, True), (0.25 + 2**-25, True),
])
def test_weighted_label_boundary(second, called):
    scores = [[0.75, 0, 0.25] + [0] * 19 for _ in range(7)]
    scores[0][2] = second
    out = equal_parts(scores)
    assert out["status"] == "predicted" and out["gate_pass"] == "1"
    assert float(out["IncC"]) == (1.5 + second) / 7
    assert out["result"] == ("IncC" if called else "Inc Unclassified")
    assert out["predicted_label_count"] == str(int(called))
    assert out["candidate_labels"] == ("" if called else "IncC")
    assert out["fragment_support_reason"] == ("" if called else "below_full_length_label_threshold")


@pytest.mark.parametrize("count,first", [(33, 0.5), (7, 0.75)])
def test_joint_boundary_and_additional_label(count, first):
    out = equal_parts([[first, 0.875, 0.25] + [0] * 19 for _ in range(count)])
    assert out["status"] == "predicted" and out["gate_pass"] == "1"
    assert out["result"] == "Inc18;IncC" and out["predicted_label_count"] == "2"
    assert out["candidate_labels"] == out["fragment_support_reason"] == ""
    assert out["Inc18"] == "0.875" and out["IncC"] == "0.25"


@pytest.mark.parametrize("side", [-1, 0, 1])
def test_all_decimal_thresholds_before_display_rounding(side):
    # For cutoff n/100 use n-1 ones, then binary32 terms summing to 1 + side*2^-55.
    # The three exact means have the same binary64 display, but different calls.
    labels = ("Inc18 IncC IncFIA IncFIB IncFIC IncFII IncHI1 IncHI2 IncI IncK IncL "
              "IncN IncP IncQ IncR IncU IncX1 IncX3 IncX_other IncY Inc_other")
    cents = [39, 25, 31, 43, 21, 33, 24, 27, 21, 20, 17, 21, 22, 17, 18, 17, 15, 15, 19, 18, 24]
    terms = [2**-j for j in range(1, 56)] + [(side + 1) * 2**-55]
    scores = [[0.75] + [0] * 21 for _ in range(100)]
    for col, n in enumerate(cents, 1):
        for i, value in enumerate([1] * (n - 1) + terms):
            scores[i][col] = value
    out = equal_parts(scores)
    assert out["status"] == "predicted" and out["gate_pass"] == "1"
    assert [float(out[k]) for k in labels.split()] == [n / 100 for n in cents]
    all_labels = labels.replace(" ", ";")
    assert out["result"] == (all_labels if side >= 0 else "Inc Unclassified")
    assert out["predicted_label_count"] == ("21" if side >= 0 else "0")
    assert out["candidate_labels"] == ("" if side >= 0 else all_labels)
    assert out["fragment_support_reason"] == ("" if side >= 0 else "below_full_length_label_threshold")


def test_reject_gate_rounded_up_for_display():
    # Mean (50 - 2**-51) / 100 rounds to 0.5, but is strictly below the gate.
    primary = [1] * 49 + [2**-j for j in range(1, 52)]
    scores = [[p] + ([1] * 21 if p >= 0.5 else [float("nan")] * 21) for p in primary]
    out = equal_parts(scores)
    assert out["stage1_weighted"] == "0.5" and out["gate_pass"] == "0"
    assert out["result"] == "Inc Unclassified" and out["Inc18"] == "NA"
    assert out["fragment_support_reason"] == "full_length_gate_rejected"


def test_shorter_fragment_counts_by_bases():
    row = dict(row_index=0, header="width", reason="", length_bp=15_000,
               parts=[[1, 10_000, 0], [10_001, 15_000, 1]])
    scores = [[0.75, 0, 0.375] + [0] * 19, [0] + [float("nan")] * 21]
    out = render(row, "weighted", scores)
    assert out["stage1_weighted"] == "0.5" and out["gate_pass"] == "1"
    assert out["IncC"] == "0.25" and out["result"] == "IncC"
    assert out["scored_length_ratio"] == repr(2 / 3)

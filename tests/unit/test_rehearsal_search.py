from copy import deepcopy

import pytest
from scripts.evaluation.rehearsal_search import (
    CASES,
    full_report,
    review_top,
    summarize,
)


def sample():
    return {
        "prompt": "red shirt",
        "seconds": 3,
        "coverage": [
            {
                "camera_id": "cam_0",
                "requested_seconds": 146,
                "covered_seconds": 100,
                "searchable_intervals": [{"starts_at": "a", "ends_at": "b"}],
            }
        ],
        "results": [
            {"media_id": str(i), "track_id": str(i), "similarity": 1 - i / 10}
            for i in range(6)
        ],
    }


def test_reject_different_intervals_even_when_duration_matches():
    first = sample()
    second = deepcopy(first)
    second["coverage"][0]["searchable_intervals"][0]["starts_at"] = "c"
    with pytest.raises(ValueError, match="intervals"):
        summarize(second, first)


def test_full_run_summary_rejects_partial_or_shifted_coverage():
    rows = []
    for index, garment in enumerate(CASES):
        row = sample()
        row.update(
            prompt=f"A person wearing a {garment}",
            seconds=index + 1,
            stage_seconds=dict(
                planning=0.2, submission=0.3, results_including_polling=index + 0.5
            ),
        )
        row["coverage"][0].update(
            covered_seconds=146,
            searchable_intervals=[
                dict(starts_at="2026-12-29T18:47:30Z", ends_at="2026-12-29T18:49:56Z")
            ],
        )
        rows.append(row)
    report = full_report(rows, 1)
    assert report["median_seconds"] == 4
    assert report["nearest_rank_p95_seconds"] == 7
    assert report["repeat_same_top_five"]
    assert report["repeat_same_order"]
    rows[-1]["results"][-1]["media_id"] = "changed"
    assert not full_report(rows, 1)["repeat_same_order"]
    rows[3]["results"].reverse()
    with pytest.raises(ValueError, match="order"):
        full_report(rows, 1)
    rows[3]["results"].reverse()
    with pytest.raises(ValueError):
        full_report(rows, 2)
    rows[2]["coverage"][0]["covered_seconds"] = 100
    with pytest.raises(ValueError):
        full_report(rows, 1)
    rows[0]["coverage"][0]["searchable_intervals"][0]["starts_at"] = (
        "2026-12-29T18:40:00Z"
    )
    with pytest.raises(ValueError, match="interval"):
        full_report(rows, 1)


def test_track_duplicates_and_reordering():
    first = sample()
    second = deepcopy(first)
    second["results"][1]["track_id"] = "0"
    second["results"][0]["media_id"] = "new"
    summary = summarize(second, first)
    assert summary["retained"] == 4
    assert not summary["same_order"]
    assert summary["repeated_tracks"] == 1
    second["results"].reverse()
    with pytest.raises(ValueError, match="order"):
        summarize(second)


def test_do_not_count_unjudged_or_missing_results_as_correct():
    labels = {str(i): {"color": i < 4} for i in range(6)}
    labels["1"]["garment"] = False
    rows = sample()["results"]
    review = review_top(rows, labels)
    assert review["color"]["precision_at_5"] == 0.8
    assert review["garment"]["precision_at_5"] is None
    assert review["garment"]["unreviewed"] == 4
    assert review["garment"]["rejected"] == 1
    assert review_top(rows[:2], labels)["color"]["precision_at_5"] is None
    assert review_top([], labels)["color"]["precision_at_5"] is None

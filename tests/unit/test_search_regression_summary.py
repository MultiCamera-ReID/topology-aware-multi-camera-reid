from unittest.mock import MagicMock

import pytest
from scripts.processing.search_prompt_regression import (
    _submission_flags,
    _submit_and_collect,
)
from scripts.processing.search_regression_summary import summarize


def test_count_each_path_once_and_ignore_unavailable_replays():
    matrix = {
        "standalone": [
            dict(id=f"SEARCH-{i}", category="test", orig_submitted=i < 151)
            for i in range(149, 153)
        ]
    }
    receipt = dict(
        submit_requests_sent=1,
        results_status=200,
        results_state="completed",
        payload_valid=True,
    )
    first = dict(
        standalone=[
            dict(id="SEARCH-149", verdict="PASS", sub_res=receipt),
            dict(id="SEARCH-150", verdict="PASS", sub_res=receipt),
            dict(id="SEARCH-151", verdict="FAIL"),
            dict(id="SEARCH-152", verdict="PASS"),
        ]
    )
    retry = dict(
        standalone=[
            dict(id="SEARCH-150", verdict="PENDING_ENV"),
            dict(
                id="SEARCH-151",
                verdict="PASS",
                reduced_check=dict(submit=receipt, reduction_approved=True),
            ),
        ]
    )
    report = summarize(matrix, [first, retry])
    assert report["unique_retrieved"] == report["submit_requests"] == 3
    assert report["by_origin"]["original"] == {"direct": 1, "paused": 1}
    assert report["by_origin"]["additional"] == {"approved": 1, "no_submission": 1}
    assert report["verdicts"] == {"PASS": 4}
    receipt["results_status"] = 500
    with pytest.raises(ValueError, match="retrieval"):
        summarize(matrix, [first, retry])


def test_result_collection_ignores_previous_review_during_submission():
    page = MagicMock()
    listeners = {}
    page.on.side_effect = listeners.__setitem__
    submission = page.expect_response.return_value.__enter__.return_value.value
    submission.status = 202
    submission.json.return_value = {"id": "new", "indexed_only": True}

    def click():
        listeners["request"](MagicMock(method="POST", url="/search-plans/p/submit"))
        for key, status in [("previous", 410), ("new", 200)]:
            result = MagicMock(url=f"/search-requests/{key}/results", status=status)
            result.request.method = "GET"
            result.json.return_value = {"status": "completed", "results": []}
            listeners["response"](result)

    page.locator.return_value.first.dblclick.side_effect = click
    receipt = _submit_and_collect(page, {})
    assert receipt["other_results"] == [410]
    assert receipt["result_responses"] == 1
    assert _submission_flags(receipt) == {"submitted": True, "retrieved": True}
    assert not _submission_flags(dict(receipt, payload_valid=False))["retrieved"]

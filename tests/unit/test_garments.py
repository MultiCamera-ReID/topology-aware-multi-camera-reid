import asyncio
import base64
from unittest.mock import MagicMock

import numpy as np
import pytest
from app.api import archive_search
from app.search.appearance import parse_appearance
from app.search.clothing_color import upper_color
from app.search.garments import GARMENTS, comparison_prompts, simple_garment
from fastapi import HTTPException
from scripts.processing import archive_worker


@pytest.mark.parametrize(
    "phrase,expected",
    [
        ("a white shirt", "shirt"),
        ("red t-shirt", "t-shirt"),
        ("black coat", "coat"),
        ("blue jacket", "jacket"),
        ("green hoodie", "hoodie"),
        ("white top", None),
        ("white shirt and black jeans", None),
        ("striped white shirt", None),
        ("white shirt or red coat", None),
        ("red trousers", None),
    ],
)
def test_simple_garment(phrase, expected):
    parsed = {"appearance_phrase": phrase, "appearance": parse_appearance(phrase)}
    parsed["upper_color"] = upper_color(parsed)
    assert simple_garment(parsed) == expected
    assert simple_garment(dict(parsed, input_mode="combined")) is None


def test_worker_batches_and_deduplicates_comparisons(monkeypatch):
    prompts = comparison_prompts("white", "shirt")
    api, encoder = MagicMock(), MagicMock()
    api.request.side_effect = [
        dict(
            action="text",
            image=base64.b64encode(prompts[0].encode()),
            comparisons=prompts,
            token="test",
        ),
        None,
    ]
    encoder.text.return_value = np.eye(5, 512)
    monkeypatch.setattr(archive_worker, "load_encoder", lambda: encoder)
    assert archive_worker.text_query(api)
    encoder.text.assert_called_once_with(prompts)
    response = api.request.call_args.args[2]
    assert response["comparisons"][prompts[0]] == response["vector"]
    assert response["comparisons"][prompts[-1]][4] == 1


def test_vector_labels_and_incomplete_worker_response(monkeypatch):
    prompts = comparison_prompts("red", "shirt")
    vectors = dict(zip(prompts, np.eye(5, 512).tolist(), strict=True))
    parsed = dict(
        upper_color="red", garment_check="shirt", appearance_phrase="a red shirt"
    )

    async def infer(*args, **kwargs):
        assert kwargs["comparisons"] == prompts
        return dict(
            vector=vectors[prompts[0]],
            comparisons=dict(reversed(list(vectors.items()))),
        )

    monkeypatch.setattr(archive_search, "infer", infer)
    comparisons = {}

    def encode():
        return asyncio.run(
            archive_search.query_vectors(
                None, None, parsed, None, None, garment_vectors=comparisons
            )
        )

    encode()
    for i, garment in enumerate(GARMENTS):
        assert comparisons[garment][i] == 1
    del vectors[prompts[-1]]
    with pytest.raises(HTTPException, match="worker"):
        encode()


def test_garment_filter_before_limit_preserves_order_and_empty_results(monkeypatch):
    rows = [dict(media_id=i, locator=i, similarity=1 - i / 10) for i in range(4)]
    db = MagicMock()
    db.scalars.side_effect = [MagicMock(), [3, 1], MagicMock(), []]
    monkeypatch.setattr(archive_search, "_rank_slice", lambda *args, **kw: rows)
    monkeypatch.setattr(archive_search, "_visible_color", lambda *args: True)
    monkeypatch.setattr(archive_search, "hydrate", lambda db, site, rows, *args: rows)

    def retrieve():
        return archive_search.retrieve(
            db,
            "site",
            "request",
            "model",
            [1],
            "relevance",
            1,
            None,
            upper_color="red",
            garment="shirt",
            garment_vectors=dict.fromkeys(GARMENTS, [1]),
        )

    assert retrieve() == rows[1:2]
    assert retrieve() == []


def test_worker_caches_text_vectors_per_encoder(monkeypatch):
    prompts = comparison_prompts("white", "shirt")
    api, encoder = MagicMock(), MagicMock()
    api.request.side_effect = [
        dict(
            action="text",
            image=base64.b64encode(prompts[0].encode()),
            comparisons=prompts,
            token="t1",
        ),
        None,
        dict(
            action="text",
            image=base64.b64encode(prompts[0].encode()),
            comparisons=prompts,
            token="t2",
        ),
        None,
        dict(
            action="text",
            image=base64.b64encode(b"a person wearing a white pullover"),
            comparisons=prompts,
            token="t3",
        ),
        None,
    ]
    encoder.text.side_effect = [
        np.eye(5, 512),
        np.ones((1, 512)) * 0.25,
    ]
    monkeypatch.setattr(archive_worker, "load_encoder", lambda: encoder)
    assert archive_worker.text_query(api)
    assert archive_worker.text_query(api)
    assert archive_worker.text_query(api)
    assert encoder.text.call_args_list[0].args[0] == prompts
    assert encoder.text.call_args_list[1].args[0] == [
        "a person wearing a white pullover"
    ]
    second_resp = api.request.call_args_list[3].args[2]
    assert second_resp["comparisons"][prompts[0]] == second_resp["vector"]
    third_resp = api.request.call_args_list[5].args[2]
    assert third_resp["vector"][0] == pytest.approx(0.25)

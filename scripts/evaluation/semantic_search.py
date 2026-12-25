"""Small fixed validation-only retrieval check. No sealed footage or model fitting."""

import json
from pathlib import Path

import numpy as np
from app.reid import registry
from app.reid.semantic import rank_candidates
from app.reid.semantic_encoder import SemanticEncoder

ROOT = Path("artifacts/runs/phase51_full")
DEVELOPMENT = [
    "person dressed entirely in black",
    "person wearing a white hoodie and a black backpack",
    "person wearing a black top and blue jeans",
    "person looking at a phone",
    "person carrying a red backpack",
    "person wearing a blue cap",
    "person in gray pants",
    "person holding a water bottle",
]
PILOT = [
    "person in black with a black backpack",
    "person wearing a white hoodie and black pants",
    "person in a blue and tan jacket",
    "person in a black jacket and blue jeans",
    "person in a gray hoodie and shorts",
    "person looking at a mobile phone",
    "person wearing a red jacket and tan trousers",
    "person in a black jacket and black pants",
]
HELD = [
    "person in a turquoise shirt and brown jacket",
    "person in a red top and blue jeans",
    "person in a gray quilted jacket",
    "person in a dark blue shirt with white shoes",
    "person wearing a green hoodie",
    "person with glasses and a black backpack",
    "person in black holding a newspaper",
    "person carrying a sheet of paper and wearing a backpack",
]
ABSENT = [
    "person wearing an orange construction helmet",
    "person with a yellow surfboard",
    "person in a purple ball gown",
]
PILOT_ABSENT = [
    "person carrying a purple umbrella",
    "person wearing a pink tutu",
    "person in a yellow spacesuit",
]


def sample():
    rows = [
        json.loads(line)
        for line in (ROOT / "observations.jsonl").read_text().splitlines()
    ]
    gallery = []
    query = []
    extra = []
    for camera in range(8):
        seen = set()
        for r in sorted(
            (r for r in rows if r["camera"] == camera), key=lambda r: -r["quality"]
        ):
            if r["key"] in seen:
                continue
            other = max(
                (x for x in rows if x["key"] == r["key"]),
                key=lambda x: abs(x["frame"] - r["frame"]),
            )
            if other == r:
                raise ValueError("Missing separate query view")
            if len(seen) >= 2:
                seen.add(r["key"])
                if len(seen) == [3, 3, 3, 4, 4, 4, 4, 3][camera]:
                    extra.append((ROOT / r["path"], ROOT / other["path"]))
                    break
                continue
            gallery.append(ROOT / r["path"])
            query.append(ROOT / other["path"])
            seen.add(r["key"])
    gallery.extend(x for x, y in extra)
    query.extend(y for x, y in extra)
    return gallery, query


def combined(text, image):
    results = [
        list(rank_candidates(dict(enumerate(t)), dict(enumerate(i)))[1].values())
        for t, i in zip(text, image, strict=True)
    ]
    return np.array(results)[:, :, 0], np.array(results)[:, :, 1].astype(bool)


def rank(x):
    return (-x).argsort(axis=1, kind="stable").argsort(axis=1) + 1


def evaluate(text, image, negative_text, negative_image):
    fused = 5.5 / (10 + rank(image)) + 5.5 / (10 + rank(text))
    normalized, ok = combined(text, image)
    for name, scores, passing in [
        ("text", text, text >= 0.27),
        ("image", image, image >= 0.8),
        ("combined", normalized, ok),
        ("reciprocal rank", fused, None),
        ("rerank3", np.where(rank(image) <= 3, text, -2), None),
    ]:
        positions = rank(scores).diagonal()
        print(
            name,
            "target at 1, 5",
            sum(positions == 1),
            sum(positions <= 5),
            "accepted target",
            sum(passing.diagonal()) if passing is not None else "-",
        )
    print(
        "negative text", sum(negative_text.max(axis=1) >= 0.27), "/", len(negative_text)
    )
    print(
        "negative image",
        sum(negative_image.max(axis=1) >= 0.8),
        "/",
        len(negative_image),
    )
    print(
        "negative combined",
        sum(combined(negative_text, image[: len(negative_text)])[1].any(axis=1)),
    )


def main():
    gallery, query = sample()
    model = SemanticEncoder()
    visual = model.images(gallery)
    prompts = model.text(DEVELOPMENT + PILOT + HELD + PILOT_ABSENT + ABSENT)
    del model
    enc = registry.build(registry.resolve())
    vectors = enc.encode(gallery + query)
    for start in (0, 8, 16):
        print(["development", "pilot", "held out"][start // 8])
        ix = slice(start, start + 8)
        text = prompts[ix] @ visual[ix].T
        image = vectors[24:][ix] @ vectors[ix].T
        absent = image.copy()
        np.fill_diagonal(absent, -1)
        negatives = prompts[-3:] if start == 16 else prompts[-6:-3]
        evaluate(text, image, negatives @ visual[ix].T, absent)


if __name__ == "__main__":
    main()

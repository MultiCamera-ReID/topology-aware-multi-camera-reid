"""Persistent CLIP process. Check for text queries between indexing batches."""

import json
import logging
import os
import sys
import time
from base64 import b64decode
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

import psutil
from app.reid.semantic import MODEL


def encode_batch(encoder, batch):
    if batch["model"] != MODEL:
        raise ValueError("Semantic model mismatch")
    root = Path(batch["root"]).resolve()
    if not root.is_relative_to(Path("artifacts").resolve()) or root.name != "crops":
        raise ValueError("Invalid crop directory")
    files = [(root / f"{k}-{f}.png").resolve() for k, f in batch["items"]]
    if any(p.parent != root for p in files):
        raise ValueError("Invalid crop")
    rows = encoder.images(files)
    return dict(
        items=[
            [k, f, v.tolist()] for (k, f), v in zip(batch["items"], rows, strict=True)
        ]
    )


def main():
    parent = psutil.Process(int(sys.argv[1])) if len(sys.argv) > 1 else None
    url = os.environ["API_BASE_URL"].rstrip("/") + "/v1/"
    opener = build_opener(ProxyHandler({}))

    def post(path, **data):
        request = Request(
            url + path, json.dumps(data).encode(), {"Content-Type": "application/json"}
        )
        with opener.open(request, timeout=30) as response:
            return json.load(response)

    encoder = None
    while parent is None or parent.is_running():
        try:
            job = post("semantic-worker/poll")
            batch = None if job else post("semantic-worker/batch")
            if not job and not batch:
                time.sleep(1)
                continue
            try:
                if encoder is None:
                    from app.reid.semantic_encoder import SemanticEncoder

                    encoder = SemanticEncoder()
                if job:
                    if job["model_id"] != MODEL:
                        raise ValueError("Semantic model mismatch")
                    query = b64decode(job["image"]).decode()
                    result = dict(
                        model_id=MODEL, vector=encoder.text([query])[0].tolist()
                    )
                    del query
                else:
                    result = encode_batch(encoder, batch)
            except Exception:
                logging.exception("CLIP inference failed")
                result = (
                    dict(error="Check CLIP worker or shorten the description.")
                    if job
                    else dict(failed=True)
                )
            if job:
                post("image-worker/" + job["token"], **result)
            else:
                post("semantic-worker/save", rid=batch["rid"], model=MODEL, **result)
        except Exception:
            logging.exception("Semantic API unavailable")
            time.sleep(5)


if __name__ == "__main__":
    main()

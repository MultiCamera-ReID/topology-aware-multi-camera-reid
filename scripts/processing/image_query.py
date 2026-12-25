"""One isolated image inference. No user files or model paths on disk."""

import json
import sys
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import yaml
from app.detection.yolo import PersonDetector
from app.reid import registry
from PIL import Image, ImageOps


def predict(job):
    with Image.open(
        BytesIO(b64decode(job["image"])), formats=("JPEG", "PNG", "WEBP")
    ) as src:
        if src.width * src.height > 16000000:
            raise ValueError("Image too large")
        image = ImageOps.exif_transpose(src).convert("RGB")
    if job["action"] == "detect":
        cfg = yaml.safe_load(Path("configs/pipeline.yaml").read_text())["detector"]
        detector = PersonDetector(Path("models") / cfg["weights"], cfg, "cpu")
        frame = SimpleNamespace(image=np.asarray(image)[:, :, ::-1].copy())
        return dict(boxes=[d.box for d in next(detector([frame]))])
    cfg = registry.resolve(job["model_id"])
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return dict(vector=registry.build(cfg).encode([buffer])[0].tolist())


if __name__ == "__main__":
    job = json.load(sys.stdin)
    print(json.dumps(dict(model_id=job["model_id"], **predict(job))))

"""Frozen ViT-B/16 inference using CLIP-ReID's visual model only."""

import hashlib
import importlib.util
import subprocess
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def model_config():
    return yaml.safe_load((ROOT / "configs/models.yaml").read_text())["reid"]


class FrozenEncoder:
    def __init__(self, reference, weights, *, device=None):
        import torch
        from torchvision import transforms

        cfg = model_config()
        revision = subprocess.check_output(
            ["git", "-C", str(reference), "rev-parse", "HEAD"], text=True
        ).strip()
        if revision != cfg["upstream_revision"]:
            raise ValueError("Unexpected CLIP-ReID revision")
        with weights.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != cfg["weights_sha256"]:
                raise ValueError("Unexpected pretrained weights")
        source = reference / "model/clip/model.py"
        spec = importlib.util.spec_from_file_location("clip_visual", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        state = torch.jit.load(str(weights), map_location="cpu").state_dict()
        self.encoder = (
            module.build_model(state, 16, 8, 16).visual.float().eval().to(self.device)
        )
        self.transform = transforms.Compose(
            [
                transforms.Resize((256, 128)),
                transforms.ToTensor(),
                transforms.Normalize([0.5] * 3, [0.5] * 3),
            ]
        )

    def encode(self, paths, batch_size=16):
        import torch

        if not paths or batch_size <= 0:
            raise ValueError("Expected images and a positive batch size")
        features = []
        with torch.inference_mode():
            for offset in range(0, len(paths), batch_size):
                images = []
                for path in paths[offset : offset + batch_size]:
                    with Image.open(path) as image:
                        images.append(self.transform(image.convert("RGB")))
                _, last, proj = self.encoder(torch.stack(images).to(self.device))
                joined = torch.cat([last[:, 0], proj[:, 0]], dim=1)
                features.append(torch.nn.functional.normalize(joined).cpu().numpy())
        result = np.concatenate(features)
        if not np.allclose(np.linalg.norm(result, axis=1), 1, atol=1e-5):
            raise ValueError("Invalid encoder output")
        return result

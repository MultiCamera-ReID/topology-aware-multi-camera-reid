"""Frozen CLIP with its native 14x14 patch grid and paired text tower."""

import importlib.util
import os
import subprocess
from pathlib import Path

import torch
from PIL import Image, ImageOps
from torchvision import transforms

from app.reid.registry import digest
from app.reid.semantic import BASE, MEAN, STD, VOCAB


def module(folder, name):
    spec = importlib.util.spec_from_file_location(name, folder / (name + ".py"))
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


class SemanticEncoder:
    def __init__(self, *, device=None):
        torch.set_num_threads(min(6, os.cpu_count() or 1))
        ref = Path("artifacts/clip_reference")
        folder = ref / "model/clip"
        weights = Path("models") / BASE["weights_path"]
        rev = subprocess.check_output(
            ["git", "-C", str(ref), "rev-parse", "HEAD"], text=True
        )
        if (
            rev.strip() != BASE["upstream_revision"]
            or digest(weights) != BASE["weights_sha256"]
            or digest(folder / "bpe_simple_vocab_16e6.txt.gz") != VOCAB
        ):
            raise ValueError("Unexpected CLIP weights, vocabulary or revision")
        self.tokenizer = module(folder, "simple_tokenizer").SimpleTokenizer()
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        state = torch.jit.load(str(weights), map_location="cpu").state_dict()
        self.model = (
            module(folder, "model")
            .build_model(state, 14, 14, 16)
            .float()
            .eval()
            .to(self.device)
        )
        self.transform = transforms.Compose(
            [transforms.ToTensor(), transforms.Normalize(MEAN, STD)]
        )

    def unit(self, vectors):
        if not torch.isfinite(vectors).all() or (vectors.norm(dim=1) < 1e-6).any():
            raise ValueError("Invalid semantic vector")
        return torch.nn.functional.normalize(vectors).cpu().numpy()

    @torch.inference_mode()
    def text(self, descriptions):
        tokens = torch.zeros(len(descriptions), 77, dtype=torch.long)
        for i, text in enumerate(descriptions):
            ids = self.tokenizer.encode(text.strip())
            if not 1 <= len(ids) <= 75 or max(ids) >= 49406:
                raise ValueError("Use a shorter description without special tokens.")
            tokens[i, : len(ids) + 2] = torch.tensor([49406, *ids, 49407])
        return self.unit(self.model.encode_text(tokens.to(self.device)))

    @torch.inference_mode()
    def images(self, paths):
        batch = []
        for path in paths:
            with Image.open(path) as im:
                square = ImageOps.pad(
                    im.convert("RGB"),
                    (224, 224),
                    method=Image.Resampling.BICUBIC,
                    color=(123, 117, 104),
                )
                batch.append(self.transform(square))
        projected = self.model.encode_image(torch.stack(batch).to(self.device))[-1]
        return self.unit(projected[:, 0])

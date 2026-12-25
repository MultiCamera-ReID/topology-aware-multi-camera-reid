"""Versioned semantic space, independent of the identity descriptor."""

import numpy as np

from app.reid.registry import fingerprint, model_config

BASE = model_config()
VOCAB = "924691ac288e54409236115652ad4aa250f48203de50a9e4722a6ecd48d6804a"
MEAN = [0.48145466, 0.4578275, 0.40821073]
STD = [0.26862954, 0.26130258, 0.27577711]
MODEL = fingerprint(
    dict(
        version="clip-vit-b16-rgb-pad224-v1",
        weights=BASE["weights_sha256"],
        revision=BASE["upstream_revision"],
        vocab=VOCAB,
        mean=MEAN,
        std=STD,
        projection=512,
    )
)


def rank_candidates(text_scores, image_scores=None):
    """Fuse standardized evidence only over tracks present in both spaces."""
    keys = list(image_scores if image_scores is not None else text_scores)
    if not keys:
        raise ValueError("No candidates")
    text = np.array([text_scores[k] for k in keys], dtype=float)
    threshold = 0.27
    if image_scores is None:
        # More unrelated crops increase the maximum by chance. Interpolate
        # between the small validation gallery and the full SCOUT recording.
        scale = float(np.clip(np.log(len(keys) / 8) / np.log(1308 / 8), 0, 1))
        threshold += 0.04 * scale
        if len(keys) >= 30:
            threshold = max(threshold, float(text.mean() + 2 * text.std()))
        scores, accepted = text, text >= threshold
    else:
        image = np.array([image_scores[k] for k in keys], dtype=float)

        def standardize(x):
            return (x - x.mean()) / max(float(x.std()), 1e-6)

        scores = (standardize(text) + standardize(image)) / 2
        if len(keys) < 3 or min(text.std(), image.std()) < 1e-6:
            accepted = (text >= threshold) & (image >= 0.8)
        else:
            accepted = (text >= threshold) & (image >= image.mean()) & (scores >= 1)
            if len(keys) >= 30:
                accepted &= (image >= 0.80) & (scores >= 2)
    return threshold, {
        k: (float(score), bool(ok))
        for k, score, ok in zip(keys, scores, accepted, strict=True)
    }

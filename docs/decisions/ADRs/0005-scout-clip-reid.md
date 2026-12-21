# ADR 0005 — SCOUT and CLIP-ReID

Accepted for main. Supersedes ADR 0004.

Use SCOUT for supervised training, evaluation and reserved demonstrations. Start with ViT-B/16 using [CLIP-ReID](https://github.com/Syliz517/CLIP-ReID/tree/eb1898b72c882875f478bebfc6d41644eece0a5d). Freeze the pretrained comparison before learning prompts and fine-tuning the image encoder. Keep checkpoint path and embedding dimension unset until verified against the exported encoder. The choice requires a CUDA training host and a SCOUT adapter. Evaluate geometry and time separately from appearance to measure their contribution.

# ADR 0005 — SCOUT and CLIP-ReID

Accepted for main. Supersedes ADR 0004.

Reserve SCOUT for evaluation and closed demonstrations. Use frozen CLIP throughout development. Adapt only at the end using independent training data. Start with ViT-B/16 using [CLIP-ReID](https://github.com/Syliz517/CLIP-ReID/tree/eb1898b72c882875f478bebfc6d41644eece0a5d). Freeze the pretrained comparison before learning prompts and fine-tuning the image encoder. The frozen descriptor has 1,280 dimensions. Keep its cache separate from later encoders. The choice requires a CUDA training host and a SCOUT adapter. Evaluate geometry and time separately from appearance to measure their contribution.

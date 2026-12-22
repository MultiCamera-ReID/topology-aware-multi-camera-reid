"""Run on the Linux training host after installing requirements-training.lock."""

import shutil
from pathlib import Path

import torch
import torchvision


def main():
    print(torch.__version__, torchvision.__version__)
    print("Free GiB", shutil.disk_usage(Path.cwd()).free / 2**30)
    if not torch.cuda.is_available():
        raise SystemExit("CUDA unavailable")
    print(
        torch.cuda.get_device_name(), "VRAM GiB", torch.cuda.mem_get_info()[1] / 2**30
    )
    print(
        "CUDA runtime",
        torch.version.cuda,
        "capability",
        torch.cuda.get_device_capability(),
    )
    layer = torch.nn.Linear(16, 4).cuda()
    loss = layer(torch.ones(2, 16, device="cuda")).square().mean()
    loss.backward()
    if not torch.isfinite(layer.weight.grad).all():
        raise SystemExit("Invalid gradient")
    print("CUDA backward pass OK")


if __name__ == "__main__":
    main()

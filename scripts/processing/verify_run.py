"""Verify private output consistency without reading any source or label files."""

import argparse
import json
from pathlib import Path

from app.pipeline.verify import verify

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    out = parser.parse_args().folder
    result = verify(out)
    print(result)
    (out / "verification.json").write_text(json.dumps(result, indent=2))

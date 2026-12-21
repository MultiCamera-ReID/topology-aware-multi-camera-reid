"""Create a local self-contained graph report with sibling validation crops."""

import argparse
import json
from pathlib import Path


def render(folder):
    payload = {}
    for name in ("graph", "footprints", "report"):
        payload[name] = json.loads((folder / f"{name}.json").read_text())
    if payload["graph"]["graph"]["id"] != payload["report"]["graph"]:
        raise ValueError("Incompatible graph and evaluation")
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8-sig")
    content = template.replace("/*DATA*/", json.dumps(payload).replace("<", r"\u003c"))
    (folder / "index.html").write_text(content, encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path("artifacts/scout/topology"))
    render(parser.parse_args().folder)

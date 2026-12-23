"""Read back local frame hashes and test JPEG decoding without the SSD."""

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from scripts.data.expanded_metadata import ARCH, DST
from scripts.data.expanded_plan import DEMO_CAMS, DEMO_END, DEMO_START

cv2.setNumThreads(1)


def verify(record):
    checksum, rel = record.split("  ", 1)
    data = (DST / rel).read_bytes()
    if hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError(f"Wrong frame hash {rel}")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_REDUCED_COLOR_8)
    if image is None or not data.endswith(b"\xff\xd9"):
        raise ValueError(f"Invalid JPEG {rel}")
    return len(data)


def main():
    report = {}
    with ThreadPoolExecutor(5) as pool:
        for seq, cams in [(1, reversed(range(8))), (2, DEMO_CAMS)]:
            for cam in cams:
                tag = f"seq{seq}_cam{cam}"
                log = ARCH / "frames" / f"{tag}.sha256"
                indices = range(11960) if seq == 1 else range(DEMO_START, DEMO_END)
                for _ in range(720):
                    if log.is_file() and len(log.read_text().splitlines()) == len(
                        indices
                    ):
                        break
                    time.sleep(5)
                lines = log.read_text().splitlines()
                for i, line in zip(indices, lines, strict=True):
                    if (
                        line.split("  ", 1)[1]
                        != f"images/sequence_{seq}/cam_{cam}/image_{i}.jpg"
                    ):
                        raise ValueError(tag)
                size = sum(pool.map(verify, lines))
                report[tag] = dict(bytes=size, frames=len(lines))
                print("VERIFIED", tag, size, len(lines), flush=True)
    (ARCH / "frames_verified.json").write_text(json.dumps(report, indent=2))
    print("Verified frames", sum(item["frames"] for item in report.values()))


if __name__ == "__main__":
    main()

"""Profile fresh worker inference without connecting to the archive database."""

import argparse
import json
import os
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psutil
from app.reid.registry import fingerprint, resolve
from dotenv import load_dotenv
from scripts.processing import archive_worker as worker


class LocalInputs:
    def __init__(self, observations):
        self.items = [
            dict(locator=row["crop_locator"], track_id=row["local_key"], media_id=i)
            for i, row in enumerate(observations)
            if row["crop_locator"]
        ]
        self.outputs = {}

    def request(self, method, path, body=None, timeout=None):
        if method == "GET":
            model = (
                fingerprint(resolve()) if "appearance-inputs" in path else worker.MODEL
            )
            return dict(items=self.items, model=model)
        self.outputs[path.split("/")[-1]] = len(body["items"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", nargs="+", type=Path)
    parser.add_argument("--seconds", type=int, default=10)
    args = parser.parse_args()
    load_dotenv()
    if args.seconds <= 0:
        parser.error("Duration must be positive")
    process = psutil.Process()
    root = Path("artifacts/v2_media")
    root.mkdir(parents=True, exist_ok=True)
    start = datetime.now(UTC)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        for i, clip in enumerate(args.clips):
            os.environ["ARCHIVE_HOST_ROOT"] = str(clip.resolve().parent)
            stat = clip.stat()
            cap = worker.cv2.VideoCapture(str(clip))
            fps = cap.get(worker.cv2.CAP_PROP_FPS)
            frames = cap.get(worker.cv2.CAP_PROP_FRAME_COUNT)
            cap.release()
            if fps <= 0 or frames < args.seconds * fps:
                parser.error(f"Insufficient footage in {clip}")
            work = dict(
                site_id=Path(folder).name,
                segment_id=i,
                work_id=i + 1,
                lease_owner="offline",
                attempt=1,
                source_settings={"root": "/archive"},
                external_key=clip.name,
                file_bytes=stat.st_size,
                modified_ns=stat.st_mtime_ns,
                starts_at=start,
                recording_starts_at=start,
                ends_at=start + timedelta(seconds=args.seconds),
            )
            process.cpu_percent()
            t0 = time.perf_counter()
            tracks, observations = worker.process_tracking(work)
            t1 = time.perf_counter()
            inputs = LocalInputs(observations)
            worker.process_appearance(inputs, work)
            t2 = time.perf_counter()
            worker.process_semantic(inputs, work)
            t3 = time.perf_counter()
            print(
                json.dumps(
                    dict(
                        clip=clip.name,
                        seconds=args.seconds,
                        tracks=len(tracks),
                        observations=len(observations),
                        vectors=inputs.outputs,
                        tracking_s=t1 - t0,
                        appearance_s=t2 - t1,
                        semantic_s=t3 - t2,
                        total_s=t3 - t0,
                        cpu_percent=process.cpu_percent(),
                        peak_mib=getattr(process.memory_info(), "peak_wset", 0) / 2**20,
                    )
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()

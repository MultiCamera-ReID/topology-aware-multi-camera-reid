"""Local-only. No archive/database writes. Python 3.11+ and ffprobe for --source."""
import argparse
import json
import math
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path


def positive(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise argparse.ArgumentTypeError("must be positive and finite")
    return n


def model(cams=24, days=7, fps=10, density=1549/1196, rate=0.62, mib=64.3,
          mbps=4, extra=100, target=None):
    arrival = cams * 86400
    target = target if target is not None else cams * 1.25
    files = arrival * density
    feature = arrival / 3600 * days * mib / 1024
    return {
        "nominal_5min_segments": math.ceil(arrival * days / 300),
        "exceeds_20000_if_aligned": arrival * days / 300 > 20000,
        "source_retained_decimal_TB": cams * days * mbps * .0108,
        "feature_GiB": feature, "usable_GiB_with_extra_and_25pct_free": (feature + extra) / .75,
        "target_R": target, "target_nominal_detector_fps": 2 * target,
        "decode_fps_one_complete_pass": target * fps,
        "decode_fps_two_complete_passes": 2 * target * fps,
        "target_images_per_sec_each_encoder_if_same_inputs": target * density,
        "target_serial_seconds_per_300s": 300 / target,
        "jpeg_per_day": files, "automatic_delete_ceiling_per_day": 144000,
        "unremoved_files_per_day_at_steady_state_at_least": max(0, files - 144000),
        "required_deletes_per_sec_if_one_file_per_view": files / 86400,
        "demo_20min_wall_hours_at_R": cams / (3 * rate),
        "net_backlog_added_camera_hours_per_day": max(0, cams - rate) * 24,
        "recovery_hours_after_2h_loss": 2 * cams / (rate - cams) if rate > cams else None,
        "sustainable_camera_count_with_25pct_margin_if_R_is_representative": math.floor(rate / 1.25),
    }


def probe(path):
    stamp = path.stat()
    result = subprocess.run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,avg_frame_rate,r_frame_rate,nb_frames,duration:format=duration",
        "-of", "json", str(path.resolve())], capture_output=True, text=True, check=True, timeout=90)
    info = json.loads(result.stdout)
    stream = info["streams"][0]
    seconds = positive(stream.get("duration") or info["format"]["duration"])
    fps = positive(Fraction(stream["avg_frame_rate"]))
    if path.stat().st_mtime_ns != stamp.st_mtime_ns or path.stat().st_size != stamp.st_size:
        raise ValueError("File changed during probe")
    return {"file": str(path), "bytes": stamp.st_size, "seconds": seconds,
            "avg_fps": fps, "worker_stride_fps_if_CFR": fps / max(1, round(fps / 2)),
            "Mbps": stamp.st_size * 8 / seconds / 1e6, "stream": stream}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key, default in dict(cameras=24, days=7, fps=10, density=1549/1196, rate=.62,
                             mib=64.3, mbps=4, extra=100, target=None).items():
        p.add_argument("--"+key, type=positive, default=default)
    p.add_argument("--source", type=Path)
    p.add_argument("--volume", type=Path, action="append", default=[])
    args = p.parse_args()
    if int(args.cameras) != args.cameras:
        p.error("Use a whole number of cameras")
    values = dict(vars(args))
    root = values.pop("source")
    volumes = values.pop("volume")
    out = {"planning_inputs": values,
           "scenario_only": model(args.cameras, args.days, args.fps, args.density,
                                  args.rate, args.mib, args.mbps, args.extra, args.target)}
    if root:
        if not root.is_dir():
            p.error("Source must be a folder")
        paths = sorted(f for f in root.rglob("*") if f.is_file() and f.suffix.lower()==".mp4")
        if not paths:
            p.error("No MP4 files were found")
        rows = [probe(f) for f in paths]
        seconds = sum(row["seconds"] for row in rows)
        out["source_inventory"] = {
            "mp4_count": len(rows), "count_equals_cameras": len(rows)==args.cameras,
            "summed_file_hours": seconds / 3600,
            "summed_bytes": sum(r["bytes"] for r in rows),
            "wall_hours_if_all_disjoint_per_camera_at_R": seconds / 3600 / args.rate,
            "files": rows,
            "warning": "File metadata only. Check roster, clocks, actual decode, overlaps and missing footage separately. Scenario inputs above stay independent."}
        volumes.append(root)
    out["free_bytes_by_path_do_not_add"] = {str(v.resolve()): shutil.disk_usage(v).free for v in volumes}
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

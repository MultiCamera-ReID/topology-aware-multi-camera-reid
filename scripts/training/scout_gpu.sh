#!/usr/bin/env bash
# Run from the private directory containing SHA256SUMS and the four archives.
set -euo pipefail
umask 077
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export PYTHONUNBUFFERED=1
action=${1:-help}
batch=${2:-16}
case "$action" in
    host|run|verify|setup|check|stage1|stage2|export) ;;
    *) echo "Usage: bash scout_gpu.sh host|run|verify|setup|check|stage1|stage2|export [16|8]"; exit 2 ;;
esac
[[ "$batch" == 16 || "$batch" == 8 ]] || exit 2
if [[ "$action" == host || "$action" == run ]]; then
    for tool in git unzip python3.11 tar flock nvidia-smi sha256sum; do
        command -v "$tool" >/dev/null || { echo "Missing $tool"; exit 1; }
    done
    python3.11 - <<'PY'
import ensurepip, platform, shutil, venv
if platform.system() != "Linux" or platform.machine() != "x86_64":
    raise SystemExit("Use x86_64 Linux for this package")
print("Free GiB", round(shutil.disk_usage(".").free / 2**30, 1))
PY
    nvidia-smi --query-gpu=name,memory.free,driver_version --format=csv
    [[ "$action" == host ]] && exit 0
    exec 8>.scout-run.lock
    flock -n 8 || { echo "Automatic run already active"; exit 1; }
    bash "$0" verify
    if [[ ! -d scout-run ]]; then
        bash "$0" setup
    fi
    if [[ ! -f scout-run/logs/SHA256SUMS ]]; then
        echo "Incomplete setup. Preserve scout-run and retry in a fresh directory."
        exit 1
    fi
    cmp SHA256SUMS scout-run/logs/SHA256SUMS
    if [[ ! -f scout-run/logs/checked.sha256 ]]; then
        bash "$0" check
    fi
    if [[ ! -f scout-run/logs/prompts.sha256 ]]; then
        bash "$0" stage1 "$batch"
    fi
    bash "$0" stage2 "$batch"
    bash "$0" export
    exit 0
fi
if [[ "$action" == verify || "$action" == setup ]]; then
    sha256sum -c SHA256SUMS
    [[ "$action" == verify ]] && exit 0
fi
exec 9>.scout-job.lock
flock -n 9 || { echo "A job is already running here."; exit 1; }
if [[ "$action" == setup ]]; then
    mkdir scout-run
    for file in clip-vit-b16.zip clipreid-runner.zip scout-train.zip scout-validation.zip; do
        unzip -n -q "$file" -d scout-run
    done
    cd scout-run
    git clone artifacts/clip_reference.bundle artifacts/clip_reference
    [[ $(git -C artifacts/clip_reference rev-parse HEAD) == eb1898b72c882875f478bebfc6d41644eece0a5d ]]
    python3.11 -m venv .venv-training
    .venv-training/bin/python -m pip install --no-cache-dir -r requirements-training.lock
    .venv-training/bin/python -m pip check
    mkdir logs
    cp ../SHA256SUMS logs/
    exit 0
fi
cd scout-run
source .venv-training/bin/activate
run() {
    local name=$1
    shift
    date -u | tee -a "logs/$name.txt"
    "$@" 2>&1 | tee -a "logs/$name.txt"
}
case "$action" in
    check)
        if [[ -f logs/checked.sha256 ]]; then
            mv logs/checked.sha256 "logs/previous-$(date -u +%s).sha256"
        fi
        run gpu nvidia-smi
        python -m pip freeze > logs/packages.txt
        run preflight python scripts/setup/check_training.py
        run loaders python scripts/training/check_loaders.py
        grep -F 'queries, classes, cameras:' logs/loaders.txt | tail -1 | grep -Fx 'queries, classes, cameras: 187 301 8'
        run synthetic python scripts/training/finetune_image_encoder.py
        run smoke python scripts/training/learn_prompts.py
        sha256sum scripts/training/*.py app/datasets/scout.py app/reid/metrics.py requirements-training.lock configs/models.yaml artifacts/scout/development.csv > logs/checked.sha256
        ;;
    stage1|stage2)
        sha256sum -c logs/checked.sha256
        run preflight python scripts/setup/check_training.py
        if [[ "$action" == stage2 ]]; then
            sha256sum -c logs/prompts.sha256
        fi
        run "$action" python "scripts/training/$action.py" --train --batch "$batch"
        if [[ "$action" == stage1 ]]; then
            sha256sum artifacts/scout/stage1/latest.pt > logs/prompts.sha256
        fi
        ;;
    export)
        python - <<'PY'
from pathlib import Path
import hashlib
import json
folder = Path("artifacts/scout/stage2")
history = json.loads((folder / "history.json").read_bytes())
report = json.loads((folder / "reload.json").read_bytes())
with (folder / "best_visual.pt").open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
if [r["epoch"] for r in history] != list(range(1, 61)) or digest != report["sha256"]:
    raise SystemExit("Incomplete training or mismatched export")
best = max((r for r in history if "mAP" in r), key=lambda r: r["mAP"])
if best["epoch"] != report["epoch"] or abs(best["mAP"] - report["mAP"]) > 1e-5:
    raise SystemExit("Reload does not match the selected epoch")
print(report)
PY
        sha256sum artifacts/scout/stage2/best_visual.pt > logs/best_visual.sha256
        out="../clipreid-result-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
        tar -czf "$out" logs artifacts/scout/stage1/history.jsonl \
            artifacts/scout/stage2/{history.json,reload.json,best_visual.pt} \
            artifacts/scout/pilot_frozen.json configs/models.yaml
        cd ..
        out=${out##*/}
        sha256sum "$out" | tee "$out.sha256"
        ;;
esac

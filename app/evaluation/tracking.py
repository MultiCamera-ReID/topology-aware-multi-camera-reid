"""Single-class detection and local tracking metrics on aligned frame lists."""

import numpy as np


def iou(a, b):
    a = np.asarray(a, float).reshape(-1, 4)
    b = np.asarray(b, float).reshape(-1, 4)
    left = np.maximum(a[:, None, :2], b[:, :2])
    right = np.minimum(a[:, None, 2:], b[:, 2:])
    overlap = np.prod(np.maximum(0, right - left), axis=2)
    union = (
        np.prod(a[:, 2:] - a[:, :2], axis=1)[:, None]
        + np.prod(b[:, 2:] - b[:, :2], axis=1)
        - overlap
    )
    return overlap / np.maximum(union, 1e-12)


def average_precision(hits, total):
    """101-point interpolated AP for predictions sorted by decreasing score."""
    if not total:
        return None
    tp = np.cumsum(hits)
    precision = tp / np.arange(1, len(tp) + 1)
    envelope = np.maximum.accumulate(precision[::-1])[::-1]
    recall = tp / total
    return float(
        np.mean(np.r_[envelope, 0][np.searchsorted(recall, np.arange(101) / 100)])
    )


def detection_metrics(gt, det, threshold=0.25):
    scores = []
    total = large = large_tp = 0
    for truth, predictions in zip(gt, det, strict=True):
        boxes = [box for _, box in truth]
        total += len(boxes)
        large += sum(b[3] - b[1] >= 64 for b in boxes)
        ordered = sorted(predictions, key=lambda d: -d["confidence"])
        sim = iou([d["box"] for d in ordered], boxes)
        for d, row in zip(ordered, sim, strict=True):
            conf = d["confidence"]
            match = bool(len(row) and row.max() >= 0.5)
            if match:
                j = int(row.argmax())
                if conf >= threshold and boxes[j][3] - boxes[j][1] >= 64:
                    large_tp += 1
                sim[:, j] = -1
            scores.append((conf, match))
    scores.sort(key=lambda x: -x[0])
    eligible = [hit for conf, hit in scores if conf >= threshold]
    tp = sum(eligible)
    return dict(
        reference_boxes=total,
        tp=tp,
        fp=len(eligible) - tp,
        fn=total - tp,
        precision=tp / len(eligible) if eligible else 0.0,
        recall=tp / total if total else None,
        ap50=average_precision([h for _, h in scores], total),
        height64_boxes=large,
        height64_recall=large_tp / large if large else None,
    )


def fragmentations(data):
    """Count reacquisitions after a missed visible frame, including blank outputs."""
    from scipy.optimize import linear_sum_assignment

    last = {}
    seen = set()
    interrupted = set()
    count = 0
    for ids, pred, sim in zip(
        data["gt_ids"], data["tracker_ids"], data["similarity_scores"], strict=True
    ):
        previous = np.array([last.get(i, -1) for i in ids])
        score = np.where(sim >= 0.5, sim + 1000 * (previous[:, None] == pred), 0.0)
        rows, cols = linear_sum_assignment(score, maximize=True)
        last = {
            ids[i]: pred[j] for i, j in zip(rows, cols, strict=True) if score[i, j] > 0
        }
        matched = set(last)
        count += len(matched & interrupted)
        interrupted.difference_update(matched)
        interrupted.update((seen & set(ids)) - matched)
        seen.update(matched)
    return count


def tracking_metrics(gt, tracks):
    from trackeval.metrics import CLEAR, HOTA, Identity

    data = dict(num_timesteps=len(gt))
    for key, frames in (("gt", gt), ("tracker", tracks)):
        ids = {}
        timeline = []
        for frame in frames:
            frame_ids = [ids.setdefault(pid, len(ids)) for pid, _ in frame]
            if len(set(frame_ids)) != len(frame_ids):
                raise ValueError("Duplicate ID within frame")
            timeline.append(np.array(frame_ids, dtype=int))
        data[key + "_ids"] = timeline
        data["num_" + key + "_ids"] = len(ids)
        data["num_" + key + "_dets"] = sum(map(len, frames))
    data["similarity_scores"] = [
        iou([b for _, b in a], [b for _, b in p])
        for a, p in zip(gt, tracks, strict=True)
    ]
    config = dict(PRINT_CONFIG=False, THRESHOLD=0.5)
    clear = CLEAR(config).eval_sequence(data)
    hota = HOTA().eval_sequence(data)
    ident = Identity(config).eval_sequence(data)
    return dict(
        gt_ids=data["num_gt_ids"],
        predicted_ids=data["num_tracker_ids"],
        idf1=float(ident["IDF1"]),
        hota=float(hota["HOTA"].mean()),
        mota=float(clear["MOTA"]),
        fragmentations=fragmentations(data),
        trackeval_frag=int(clear["Frag"]),
        id_switches=int(clear["IDSW"]),
        tracking_tp=int(clear["CLR_TP"]),
        tracking_fp=int(clear["CLR_FP"]),
        tracking_fn=int(clear["CLR_FN"]),
    )

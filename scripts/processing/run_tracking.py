import sys
from pathlib import Path
import json
import uuid
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.tracking.tracker import CameraTracker
from app.core.domain import Detection

def run_tracking():
    detection_dir = Path("artifacts/detections")
    output_dir = Path("artifacts/tracks")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    for det_file in detection_dir.glob("*.json"):
        video_id = det_file.stem
        print(f"Running tracking for video {video_id}")
        
        with open(det_file, "r") as f:
            detections_data = json.load(f)
            
        if not detections_data:
            continue
            
        camera_id = uuid.UUID(detections_data[0]["camera_id"])
        tracker = CameraTracker(camera_id=camera_id)
        
        # Group by frame number
        frames = {}
        for d in detections_data:
            fn = d["frame_number"]
            if fn not in frames:
                frames[fn] = []
            
            frames[fn].append(Detection(
                frame_number=fn,
                timestamp=datetime.fromisoformat(d["timestamp"]),
                camera_id=camera_id,
                bounding_box=tuple(d["bounding_box"]),
                confidence=d["confidence"],
                class_id=d["class_id"]
            ))
            
        # Update tracker frame by frame
        for fn in sorted(frames.keys()):
            tracker.update(frames[fn])
            
        tracklets = tracker.get_all_tracklets()
        
        output_data = []
        for t in tracklets:
            output_data.append({
                "tracklet_id": str(t.tracklet_id),
                "camera_id": str(t.camera_id),
                "local_track_id": t.local_track_id,
                "start_frame": t.start_frame,
                "end_frame": t.end_frame,
                "start_time": t.start_time.isoformat(),
                "end_time": t.end_time.isoformat(),
                "observation_count": len(t.observations),
                "observations": [
                    {
                        "frame_number": o.frame_number,
                        "timestamp": o.timestamp.isoformat(),
                        "bounding_box": o.bounding_box,
                        "confidence": o.confidence
                    } for o in t.observations
                ]
            })
            
        print(f"Generated {len(tracklets)} tracklets for video {video_id}")
        
        out_file = output_dir / f"{video_id}.json"
        with open(out_file, "w") as f:
            json.dump(output_data, f, indent=4)
        print(f"Tracks saved to {out_file}")

if __name__ == "__main__":
    run_tracking()

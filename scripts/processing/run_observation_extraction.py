import sys
from pathlib import Path
import json
import cv2
import uuid
import os
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import Video
from app.pipeline.ingestion import VideoIngestor
from app.tracking.tracker import LocalTracklet, TrackletObservation
from app.processing.selection import QualitySelector

def run_extraction():
    Session = get_session_factory()
    tracks_dir = Path("artifacts/tracks")
    crops_dir = Path("artifacts/crops")
    crops_dir.mkdir(parents=True, exist_ok=True)
    
    selector = QualitySelector(min_track_length=5, max_samples=5, min_size=(64, 128))
    
    with Session() as session:
        videos = session.query(Video).all()
        
        all_observations = []
        
        for vid in videos:
            track_file = tracks_dir / f"{vid.id}.json"
            if not track_file.exists():
                print(f"No tracks found for {vid.id}")
                continue
                
            with open(track_file, "r") as f:
                tracklets_data = json.load(f)
                
            if not tracklets_data:
                continue
                
            sess = vid.sessions[0] if vid.sessions else None
            session_id = sess.id if sess else vid.camera_id
            
            # Reconstruct LocalTracklet objects
            tracklets = []
            frame_indices_needed = set()
            for td in tracklets_data:
                obs_list = []
                for od in td["observations"]:
                    obs = TrackletObservation(
                        frame_number=od["frame_number"],
                        timestamp=datetime.fromisoformat(od["timestamp"]),
                        bounding_box=tuple(od["bounding_box"]),
                        confidence=od["confidence"]
                    )
                    obs_list.append(obs)
                    frame_indices_needed.add(od["frame_number"])
                    
                tracklets.append(LocalTracklet(
                    tracklet_id=uuid.UUID(td["tracklet_id"]),
                    camera_id=uuid.UUID(td["camera_id"]),
                    local_track_id=td["local_track_id"],
                    start_frame=td["start_frame"],
                    end_frame=td["end_frame"],
                    start_time=datetime.fromisoformat(td["start_time"]),
                    end_time=datetime.fromisoformat(td["end_time"]),
                    observations=obs_list
                ))
                
            # Ingest only needed frames
            ingestor = VideoIngestor(
                video_id=vid.id,
                camera_id=vid.camera_id,
                session_id=session_id,
                file_path=vid.file_path,
                start_time=vid.start_time,
                target_fps=vid.fps
            )
            
            print(f"Extracting observations for {vid.id}")
            
            frames_buffer = {}
            for frame in ingestor.ingest():
                if frame.frame_number in frame_indices_needed:
                    frames_buffer[frame.frame_number] = frame
                    
            for tracklet in tracklets:
                observations = selector.select(tracklet, frames_buffer)
                for obs in observations:
                    # Save crop
                    crop_filename = f"{obs.observation_id}.jpg"
                    crop_path = crops_dir / crop_filename
                    cv2.imwrite(str(crop_path), obs.crop_image)
                    
                    all_observations.append({
                        "observation_id": str(obs.observation_id),
                        "tracklet_id": str(obs.tracklet_id),
                        "camera_id": str(obs.camera_id),
                        "video_id": str(vid.id),
                        "frame_number": obs.frame_number,
                        "timestamp": obs.timestamp,
                        "bounding_box": obs.bounding_box,
                        "crop_path": str(crop_path)
                    })
                    
        with open("artifacts/observations_manifest.json", "w") as f:
            json.dump(all_observations, f, indent=4)
        print(f"Extracted {len(all_observations)} observations total")

if __name__ == "__main__":
    run_extraction()

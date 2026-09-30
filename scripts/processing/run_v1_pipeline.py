import sys
from pathlib import Path
import json
import uuid
from datetime import datetime
import cv2
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import Video, ProcessingSession
from app.pipeline.ingestion import VideoIngestor
from app.detection.detector import PersonDetector
from app.tracking.tracker import CameraTracker
from app.processing.selection import QualitySelector
from app.reid.extractor import OSNetExtractor
from app.matching.associator import GlobalAssociator

def run_pipeline():
    print("Starting End-to-End V1 Pipeline...")
    SessionLocal = get_session_factory()
    
    # We will use the DB directly for simplicity where appropriate, 
    # but the API routers are available for the UI.
    with SessionLocal() as db:
        videos = db.query(Video).all()
        if not videos:
            print("No videos registered. Run register_sources.py first.")
            return
            
        print(f"Found {len(videos)} videos.")
        
        # 1-2. Create a processing session
        session_obj = ProcessingSession(
            video_id=videos[0].id,
            run_manifest={"version": "v1", "timestamp": datetime.utcnow().isoformat()}
        )
        db.add(session_obj)
        db.commit()
        session_id = session_obj.id
        
        detector = PersonDetector()
        selector = QualitySelector()
        extractor = OSNetExtractor()
        
        # 3. Process each camera independently
        for vid in videos:
            print(f"Processing video {vid.id} from camera {vid.camera_id}")
            ingestor = VideoIngestor(
                video_id=vid.id,
                camera_id=vid.camera_id,
                session_id=session_id,
                file_path=vid.file_path,
                start_time=vid.start_time,
                target_fps=vid.fps
            )
            
            tracker = CameraTracker(camera_id=vid.camera_id)
            frames_buffer = {}
            
            # 4-7: Detection and Tracking
            print("  Running detection and tracking...")
            for frame in ingestor.ingest():
                frames_buffer[frame.frame_number] = frame
                detections = detector.detect(frame)
                tracker.update(detections)
                
            tracklets = tracker.get_all_tracklets()
            print(f"  Generated {len(tracklets)} tracklets.")
            
            # 8. Select observations
            all_observations = []
            print("  Extracting observations...")
            for t in tracklets:
                observations = selector.select(t, frames_buffer)
                all_observations.extend(observations)
                
            print(f"  Selected {len(all_observations)} observations.")
            
            # 9. Generate embeddings
            print("  Extracting embeddings...")
            embeddings = []
            for obs in all_observations:
                feature = extractor.extract(obs)
                embeddings.append({
                    "observation": obs,
                    "vector": feature.tolist(),
                    "model_version": extractor.model_version,
                    "preprocessing_version": extractor.preprocessing_version,
                    "dimension": extractor.embedding_dimension
                })
                
            # 10. Ingest metadata and vectors
            print("  Saving to database...")
            # We bypass HTTP for speed but use the exact same schema.
            # In a real deployed setup, we would POST to /api/v1/ingestion/...
            from app.storage.models import Tracklet, Observation, Embedding
            for t in tracklets:
                db_t = Tracklet(
                    id=t.tracklet_id,
                    session_id=session_id,
                    camera_id=t.camera_id,
                    local_track_id=t.local_track_id,
                    start_frame=t.start_frame,
                    end_frame=t.end_frame,
                    start_time=t.start_time,
                    end_time=t.end_time
                )
                db.add(db_t)
                
            crops_dir = Path("artifacts/crops")
            crops_dir.mkdir(parents=True, exist_ok=True)
                
            for e_dict in embeddings:
                obs = e_dict["observation"]
                
                # Save crop to disk
                crop_path_str = ""
                if hasattr(obs, "crop_image") and obs.crop_image is not None:
                    crop_path = crops_dir / f"{obs.observation_id}.jpg"
                    cv2.imwrite(str(crop_path), obs.crop_image)
                    crop_path_str = str(crop_path)
                
                db_o = Observation(
                    id=obs.observation_id,
                    tracklet_id=obs.tracklet_id,
                    camera_id=obs.camera_id,
                    session_id=session_id,
                    source_video_id=vid.id,
                    frame_number=obs.frame_number,
                    timestamp=datetime.fromisoformat(obs.timestamp),
                    bounding_box=obs.bounding_box,
                    crop_path=crop_path_str,
                    selection_rule_version="v1"
                )
                db.add(db_o)
                
                db_e = Embedding(
                    observation_id=obs.observation_id,
                    model_name="osnet",
                    model_version=e_dict["model_version"],
                    preprocessing_version=e_dict["preprocessing_version"],
                    dimension=e_dict["dimension"],
                    normalized=True,
                    vector=e_dict["vector"]
                )
                db.add(db_e)
                
            db.commit()
            print(f"  Finished processing video {vid.id}")
            
    # 11-14. Global Association
    print("Running Global Association...")
    associator = GlobalAssociator(distance_threshold=0.3)
    associator.associate()
    print("Global Association complete.")
    
    print("Pipeline finished successfully.")

if __name__ == "__main__":
    run_pipeline()

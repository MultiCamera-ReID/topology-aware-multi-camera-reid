import sys
from pathlib import Path
import argparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import Video
from app.pipeline.ingestion import VideoIngestor
import json

def inspect_videos():
    Session = get_session_factory()
    
    with Session() as session:
        videos = session.query(Video).all()
        
        manifest = []
        for vid in videos:
            print(f"Inspecting video: {vid.file_path}")
            
            # Find associated session
            sess = vid.sessions[0] if vid.sessions else None
            session_id = sess.id if sess else vid.camera_id # Fallback for demo
            
            ingestor = VideoIngestor(
                video_id=vid.id,
                camera_id=vid.camera_id,
                session_id=session_id,
                file_path=vid.file_path,
                start_time=vid.start_time,
                target_fps=vid.fps
            )
            
            count = 0
            start_time = None
            end_time = None
            
            for frame in ingestor.ingest():
                if count == 0:
                    start_time = frame.timestamp
                end_time = frame.timestamp
                count += 1
                
            print(f"Total frames: {count}, duration: {end_time - start_time if start_time and end_time else 0}")
            manifest.append({
                "video_id": str(vid.id),
                "camera_id": str(vid.camera_id),
                "file_path": vid.file_path,
                "frame_count": count,
                "duration_seconds": (end_time - start_time).total_seconds() if start_time and end_time else 0
            })
            
        with open("artifacts/ingestion_manifest.json", "w") as f:
            json.dump(manifest, f, indent=4)
        print("Manifest written to artifacts/ingestion_manifest.json")

if __name__ == "__main__":
    import os
    os.makedirs("artifacts", exist_ok=True)
    inspect_videos()

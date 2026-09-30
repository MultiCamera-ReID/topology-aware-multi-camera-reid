import sys
from pathlib import Path
import json

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import Video
from app.pipeline.ingestion import VideoIngestor
from app.detection.detector import PersonDetector

def run_detection():
    Session = get_session_factory()
    detector = PersonDetector()
    
    output_dir = Path("artifacts/detections")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    with Session() as session:
        videos = session.query(Video).all()
        
        for vid in videos:
            print(f"Running detection on video: {vid.file_path}")
            
            sess = vid.sessions[0] if vid.sessions else None
            session_id = sess.id if sess else vid.camera_id
            
            ingestor = VideoIngestor(
                video_id=vid.id,
                camera_id=vid.camera_id,
                session_id=session_id,
                file_path=vid.file_path,
                start_time=vid.start_time,
                target_fps=vid.fps
            )
            
            all_detections = []
            
            for frame in ingestor.ingest():
                detections = detector.detect(frame)
                for det in detections:
                    all_detections.append({
                        "frame_number": det.frame_number,
                        "timestamp": det.timestamp.isoformat(),
                        "camera_id": str(det.camera_id),
                        "bounding_box": det.bounding_box,
                        "confidence": det.confidence,
                        "class_id": det.class_id
                    })
                if frame.frame_number % 50 == 0:
                    print(f"Processed frame {frame.frame_number}, found {len(detections)} persons")
            
            output_file = output_dir / f"{vid.id}.json"
            with open(output_file, "w") as f:
                json.dump(all_detections, f, indent=4)
            print(f"Detections saved to {output_file}")

if __name__ == "__main__":
    run_detection()

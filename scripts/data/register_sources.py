import yaml
import sys
import os
from pathlib import Path
from datetime import datetime

# Add the project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory, Base, get_engine
from app.storage.models import Camera, Video

def main():
    config_path = Path("configs/cameras.yaml")
    if not config_path.exists():
        print(f"Error: Configuration file not found at {config_path}")
        sys.exit(1)

    with open(config_path, "r") as f:
        config = yaml.safe_load(f)

    dataset_name = config.get("dataset", {}).get("name")
    dataset_split = config.get("dataset", {}).get("split")

    Session = get_session_factory()
    
    with Session() as session:
        # Register cameras
        for cam_data in config.get("cameras", []):
            cam_name = cam_data["camera_id"] # Use camera_id as name
            description = cam_data.get("description", "")
            
            existing_cam = session.query(Camera).filter_by(name=cam_name).first()
            if not existing_cam:
                print(f"Registering camera: {cam_name}")
                new_cam = Camera(name=cam_name, description=description)
                session.add(new_cam)
                session.commit()
            else:
                print(f"Camera already registered: {cam_name}")

        # Register videos for sessions
        for sess_data in config.get("sessions", []):
            start_time_str = sess_data["start_time"]
            start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
            
            for vid_data in sess_data.get("videos", []):
                cam_name = vid_data["camera_id"]
                file_path = vid_data["file_path"]
                fps = vid_data["fps"]
                width = vid_data["width"]
                height = vid_data["height"]
                
                cam = session.query(Camera).filter_by(name=cam_name).first()
                if not cam:
                    print(f"Error: Camera {cam_name} not found for video.")
                    continue
                
                existing_vid = session.query(Video).filter_by(file_path=file_path).first()
                if not existing_vid:
                    print(f"Registering video: {file_path}")
                    new_vid = Video(
                        camera_id=cam.id,
                        file_path=file_path,
                        start_time=start_time,
                        fps=fps,
                        width=width,
                        height=height,
                        dataset_name=dataset_name,
                        dataset_split=dataset_split
                    )
                    session.add(new_vid)
                    session.commit()
                else:
                    print(f"Video already registered: {file_path}")

if __name__ == "__main__":
    main()

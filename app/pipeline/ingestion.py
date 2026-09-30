import cv2
import uuid
from typing import Generator
from datetime import timedelta, datetime
import os
from pathlib import Path

from app.core.domain import Frame

class VideoIngestor:
    def __init__(self, video_id: uuid.UUID, camera_id: uuid.UUID, session_id: uuid.UUID, file_path: str, start_time: datetime, target_fps: float = None):
        self.video_id = video_id
        self.camera_id = camera_id
        self.session_id = session_id
        self.file_path = file_path
        self.start_time = start_time
        self.target_fps = target_fps
        
        # If file_path already starts with data/, and DATA_ROOT ends with data, handle overlap
        file_path_obj = Path(self.file_path)
        data_root_obj = Path(os.environ.get("DATA_ROOT", str(Path(__file__).resolve().parent.parent.parent)))
        
        # If it's already an absolute path, use it directly
        if file_path_obj.is_absolute():
            self.absolute_path = str(file_path_obj)
        else:
            # If both have 'data', avoid 'data/data/'
            if data_root_obj.name == 'data' and file_path_obj.parts[0] == 'data':
                self.absolute_path = str(data_root_obj.parent / file_path_obj)
            else:
                self.absolute_path = str(data_root_obj / file_path_obj)
        
        if not os.path.exists(self.absolute_path):
            raise FileNotFoundError(f"Video file not found at {self.absolute_path}")

    def ingest(self) -> Generator[Frame, None, None]:
        cap = cv2.VideoCapture(self.absolute_path)
        if not cap.isOpened():
            raise RuntimeError(f"Could not open video at {self.absolute_path}")

        source_fps = cap.get(cv2.CAP_PROP_FPS)
        fps = self.target_fps if self.target_fps else source_fps
        frame_time = timedelta(seconds=1.0 / fps) if fps > 0 else timedelta(seconds=0)
        
        frame_number = 0
        current_time = self.start_time

        while True:
            ret, image = cap.read()
            if not ret:
                break
            
            yield Frame(
                video_id=self.video_id,
                camera_id=self.camera_id,
                session_id=self.session_id,
                frame_number=frame_number,
                timestamp=current_time,
                image=image,
                timestamp_source="derived_from_fps"
            )
            
            frame_number += 1
            current_time += frame_time

        cap.release()

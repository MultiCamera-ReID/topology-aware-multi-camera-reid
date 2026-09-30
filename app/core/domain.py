from dataclasses import dataclass
import uuid
from datetime import datetime
from typing import Any

@dataclass
class Frame:
    video_id: uuid.UUID
    camera_id: uuid.UUID
    session_id: uuid.UUID
    frame_number: int
    timestamp: datetime
    image: Any # numpy array
    timestamp_source: str

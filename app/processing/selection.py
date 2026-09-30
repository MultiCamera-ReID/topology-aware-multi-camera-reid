import uuid
from typing import List
from dataclasses import dataclass
import numpy as np
import cv2
import os

from app.core.domain import Frame
from app.tracking.tracker import LocalTracklet, TrackletObservation

@dataclass
class Observation:
    observation_id: uuid.UUID
    tracklet_id: uuid.UUID
    camera_id: uuid.UUID
    frame_number: int
    timestamp: str
    bounding_box: tuple[float, float, float, float]
    crop_image: np.ndarray

class QualitySelector:
    def __init__(self, min_track_length: int = 5, max_samples: int = 5, min_size: tuple[int, int] = (64, 128)):
        self.min_track_length = min_track_length
        self.max_samples = max_samples
        self.min_width, self.min_height = min_size

    def select(self, tracklet: LocalTracklet, frames: dict[int, Frame]) -> List[Observation]:
        """
        Select best observations from a tracklet.
        frames is a dict mapping frame_number to Frame object.
        """
        if tracklet.end_frame - tracklet.start_frame + 1 < self.min_track_length:
            return []
            
        valid_observations = []
        for obs in tracklet.observations:
            x1, y1, x2, y2 = obs.bounding_box
            w = x2 - x1
            h = y2 - y1
            
            if w >= self.min_width and h >= self.min_height:
                valid_observations.append(obs)
                
        # Sort by confidence and take top max_samples
        valid_observations.sort(key=lambda x: x.confidence, reverse=True)
        selected_obs = valid_observations[:self.max_samples]
        
        # Sort back by time
        selected_obs.sort(key=lambda x: x.frame_number)
        
        observations = []
        for obs in selected_obs:
            frame_obj = frames.get(obs.frame_number)
            if not frame_obj:
                continue
                
            x1, y1, x2, y2 = obs.bounding_box
            # Ensure within bounds
            img_h, img_w = frame_obj.image.shape[:2]
            x1, y1 = max(0, int(x1)), max(0, int(y1))
            x2, y2 = min(img_w, int(x2)), min(img_h, int(y2))
            
            if x2 <= x1 or y2 <= y1:
                continue
                
            crop = frame_obj.image[y1:y2, x1:x2]
            
            observations.append(Observation(
                observation_id=uuid.uuid4(),
                tracklet_id=tracklet.tracklet_id,
                camera_id=tracklet.camera_id,
                frame_number=obs.frame_number,
                timestamp=obs.timestamp.isoformat(),
                bounding_box=(float(x1), float(y1), float(x2), float(y2)),
                crop_image=crop
            ))
            
        return observations

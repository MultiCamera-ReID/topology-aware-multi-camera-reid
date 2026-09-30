from typing import List, Dict
import uuid
import numpy as np
import torch
from dataclasses import dataclass
from datetime import datetime
from ultralytics.engine.results import Results, Boxes
from ultralytics.trackers.byte_tracker import BYTETracker
from types import SimpleNamespace

from app.core.domain import Detection

@dataclass
class TrackletObservation:
    frame_number: int
    timestamp: datetime
    bounding_box: tuple[float, float, float, float]
    confidence: float

@dataclass
class LocalTracklet:
    tracklet_id: uuid.UUID
    camera_id: uuid.UUID
    local_track_id: int
    start_frame: int
    end_frame: int
    start_time: datetime
    end_time: datetime
    observations: List[TrackletObservation]

class CameraTracker:
    def __init__(self, camera_id: uuid.UUID, img_size: tuple[int, int] = (640, 640)):
        self.camera_id = camera_id
        
        args = SimpleNamespace(
            tracker_type="bytetrack",
            track_high_thresh=0.25,
            track_low_thresh=0.1,
            new_track_thresh=0.25,
            track_buffer=30,
            match_thresh=0.8,
            fuse_score=True,
            imgsz=list(img_size)
        )
        self.tracker = BYTETracker(args)
        self.active_tracks: Dict[int, LocalTracklet] = {}
        self.completed_tracks: List[LocalTracklet] = []

    def update(self, detections: List[Detection], img_size: tuple[int, int] = (640, 640)) -> None:
        if not detections:
            return
            
        # Create a mock Results object for ByteTracker
        # ByteTracker expects results.boxes with conf, cls, and xyxy (in torch tensors)
        boxes_list = []
        for det in detections:
            x1, y1, x2, y2 = det.bounding_box
            boxes_list.append([x1, y1, x2, y2, det.confidence, det.class_id])
            
        if not boxes_list:
            return
            
        boxes_tensor = torch.tensor(boxes_list)
        boxes_obj = Boxes(boxes_tensor, img_size)
        
        orig_img = np.zeros((img_size[1], img_size[0], 3), dtype=np.uint8)
        
        # Call the tracker. ByteTracker in Ultralytics expects a Boxes object or det tensor.
        # Wait, if _split_detections does results.conf, and Boxes object has .conf attribute.
        tracked_objects = self.tracker.update(boxes_obj, img=orig_img)
        
        frame_number = detections[0].frame_number
        timestamp = detections[0].timestamp
        
        # tracked_objects is a numpy array [x1, y1, x2, y2, id, conf, cls, track_id]
        if len(tracked_objects) == 0:
            return
            
        for t in tracked_objects:
            x1, y1, x2, y2 = t[0:4]
            track_id = int(t[4])
            
            obs = TrackletObservation(
                frame_number=frame_number,
                timestamp=timestamp,
                bounding_box=(float(x1), float(y1), float(x2), float(y2)),
                confidence=float(t[5]) if len(t) > 5 else 1.0
            )
            
            if track_id not in self.active_tracks:
                self.active_tracks[track_id] = LocalTracklet(
                    tracklet_id=uuid.uuid4(),
                    camera_id=self.camera_id,
                    local_track_id=track_id,
                    start_frame=frame_number,
                    end_frame=frame_number,
                    start_time=timestamp,
                    end_time=timestamp,
                    observations=[obs]
                )
            else:
                track = self.active_tracks[track_id]
                track.end_frame = frame_number
                track.end_time = timestamp
                track.observations.append(obs)
                
    def get_all_tracklets(self) -> List[LocalTracklet]:
        return self.completed_tracks + list(self.active_tracks.values())

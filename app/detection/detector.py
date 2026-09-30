import os
import yaml
from pathlib import Path
from ultralytics import YOLO
from typing import List

from app.core.domain import Frame, Detection

class PersonDetector:
    def __init__(self, config_path: str = "configs/models.yaml"):
        config_path_obj = Path(config_path)
        if not config_path_obj.is_absolute():
            project_root = Path(__file__).resolve().parent.parent.parent
            config_path_obj = project_root / config_path
            
        with open(config_path_obj, "r") as f:
            config = yaml.safe_load(f)
            
        det_config = config.get("detector", {})
        weights_path = det_config.get("weights_path", "yolov8n.pt")
        
        weights_path_obj = Path(weights_path)
        if not weights_path_obj.is_absolute():
            project_root = Path(__file__).resolve().parent.parent.parent
            weights_path_obj = project_root / weights_path
            
        if not weights_path_obj.exists():
            print(f"Downloading YOLO weights to {weights_path_obj}")
            weights_path_obj.parent.mkdir(parents=True, exist_ok=True)
            self.model = YOLO("yolov8n.pt") # This downloads to current dir, then we can move it
            self.model.save(str(weights_path_obj))
        else:
            self.model = YOLO(str(weights_path_obj))
            
        self.person_class_id = det_config.get("person_class_id", 0)
        self.conf_threshold = det_config.get("confidence_threshold", 0.5)
        self.iou_threshold = det_config.get("iou_threshold", 0.45)
        self.image_size = det_config.get("image_size", 640)
        self.device = det_config.get("device", "cpu")

    def detect(self, frame: Frame) -> List[Detection]:
        results = self.model(
            frame.image,
            classes=[self.person_class_id],
            conf=self.conf_threshold,
            iou=self.iou_threshold,
            imgsz=self.image_size,
            device=self.device,
            verbose=False
        )
        
        detections = []
        for result in results:
            boxes = result.boxes
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = box.conf[0].item()
                cls = int(box.cls[0].item())
                
                detections.append(Detection(
                    frame_number=frame.frame_number,
                    timestamp=frame.timestamp,
                    camera_id=frame.camera_id,
                    bounding_box=(x1, y1, x2, y2),
                    confidence=conf,
                    class_id=cls
                ))
                
        return detections

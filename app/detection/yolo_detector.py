import cv2
import numpy as np
from ultralytics import YOLO

class YoloDetector:
    def __init__(self, model_path="yolov8n.pt", conf_threshold=0.5):
        """
        Initializes the YOLOv8 detector.
        Args:
            model_path (str): Path to the YOLOv8 weights (e.g., yolov8n.pt).
                              If the file does not exist, ultralytics will download it automatically.
            conf_threshold (float): Confidence threshold for detections.
        """
        # Load the YOLOv8 model. It automatically downloads the weights if 'yolov8n.pt' is passed.
        self.model = YOLO(model_path)
        self.conf_threshold = conf_threshold
        # Class 0 in COCO is 'person'
        self.person_class_id = 0

    def detect(self, frame):
        """
        Detects people in the given frame.
        Args:
            frame (np.ndarray): The BGR image frame (e.g., from cv2.VideoCapture).
        Returns:
            list of dicts: A list where each dict contains:
                - 'bbox': [x1, y1, x2, y2]
                - 'conf': confidence score
                - 'class_id': should always be 0 (person)
        """
        # Run inference on the frame
        # verbose=False prevents it from printing to console every single frame
        results = self.model(frame, verbose=False)
        
        detections = []
        
        for result in results:
            boxes = result.boxes
            for box in boxes:
                # box.cls is a tensor, get the integer value
                class_id = int(box.cls[0].item())
                conf = box.conf[0].item()
                
                # We only care about people (class 0) above our confidence threshold
                if class_id == self.person_class_id and conf >= self.conf_threshold:
                    # box.xyxy[0] is [x1, y1, x2, y2]
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    
                    detections.append({
                        'bbox': [int(x1), int(y1), int(x2), int(y2)],
                        'conf': conf,
                        'class_id': class_id
                    })
                    
        return detections

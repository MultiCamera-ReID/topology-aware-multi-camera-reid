import cv2
import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.detection.yolo_detector import YoloDetector

def test_detector_on_video(video_path):
    print(f"Loading video: {video_path}")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video {video_path}")
        return

    print("Initializing YOLOv8 Detector...")
    detector = YoloDetector(model_path="yolov8n.pt", conf_threshold=0.5)

    frame_count = 0
    total_detections = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_count += 1
        
        # Run detection
        detections = detector.detect(frame)
        total_detections += len(detections)
        
        if frame_count % 30 == 0:
            print(f"Processed {frame_count} frames. Found {len(detections)} people in current frame.")
            
    cap.release()
    print(f"Finished processing {frame_count} frames.")
    print(f"Total person detections across all frames: {total_detections}")

if __name__ == "__main__":
    video_file = os.path.join("data", "raw", "projectdemo1", "session_001", "cam1.mp4")
    if os.path.exists(video_file):
        test_detector_on_video(video_file)
    else:
        print(f"Could not find {video_file}. Are you running from the project root?")

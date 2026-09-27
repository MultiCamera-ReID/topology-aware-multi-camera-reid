import cv2
import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.detection.yolo_detector import YoloDetector
from app.tracking.byte_tracker import ByteTrackerAdapter

def test_tracker_on_video(video_path):
    print(f"Loading video: {video_path}")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video {video_path}")
        return

    print("Initializing YOLOv8 Detector and ByteTrack...")
    detector = YoloDetector(model_path="yolov8n.pt", conf_threshold=0.5)
    tracker = ByteTrackerAdapter(track_thresh=0.5)

    frame_count = 0
    unique_tracks = set()

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_count += 1
        
        # 1. Detection
        detections = detector.detect(frame)
        
        # 2. Tracking
        active_tracks = tracker.update(detections, frame)
        
        for t in active_tracks:
            unique_tracks.add(t['track_id'])
        
        if frame_count % 30 == 0:
            print(f"Processed {frame_count} frames. Currently tracking {len(active_tracks)} people.")
            
    cap.release()
    print(f"Finished processing {frame_count} frames.")
    print(f"Total unique people tracked across entire video: {len(unique_tracks)}")
    print(f"Their IDs: {sorted(list(unique_tracks))}")

if __name__ == "__main__":
    video_file = os.path.join("data", "raw", "projectdemo1", "session_001", "cam1.mp4")
    if os.path.exists(video_file):
        test_tracker_on_video(video_file)
    else:
        print(f"Could not find {video_file}. Are you running from the project root?")

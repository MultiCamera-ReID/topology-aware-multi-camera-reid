import cv2
import sys
import os
import numpy as np

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.detection.yolo_detector import YoloDetector
from app.tracking.byte_tracker import ByteTrackerAdapter
from app.reid.osnet_extractor import OSNetExtractor
from app.matching.matcher import ReIDMatcher

def process_video_for_reid(video_path, detector, extractor, max_frames=100):
    print(f"Processing {os.path.basename(video_path)}...")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open {video_path}")
        return {}

    tracker = ByteTrackerAdapter(track_thresh=0.5)
    frame_count = 0
    tracklet_embeddings = {}

    while True:
        ret, frame = cap.read()
        if not ret or frame_count >= max_frames:
            break
        
        frame_count += 1
        
        # Detect & Track
        detections = detector.detect(frame)
        active_tracks = tracker.update(detections, frame)
        
        # Crop & Extract
        crops, track_ids = [], []
        for t in active_tracks:
            x1, y1, x2, y2 = t['bbox']
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
            
            if x2 > x1 and y2 > y1:
                crops.append(frame[y1:y2, x1:x2])
                track_ids.append(t['track_id'])
                
        if crops:
            features = extractor.extract(crops)
            for track_id, feature in zip(track_ids, features):
                if track_id not in tracklet_embeddings:
                    tracklet_embeddings[track_id] = []
                tracklet_embeddings[track_id].append(feature)
                
    cap.release()
    
    # Aggregate
    final_gallery = {}
    for track_id, embeddings_list in tracklet_embeddings.items():
        avg_embedding = np.mean(embeddings_list, axis=0)
        avg_embedding = avg_embedding / np.linalg.norm(avg_embedding)
        final_gallery[track_id] = avg_embedding
        
    print(f"Finished {os.path.basename(video_path)}: Found {len(final_gallery)} unique tracklets.")
    return final_gallery

def test_cross_camera_matching():
    cam1_file = os.path.join("data", "raw", "projectdemo1", "session_001", "cam1.mp4")
    cam2_file = os.path.join("data", "raw", "projectdemo1", "session_001", "cam2.mp4")
    
    if not os.path.exists(cam1_file) or not os.path.exists(cam2_file):
        print("Missing cam1.mp4 or cam2.mp4 in data/raw/projectdemo1/session_001/")
        return

    # Initialize shared models
    print("Loading models (YOLO and ResNet50)...")
    detector = YoloDetector(model_path="yolov8n.pt", conf_threshold=0.5)
    extractor = OSNetExtractor(model_name='osnet_x1_0', device='cpu')
    matcher = ReIDMatcher(threshold=0.6) # Require 60% similarity

    # Extract galleries
    cam1_gallery = process_video_for_reid(cam1_file, detector, extractor, max_frames=150)
    cam2_gallery = process_video_for_reid(cam2_file, detector, extractor, max_frames=150)

    # Match!
    print("\n--- Cross-Camera Matching Results ---")
    print("Matching people from Cam1 against people in Cam2...\n")
    results = matcher.match(cam1_gallery, cam2_gallery, top_k=2)
    
    for cam1_id, matches in results.items():
        if not matches:
            print(f"Cam1 Person [{cam1_id}]: No matches found above threshold.")
        else:
            match_str = ", ".join([f"Cam2 Person [{m['match_id']}] (Conf: {m['score']:.2f})" for m in matches])
            print(f"Cam1 Person [{cam1_id}]: Best match -> {match_str}")

if __name__ == "__main__":
    test_cross_camera_matching()

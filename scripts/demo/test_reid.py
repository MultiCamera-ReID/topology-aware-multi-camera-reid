import cv2
import sys
import os
import numpy as np

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.detection.yolo_detector import YoloDetector
from app.tracking.byte_tracker import ByteTrackerAdapter
from app.reid.osnet_extractor import OSNetExtractor

def test_reid_on_video(video_path):
    print(f"Loading video: {video_path}")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video {video_path}")
        return

    print("Initializing YOLOv8 Detector, ByteTrack, and OSNet...")
    detector = YoloDetector(model_path="yolov8n.pt", conf_threshold=0.5)
    tracker = ByteTrackerAdapter(track_thresh=0.5)
    
    # Force OSNet to use CPU for this demo to avoid CUDA memory issues
    extractor = OSNetExtractor(model_name='osnet_x1_0', device='cpu')

    frame_count = 0
    # Store the tracklet embeddings: {track_id: [embedding1, embedding2, ...]}
    tracklet_embeddings = {}

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_count += 1
        if frame_count > 100:  # Just process 100 frames for a quick test
            break
            
        # 1. Detection
        detections = detector.detect(frame)
        
        # 2. Tracking
        active_tracks = tracker.update(detections, frame)
        
        # 3. Crop & Extract Features
        crops = []
        track_ids = []
        
        for t in active_tracks:
            x1, y1, x2, y2 = t['bbox']
            # Make sure coordinates are within frame bounds
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
            
            # Avoid empty crops
            if x2 > x1 and y2 > y1:
                crop = frame[y1:y2, x1:x2]
                crops.append(crop)
                track_ids.append(t['track_id'])
                
        if crops:
            # Extract features for all crops in the current frame at once
            features = extractor.extract(crops)
            
            for track_id, feature in zip(track_ids, features):
                if track_id not in tracklet_embeddings:
                    tracklet_embeddings[track_id] = []
                tracklet_embeddings[track_id].append(feature)
                
        if frame_count % 30 == 0:
            print(f"Processed {frame_count} frames. Extracted features for {len(crops)} crops in this frame.")
            
    cap.release()
    print(f"Finished processing {frame_count} frames.")
    
    # 4. Tracklet Aggregation
    print("\n--- Tracklet Feature Aggregation ---")
    final_gallery = {}
    for track_id, embeddings_list in tracklet_embeddings.items():
        # Average the embeddings across time for this track
        avg_embedding = np.mean(embeddings_list, axis=0)
        # Re-normalize after averaging
        avg_embedding = avg_embedding / np.linalg.norm(avg_embedding)
        final_gallery[track_id] = avg_embedding
        print(f"Track ID {track_id} -> Aggregated from {len(embeddings_list)} frames. Vector shape: {avg_embedding.shape}")

if __name__ == "__main__":
    video_file = os.path.join("data", "raw", "projectdemo1", "session_001", "cam1.mp4")
    if os.path.exists(video_file):
        test_reid_on_video(video_file)
    else:
        print(f"Could not find {video_file}. Are you running from the project root?")

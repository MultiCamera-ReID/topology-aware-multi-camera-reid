import cv2
import sys
import os
import json
import numpy as np

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.detection.yolo_detector import YoloDetector
from app.tracking.byte_tracker import ByteTrackerAdapter
from app.reid.osnet_extractor import OSNetExtractor
from app.matching.matcher import ReIDMatcher

def process_video_for_reid(video_path, detector, extractor, max_frames=200):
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
        
        detections = detector.detect(frame)
        active_tracks = tracker.update(detections, frame)
        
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
    
    final_gallery = {}
    for track_id, embeddings_list in tracklet_embeddings.items():
        avg_embedding = np.mean(embeddings_list, axis=0)
        avg_embedding = avg_embedding / np.linalg.norm(avg_embedding)
        final_gallery[track_id] = avg_embedding.tolist()  # Convert to list for JSON serialization
        
    print(f"Finished {os.path.basename(video_path)}: Found {len(final_gallery)} unique tracklets.")
    return final_gallery

def run_pipeline():
    cam1_file = os.path.join("data", "raw", "projectdemo1", "session_001", "cam1.mp4")
    cam2_file = os.path.join("data", "raw", "projectdemo1", "session_001", "cam2.mp4")
    output_dir = os.path.join("data", "processed")
    os.makedirs(output_dir, exist_ok=True)
    output_file = os.path.join(output_dir, "demo1_results.json")
    
    if not os.path.exists(cam1_file) or not os.path.exists(cam2_file):
        print(f"Missing videos in data/raw/projectdemo1/session_001/")
        return

    print("--- Starting Pipeline ---")
    detector = YoloDetector(model_path="yolov8n.pt", conf_threshold=0.5)
    extractor = OSNetExtractor(model_name='osnet_x1_0', device='cpu')
    matcher = ReIDMatcher(threshold=0.6)

    # We extract dictionaries of track_id -> List[float]
    cam1_gallery = process_video_for_reid(cam1_file, detector, extractor, max_frames=300)
    cam2_gallery = process_video_for_reid(cam2_file, detector, extractor, max_frames=300)

    # Convert lists back to numpy for matching
    cam1_numpy = {k: np.array(v) for k, v in cam1_gallery.items()}
    cam2_numpy = {k: np.array(v) for k, v in cam2_gallery.items()}

    print("\n--- Cross-Camera Matching ---")
    results = matcher.match(cam1_numpy, cam2_numpy, top_k=3)
    
    # Format the results for the UI
    output_data = {
        "cam1_people_count": len(cam1_gallery),
        "cam2_people_count": len(cam2_gallery),
        "matches": []
    }

    for cam1_id, matches in results.items():
        if matches:
            best_match = matches[0]
            output_data["matches"].append({
                "cam1_id": cam1_id,
                "cam2_id": best_match["match_id"],
                "confidence": best_match["score"]
            })
            
    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=4)
        
    print(f"\nPipeline complete! Results saved to {output_file}")
    print(f"Found {len(output_data['matches'])} valid cross-camera matches.")

if __name__ == "__main__":
    run_pipeline()

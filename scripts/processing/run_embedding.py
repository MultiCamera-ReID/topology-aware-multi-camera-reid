import sys
from pathlib import Path
import json
import cv2
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.reid.extractor import OSNetExtractor
from app.processing.selection import Observation

def run_embeddings():
    Session = get_session_factory()
    manifest_file = Path("artifacts/observations_manifest.json")
    if not manifest_file.exists():
        print("No observations manifest found.")
        return
        
    with open(manifest_file, "r") as f:
        observations_data = json.load(f)
        
    if not observations_data:
        print("No observations to process.")
        return
        
    extractor = OSNetExtractor()
    embeddings_output = []
    
    for i, od in enumerate(observations_data):
        crop_path = od["crop_path"]
        if not Path(crop_path).exists():
            print(f"Warning: crop image {crop_path} not found.")
            continue
            
        crop_img = cv2.imread(crop_path)
        if crop_img is None:
            print(f"Warning: could not read {crop_path}")
            continue
            
        obs = Observation(
            observation_id=uuid.UUID(od["observation_id"]),
            tracklet_id=uuid.UUID(od["tracklet_id"]),
            camera_id=uuid.UUID(od["camera_id"]),
            frame_number=od["frame_number"],
            timestamp=od["timestamp"],
            bounding_box=tuple(od["bounding_box"]),
            crop_image=crop_img
        )
        
        feature = extractor.extract(obs)
        
        embeddings_output.append({
            "observation_id": str(obs.observation_id),
            "model_version": extractor.model_version,
            "preprocessing_version": extractor.preprocessing_version,
            "dimension": extractor.embedding_dimension,
            "normalized": True,
            "vector": feature.tolist()
        })
        
        if (i + 1) % 10 == 0:
            print(f"Processed {i + 1}/{len(observations_data)} embeddings")
            
    out_file = Path("artifacts/embeddings_manifest.json")
    with open(out_file, "w") as f:
        json.dump(embeddings_output, f)
    print(f"Saved {len(embeddings_output)} embeddings to {out_file}")

if __name__ == "__main__":
    run_embeddings()

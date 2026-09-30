import sys
from pathlib import Path
import json

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import Tracklet, Observation, Embedding, CrossCameraMatch, GlobalIdentity

def evaluate():
    Session = get_session_factory()
    with Session() as db:
        num_tracklets = db.query(Tracklet).count()
        num_observations = db.query(Observation).count()
        num_embeddings = db.query(Embedding).count()
        num_matches = db.query(CrossCameraMatch).count()
        num_identities = db.query(GlobalIdentity).count()
        
        report = {
            "track_and_tracklet_count": num_tracklets,
            "observation_count": num_observations,
            "embedding_count": num_embeddings,
            "cross_camera_matches": num_matches,
            "unique_identities": num_identities
        }
        
        print("Evaluation Report:")
        for k, v in report.items():
            print(f"  {k}: {v}")
            
        out_dir = Path("artifacts/evaluation")
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / "demo_v1_results.json"
        
        with open(out_file, "w") as f:
            json.dump(report, f, indent=4)
        print(f"Saved evaluation report to {out_file}")

if __name__ == "__main__":
    evaluate()

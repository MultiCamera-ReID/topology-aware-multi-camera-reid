import sys
from pathlib import Path
import json
import uuid
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import Video, ProcessingSession, Tracklet, Observation, Embedding
from app.matching.associator import GlobalAssociator

def load_data_into_db():
    Session = get_session_factory()
    with Session() as session:
        # Create session if needed
        if session.query(ProcessingSession).count() == 0:
            for vid in session.query(Video).all():
                sess = ProcessingSession(
                    video_id=vid.id,
                    run_manifest={"version": "v1"}
                )
                session.add(sess)
            session.commit()
            
        vid_to_sess = {sess.video_id: sess.id for sess in session.query(ProcessingSession).all()}
            
        # Load tracklets
        if session.query(Tracklet).count() == 0:
            tracks_dir = Path("artifacts/tracks")
            for f in tracks_dir.glob("*.json"):
                vid_id = uuid.UUID(f.stem)
                sess_id = vid_to_sess.get(vid_id)
                with open(f, "r") as json_f:
                    data = json.load(json_f)
                    for td in data:
                        t = Tracklet(
                            id=uuid.UUID(td["tracklet_id"]),
                            session_id=sess_id,
                            camera_id=uuid.UUID(td["camera_id"]),
                            local_track_id=td["local_track_id"],
                            start_frame=td["start_frame"],
                            end_frame=td["end_frame"],
                            start_time=datetime.fromisoformat(td["start_time"]),
                            end_time=datetime.fromisoformat(td["end_time"])
                        )
                        session.add(t)
            session.commit()
            
        # Load observations
        if session.query(Observation).count() == 0:
            with open("artifacts/observations_manifest.json", "r") as f:
                data = json.load(f)
                for od in data:
                    vid_id = uuid.UUID(od["video_id"])
                    sess_id = vid_to_sess.get(vid_id)
                    o = Observation(
                        id=uuid.UUID(od["observation_id"]),
                        tracklet_id=uuid.UUID(od["tracklet_id"]),
                        camera_id=uuid.UUID(od["camera_id"]),
                        session_id=sess_id,
                        source_video_id=vid_id,
                        frame_number=od["frame_number"],
                        timestamp=datetime.fromisoformat(od["timestamp"]),
                        bounding_box=od["bounding_box"],
                        crop_path=od["crop_path"],
                        selection_rule_version="v1"
                    )
                    session.add(o)
            session.commit()
            
        # Load embeddings
        if session.query(Embedding).count() == 0:
            with open("artifacts/embeddings_manifest.json", "r") as f:
                data = json.load(f)
                for ed in data:
                    e = Embedding(
                        observation_id=uuid.UUID(ed["observation_id"]),
                        model_name="osnet",
                        model_version=ed["model_version"],
                        preprocessing_version=ed["preprocessing_version"],
                        dimension=ed["dimension"],
                        normalized=ed["normalized"],
                        vector=ed["vector"]
                    )
                    session.add(e)
            session.commit()

def run_association():
    load_data_into_db()
    print("Data loaded into database successfully.")
    
    associator = GlobalAssociator(distance_threshold=0.3)
    associator.associate()
    print("Global association completed.")

if __name__ == "__main__":
    run_association()

from fastapi import APIRouter, Depends
from typing import List, Any
import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from app.storage.database import get_session_factory
from app.storage.models import Tracklet, Observation, Embedding, Video, ProcessingSession

router = APIRouter(prefix="/ingestion", tags=["ingestion"])

class TrackletCreate(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    camera_id: uuid.UUID
    local_track_id: int
    start_frame: int
    end_frame: int
    start_time: datetime
    end_time: datetime
    
class ObservationCreate(BaseModel):
    id: uuid.UUID
    tracklet_id: uuid.UUID
    camera_id: uuid.UUID
    session_id: uuid.UUID
    source_video_id: uuid.UUID
    frame_number: int
    timestamp: datetime
    bounding_box: Any
    crop_path: str
    selection_rule_version: str

class EmbeddingCreate(BaseModel):
    observation_id: uuid.UUID
    model_name: str
    model_version: str
    preprocessing_version: str
    dimension: int
    normalized: bool
    vector: List[float]

def get_db():
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/tracklets")
def create_tracklet(tracklet: TrackletCreate, db = Depends(get_db)):
    db_tracklet = Tracklet(**tracklet.model_dump())
    db.add(db_tracklet)
    db.commit()
    return {"status": "ok"}

@router.post("/observations")
def create_observation(obs: ObservationCreate, db = Depends(get_db)):
    db_obs = Observation(**obs.model_dump())
    db.add(db_obs)
    db.commit()
    return {"status": "ok"}

@router.post("/embeddings")
def create_embedding(emb: EmbeddingCreate, db = Depends(get_db)):
    db_emb = Embedding(**emb.model_dump())
    db.add(db_emb)
    db.commit()
    return {"status": "ok"}

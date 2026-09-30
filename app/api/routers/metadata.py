from fastapi import APIRouter, Depends
from typing import List
import uuid
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.storage.database import get_session_factory
from app.storage.models import Camera, Video, ProcessingSession

router = APIRouter(prefix="/metadata", tags=["metadata"])

def get_db():
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class CameraResponse(BaseModel):
    id: uuid.UUID
    name: str

@router.get("/cameras", response_model=List[CameraResponse])
def get_cameras(db: Session = Depends(get_db)):
    return db.query(Camera).all()

class VideoResponse(BaseModel):
    id: uuid.UUID
    camera_id: uuid.UUID
    file_path: str

@router.get("/videos", response_model=List[VideoResponse])
def get_videos(db: Session = Depends(get_db)):
    return db.query(Video).all()

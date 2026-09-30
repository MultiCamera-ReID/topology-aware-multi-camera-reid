from fastapi import APIRouter, Depends
from typing import List
import uuid
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.storage.database import get_session_factory
from app.storage.models import Embedding, Observation

router = APIRouter(prefix="/search", tags=["search"])

class VectorSearchRequest(BaseModel):
    query_vector: List[float]
    top_k: int = 5
    threshold: float = 0.5
    exclude_camera_id: uuid.UUID = None

class SearchResult(BaseModel):
    observation_id: uuid.UUID
    similarity: float

def get_db():
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/", response_model=List[SearchResult])
def search_vector(req: VectorSearchRequest, db: Session = Depends(get_db)):
    # pgvector provides <=> for cosine distance
    query_tensor = req.query_vector
    
    query = db.query(Embedding, Embedding.vector.cosine_distance(query_tensor).label("distance"))
    
    if req.exclude_camera_id:
        query = query.join(Observation).filter(Observation.camera_id != req.exclude_camera_id)
        
    query = query.filter(Embedding.vector.cosine_distance(query_tensor) < req.threshold)
    query = query.order_by("distance").limit(req.top_k)
    
    results = query.all()
    
    output = []
    for emb, dist in results:
        output.append(SearchResult(
            observation_id=emb.observation_id,
            similarity=1.0 - dist
        ))
        
    return output

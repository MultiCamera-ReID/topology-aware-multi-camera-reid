import uuid
from typing import List
from datetime import timedelta

from app.storage.database import get_session_factory
from app.storage.models import Tracklet, Observation, Embedding, CrossCameraMatch, GlobalIdentity, IdentityLink

class GlobalAssociator:
    def __init__(self, distance_threshold: float = 0.3, max_time_gap_seconds: int = 300):
        self.distance_threshold = distance_threshold
        self.max_time_gap = timedelta(seconds=max_time_gap_seconds)
        self.Session = get_session_factory()

    def associate(self):
        """
        Since pgvector allows SQL level similarity search, we can:
        1. Iterate through tracklets.
        2. Take the average embedding for a tracklet, or just match individual observations and aggregate.
        3. For simplicity, match all observations of tracklet A against observations of tracklet B.
           If the average distance < threshold, they match.
        """
        with self.Session() as session:
            # We assume embeddings are already populated in DB (which run_association.py will do)
            tracklets = session.query(Tracklet).all()
            
            # Simple global identity mapping: tracklet_id -> global_identity_id
            identity_map = {}
            
            for t1 in tracklets:
                if t1.id not in identity_map:
                    # Create new global identity
                    new_gid = GlobalIdentity()
                    session.add(new_gid)
                    session.flush() # Get ID
                    identity_map[t1.id] = new_gid.id
                
                gid = identity_map[t1.id]
                
                # Link all observations of t1 to this gid
                for obs in t1.observations:
                    link = IdentityLink(
                        global_identity_id=gid,
                        observation_id=obs.id,
                        confidence=1.0,
                        timestamp=obs.timestamp
                    )
                    session.add(link)
                
                # Find matching tracklets from other cameras
                t1_obs_ids = [obs.id for obs in t1.observations]
                t1_embeddings = session.query(Embedding).filter(Embedding.observation_id.in_(t1_obs_ids)).all()
                if not t1_embeddings:
                    continue
                    
                # We will compare t1 against all other tracklets
                for t2 in tracklets:
                    if t1.id == t2.id or t1.camera_id == t2.camera_id:
                        continue
                        
                    # Check temporal filter
                    # They must overlap or occur within max_time_gap
                    time_gap1 = t1.start_time - t2.end_time
                    time_gap2 = t2.start_time - t1.end_time
                    if time_gap1 > self.max_time_gap or time_gap2 > self.max_time_gap:
                        continue
                        
                    t2_obs_ids = [obs.id for obs in t2.observations]
                    t2_embeddings = session.query(Embedding).filter(Embedding.observation_id.in_(t2_obs_ids)).all()
                    
                    if not t2_embeddings:
                        continue
                        
                    # Calculate pairwise distances
                    # Since this is a simple script, we do it in Python, though pgvector could do it in SQL
                    # Actually pgvector should be used. 
                    # For now, let's just do cosine distance in Python.
                    # Or use SQL: session.query(Embedding).filter(Embedding.vector.cosine_distance(t1_emb.vector) < threshold)
                    # We will mock it here using SQL via SQLAlchemy
                    
                    match_found = False
                    total_dist = 0.0
                    pairs = 0
                    
                    for e1 in t1_embeddings:
                        # Find closest embedding in t2_obs_ids
                        closest = session.query(Embedding, Embedding.vector.cosine_distance(e1.vector).label("distance"))\
                            .filter(Embedding.observation_id.in_(t2_obs_ids))\
                            .order_by("distance")\
                            .first()
                            
                        if closest and closest.distance < self.distance_threshold:
                            total_dist += closest.distance
                            pairs += 1
                            match = CrossCameraMatch(
                                query_observation_id=e1.observation_id,
                                match_observation_id=closest.Embedding.observation_id,
                                similarity_score=1.0 - closest.distance,
                                decision="MATCH",
                                threshold_version="v1",
                                camera_filter_result=True,
                                time_filter_result=True
                            )
                            session.add(match)
                            
                    if pairs > 0 and total_dist / pairs < self.distance_threshold:
                        # Match found! Assign t2 to the same global identity
                        identity_map[t2.id] = gid
                        
            session.commit()

import streamlit as st
import pandas as pd
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import GlobalIdentity, IdentityLink, Observation, Tracklet, Camera

st.set_page_config(page_title="Multi-Camera ReID Demo", layout="wide")

st.title("Topology-Aware Multi-Camera ReID")
st.caption("Proof of Concept: Tracking & Cross-Camera Association")

@st.cache_resource
def get_db():
    SessionLocal = get_session_factory()
    return SessionLocal()

db = get_db()

# Load data
identities = db.query(GlobalIdentity).all()

st.sidebar.header("Global Identities")
identity_ids = [str(i.id) for i in identities]

if not identity_ids:
    st.warning("No identities found in the database. Run the pipeline first.")
else:
    selected_id = st.sidebar.selectbox("Select Identity", identity_ids)
    
    st.header(f"Identity: {selected_id}")
    
    # Get all observations for this identity
    links = db.query(IdentityLink).filter(IdentityLink.global_identity_id == selected_id).all()
    
    if not links:
        st.write("No observations linked to this identity.")
    else:
        obs_ids = [link.observation_id for link in links]
        observations = db.query(Observation).filter(Observation.id.in_(obs_ids)).all()
        
        # Group by camera
        cam_obs = {}
        for obs in observations:
            if obs.camera_id not in cam_obs:
                cam_obs[obs.camera_id] = []
            cam_obs[obs.camera_id].append(obs)
            
        st.subheader("Observations by Camera")
        
        cols = st.columns(len(cam_obs))
        
        for idx, (cam_id, obs_list) in enumerate(cam_obs.items()):
            with cols[idx]:
                st.write(f"**Camera:** {cam_id}")
                for obs in obs_list:
                    crop_path = Path(obs.crop_path)
                    if crop_path.exists():
                        st.image(str(crop_path), caption=f"Frame: {obs.frame_number} | Time: {obs.timestamp}")
                    else:
                        st.write(f"Crop missing for Frame {obs.frame_number}")

st.sidebar.markdown("---")
st.sidebar.subheader("System Status")
st.sidebar.write(f"Total Identities: {len(identities)}")
st.sidebar.write(f"Total Observations: {db.query(Observation).count()}")
st.sidebar.write(f"Total Tracklets: {db.query(Tracklet).count()}")

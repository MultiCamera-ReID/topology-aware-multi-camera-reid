import os
import json
import streamlit as st

st.set_page_config(page_title="Multi-Camera Re-ID Demo 1", page_icon="🎥")
st.title("Multi-Camera Re-ID (Demo 1)")
st.caption("Proof of Concept: Tracking & Cross-Camera Association")

RESULTS_FILE = os.path.join("data", "processed", "demo1_results.json")

if not os.path.exists(RESULTS_FILE):
    st.warning("No results found! Please run the pipeline script first: `python scripts/processing/run_pipeline.py`")
else:
    with open(RESULTS_FILE, 'r') as f:
        data = json.load(f)

    st.success("Pipeline results loaded successfully!")
    
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Cam 1 Unique People", data.get("cam1_people_count", 0))
    with col2:
        st.metric("Cam 2 Unique People", data.get("cam2_people_count", 0))

    st.subheader("🔗 Cross-Camera Matches Found")
    
    matches = data.get("matches", [])
    if not matches:
        st.info("No confident cross-camera matches were found.")
    else:
        for match in matches:
            with st.container():
                # We show a nice visual card for each match
                st.markdown(f"""
                <div style="padding:15px; border-radius:10px; border:1px solid #ddd; margin-bottom:10px;">
                    <h4 style="margin:0;">Cam 1: <b>Person {match['cam1_id']}</b> &nbsp; ↔ &nbsp; Cam 2: <b>Person {match['cam2_id']}</b></h4>
                    <p style="margin:5px 0 0 0; color: #555;">Confidence Score: <b>{match['confidence']:.1%}</b></p>
                </div>
                """, unsafe_allow_html=True)

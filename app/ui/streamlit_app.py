"""Streamlit shell for the future demonstration workflow."""

from __future__ import annotations

import os
import urllib.error
import urllib.request

import streamlit as st


API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Multi-Camera Re-ID", page_icon=":video_camera:")
st.title("Multi-Camera Re-ID")
st.caption("Foundation UI shell")

if st.button("Check backend health"):
    try:
        with urllib.request.urlopen(f"{API_BASE_URL}/health", timeout=5) as response:
            st.success(f"Backend is available: {response.read().decode('utf-8')}")
    except (OSError, urllib.error.URLError) as error:
        st.error(f"Backend is unavailable: {error}")

st.info("Search, identity, and video workflows will be added after pipeline validation.")

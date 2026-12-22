"""Phase 7 local operations. All persistent reads go through the API."""

import os

import streamlit as st

from app.api.client import APIError, Client
from app.api.contracts import Search

st.set_page_config(page_title="SCOUT runs", layout="wide")
st.title("Camera runs")
st.caption("Private validation · Anonymous groups are predictions")
base = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


def browse(api):
    page = st.sidebar.number_input("Run page", min_value=1, step=1)
    jobs = api.jobs((page - 1) * 20)
    if not jobs:
        st.info("No registered runs on this page.")
        return
    jobs.sort(key=lambda j: j.payload.mode != "saved")
    job = st.selectbox(
        "Run", jobs, format_func=lambda j: f"{j.payload.mode} · {j.status} · {j.id}"
    )
    prefix = f"runs/{job.id}"
    st.caption(f"Attempt {job.attempt} · {len(job.checkpoint)} of 3 stages saved")
    if job.error:
        st.error(job.error)
    if job.status != "completed":
        st.code(
            f".venv-main/Scripts/python.exe -m scripts.processing.job --resume {job.id}"
        )
        return
    summary = api.request(dict, prefix + "/evaluation")
    counts = summary["verification"]
    for col, field in zip(
        st.columns(4), ["frames", "tracks", "descriptors", "excluded"], strict=True
    ):
        col.metric(field.title(), counts[field])
    with st.expander("Evaluation and topology"):
        st.json(summary.get("tracking", {}))
        st.json(summary.get("identity", {}).get("combined", {}), expanded=False)
        st.json(api.request(dict, prefix + "/topology"), expanded=False)
    page = st.number_input("Track page", min_value=1, step=1, key=job.id)
    tracks = api.request(list[dict], prefix + f"/tracks?offset={(page-1)*50}")
    if not tracks:
        st.info("No tracks on this page.")
        return
    track = st.selectbox(
        "Track", tracks, format_func=lambda t: f"Camera {t['camera']} · {t['key']}"
    )
    identity = track["identity"]
    if track["exclusion"]:
        st.info("This track has no appearance descriptor.")
    else:
        hits = api.search(job.id, Search(track=track["key"], model_id=job.model_id))
        if hits:
            st.subheader("Other-camera matches")
            st.dataframe([x.model_dump() for x in hits], hide_index=True)
            identity = st.selectbox(
                "Inspect group",
                list(dict.fromkeys([identity, *[h.identity for h in hits]])),
            )
        else:
            st.info("No other-camera descriptors available.")
    journey = api.history(job.id, identity)
    st.subheader(journey.identity)
    for item in journey.timeline:
        st.write(
            f"Camera {item['camera']} · {item['key']} · "
            f"{item['start']} – {item['end']} s"
        )
        images = [c for c in journey.crops if c["key"] == item["key"]]
        if images:
            for col, c in zip(st.columns(len(images)), images, strict=True):
                col.image(api.crop(job.id, c["key"], c["frame"]), width=96)
    with st.expander("Decision evidence"):
        st.json(journey.links, expanded=False)


st.sidebar.button("Refresh")
try:
    with Client(base) as client:
        browse(client)
except APIError as exc:
    st.error(str(exc))

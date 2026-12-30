"""Private faculty console for recorded multi-camera runs."""

import json
import os
from pathlib import Path

import streamlit as st

from app.api.client import APIError, Client
from app.api.contracts import Search
from app.ui.replay import label, overlay

BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
ROOT = Path("artifacts/replay")
st.set_page_config(
    page_title="SCOUT | Camera review", layout="wide", page_icon=":material/hub:"
)
st.markdown(
    """<style>
.block-container{padding-top:3.4rem;max-width:1550px}
[data-testid="stSidebar"]{background:#102939}
[data-testid="stSidebar"] h2,[data-testid="stSidebar"] p,
[data-testid="stSidebar"] small{color:#e0edf2}
[data-testid="stSidebar"] button p{color:#153546}
[data-testid="stMetric"]{border:1px solid #b5cad055;padding:12px;border-radius:12px}
[data-testid="stMetricValue"]{font-weight:600}
h1,h2,h3{letter-spacing:-.035em}
</style>""",
    unsafe_allow_html=True,
)


def clock(us):
    return "Time unavailable" if us is None else f"{us / 1e6:.3f} s"


def number(value):
    return "Filtered" if value is None else f"{value:.3f}"


def track_name(key):
    return " / ".join(key.split("-")[-2:]).upper()


@st.cache_data(max_entries=80, ttl=120, show_spinner=False)
def frame_rows(rid, frame):
    with Client(BASE) as api:
        return api.request(list[dict], f"runs/{rid}/frame/{frame}")


def replay(job=None):
    offline = job is None
    if not offline and job.payload.mode == "video":
        st.info("Video run. Open Person search for recorded crops.")
        return
    times = json.loads((ROOT / "clock.json").read_bytes())
    cameras = [1, 2] if offline else [s.camera for s in job.payload.sources]
    start, end = (8400, 8450) if offline else (job.payload.start, job.payload.end)
    frames = sorted(int(i) for i in times if start <= int(i) < end)
    if not frames:
        st.info(
            "No cached previews for this interval. Person search remains available."
        )
        return
    rid = "offline" if offline else job.id
    st.caption("Recorded validation  /  T = local track, G = predicted group")
    chosen = st.multiselect(
        "Cameras",
        cameras,
        default=[c for c in (1, 2) if c in cameras] or cameras[:2],
        format_func=lambda c: f"Camera {c}",
        key="cams" + rid,
    )
    if not chosen:
        st.info("Select at least one camera.")
        return
    play = st.toggle("Play recorded frames", key="play" + rid)
    key = "cursor" + rid
    if st.session_state.get(key) not in frames:
        st.session_state[key] = 8400 if 8400 in frames else frames[0]

    def step(delta):
        index = frames.index(st.session_state[key])
        st.session_state[key] = frames[(index + delta) % len(frames)]

    @st.fragment(run_every=0.6 if play else None)
    def player():
        if play:
            step(1)
        if len(frames) > 1:
            prev, scrub, nxt = st.columns([1, 5, 1], vertical_alignment="bottom")
            prev.button("Previous", on_click=step, args=(-1,), disabled=play)
            scrub.select_slider("Frame", frames, key=key, disabled=play)
            nxt.button("Next", on_click=step, args=(1,), disabled=play)
        f = st.session_state[key]
        try:
            rows = [] if offline else frame_rows(rid, f)
        except APIError as exc:
            st.error(f"{exc}. Switch to Offline replay in the sidebar.")
            return
        cols = st.columns(min(2, len(chosen)))
        for index, cam in enumerate(chosen):
            items = [r for r in rows if r["camera"] == cam]
            path = ROOT / ("offline" if offline else "frames") / f"{f}-{cam}.jpg"
            with cols[index % len(cols)]:
                st.markdown(
                    f"**Camera {cam:02d}** &nbsp; / &nbsp; Frame {f} "
                    f" / {clock(times[str(f)].get(str(cam)))}"
                )
                try:
                    if offline:
                        st.image(path.read_bytes(), width="stretch")
                    else:
                        st.image(overlay(path, items), width="stretch")
                except OSError:
                    st.warning("Preview unavailable at this frame.")
        if not offline and not play:
            visible = [r for r in rows if r["camera"] in chosen]
            if visible:
                row = st.selectbox(
                    "Person in frame",
                    visible,
                    format_func=lambda r: (
                        track_name(r["track"]) + " / " + label(r["identity"])
                    ),
                )
                if st.button("Open person search", type="primary"):
                    st.session_state["focus" + rid] = dict(row, key=row["track"])
                    st.session_state["picked" + rid] = True
                    st.session_state["navigate"] = "Person search"
                    st.rerun()
            else:
                st.info("No recorded tracks in view.")

    player()
    st.caption(f"{len(frames)} cached time points. Playback slowed for review.")


def photo(api, rid, entry, width=100):
    try:
        st.image(api.crop(rid, entry["key"], entry["frame"]), width=width)
    except APIError:
        st.caption("Crop unavailable")


def search(api, job):
    rid = job.id
    prefix = f"runs/{rid}"
    focused = st.session_state.get("focus" + rid)
    if focused and st.toggle("Use person selected in replay", key="picked" + rid):
        track = focused
    else:
        cam, page = st.columns([2, 1])
        uploaded = job.payload.mode == "video" and job.payload.sources[0].sha256
        cameras = [s.camera for s in job.payload.sources]
        camera = cam.selectbox(
            "Source camera",
            ["All cameras", *cameras] if uploaded else cameras,
            key="camera" + rid,
        )
        n = page.number_input("Track page", 1, step=1, key="pg" + rid + str(camera))
        params = f"offset={(n - 1) * 50}"
        if camera != "All cameras":
            params += f"&camera={camera}"
        if uploaded:
            params += "&indexed=true"
        tracks = api.request(list[dict], prefix + "/tracks?" + params)
        if not tracks:
            st.info("No tracks on this page.")
            return
        track = st.selectbox(
            "Query track",
            tracks,
            format_func=lambda t: (
                f"{track_name(t['key'])} / "
                f"{label(t['identity'])}   /   {clock(t['start_us'])}"
            ),
        )
    key = track["key"]
    identity = track["identity"]
    st.subheader(f"{track_name(key)}   /   {label(identity)}")
    journey = api.history(rid, identity)
    query = [c for c in journey.crops if c["key"] == key][:5]
    if query:
        for col, item in zip(st.columns(5), query, strict=False):
            with col:
                photo(api, rid, item)
                st.caption(f"Frame {item['frame']}")
    if track["exclusion"]:
        st.info("No descriptor for this track. " + str(track["exclusion"]))
    else:
        hits = api.search(rid, Search(track=key, model_id=job.model_id, limit=5))
        if hits:
            st.subheader("Cross-camera gallery")
            st.caption("Cosine ranking. Matches may belong to different groups.")
            histories = {identity: journey}
            for rank, (col, hit) in enumerate(
                zip(st.columns(len(hits)), hits, strict=True), 1
            ):
                if hit.identity not in histories:
                    histories[hit.identity] = api.history(rid, hit.identity)
                with col:
                    st.markdown(f"**{rank}  /  {track_name(hit.track)}**")
                    match = next(
                        (
                            c
                            for c in histories[hit.identity].crops
                            if c["key"] == hit.track
                        ),
                        None,
                    )
                    if match:
                        photo(api, rid, match)
                    st.caption(f"{label(hit.identity)}  /  {hit.cosine:.3f}")
            compare(api.request(dict, prefix + "/ranking?track=" + key), key)
            chosen = st.selectbox(
                "Journey to inspect", list(histories), format_func=label, key=rid + key
            )
            journey = histories[chosen]
        else:
            st.info("No other-camera matches for this query.")
    st.subheader("Predicted journey  /  " + label(journey.identity))
    for item in journey.timeline:
        with st.container(border=True):
            st.markdown(
                f"**{track_name(item['key'])}**   /   {item['start']} to "
                f"{item['end']} s / {item.get('status', '')}"
            )
            images = [c for c in journey.crops if c["key"] == item["key"]][:5]
            for col, c in zip(st.columns(5), images, strict=False):
                with col:
                    photo(api, rid, c, 84)
    with st.expander("Link evidence"):
        st.json(journey.links)


def compare(result, key):
    st.subheader("Same query, two rankings")
    for col, mode, title in zip(
        st.columns(2),
        ["appearance", "combined"],
        ["Appearance only", "Topology aware"],
        strict=True,
    ):
        with col:
            st.markdown(f"**{title}**")
            if not result[mode]:
                st.info("No recorded scores for this method.")
                continue
            st.dataframe(
                [decision(r, key, mode) for r in result[mode]], hide_index=True
            )
    with st.expander("Rejected and unresolved candidates"):
        if result["rejected"]:
            st.dataframe(
                [decision(r, key, "combined") for r in result["rejected"]],
                hide_index=True,
            )
        else:
            st.info("No rejected candidates.")


def decision(row, key, mode):
    score, reason, action = row["variants"][mode]
    return dict(
        Track=track_name(row["b"] if row["a"] == key else row["a"]),
        Score=number(score),
        Decision=action,
        Reason=reason,
    )


def research(api, job):
    prefix = "runs/" + job.id
    data = api.request(dict, prefix + "/evaluation")
    counts = data["verification"]
    for col, k in zip(
        st.columns(4), ["frames", "tracks", "descriptors", "excluded"], strict=True
    ):
        col.metric(k.title(), f"{counts[k]:,}")
    models = api.request(dict, "models")
    model = models.get(job.model_id, {})
    st.subheader("Encoder and coverage")
    st.write(
        " / ".join(
            [
                model.get("name", "Archived encoder"),
                model.get("backbone", ""),
                model.get("descriptor", ""),
            ]
        )
    )
    st.code(job.model_id)
    st.write(
        "Cameras "
        + ", ".join(str(s.camera) for s in job.payload.sources)
        + f"  /  Frames {job.payload.start} to {job.payload.end - 1}"
    )
    if "identity" in data:
        st.subheader("Annotated reference evaluation")
        st.caption(
            "Recorded validation metrics. Reference labels are used for scoring only."
        )
        fields = [
            "precision",
            "recall",
            "f1",
            "assignment_f1",
            "false_merges",
            "splits",
        ]
        st.dataframe(
            [
                dict(Method=k, **{field: v.get(field) for field in fields})
                for k, v in data["identity"].items()
            ],
            hide_index=True,
        )
        st.dataframe([data["tracking"]], hide_index=True)
    else:
        st.info("No reference labels for this run.")
    if job.payload.parent_id:
        result = api.request(dict, prefix + "/comparison")
        st.subheader("Encoder comparison")
        st.caption("Candidate minus source on identical tracks")
        st.write(result["combined_delta"])
        with st.expander("Source and candidate scores"):
            st.json(result, expanded=False)
    graph = api.request(dict, prefix + "/topology")
    st.subheader("Camera topology")
    st.caption(
        "Directed adjacent routes. Edge labels show median travel time in seconds."
    )
    nodes = [f"C{int(n['id'])};" for n in graph["nodes"]]
    edges = [
        f"C{int(e['source'])} -> C{int(e['target'])} "
        + (
            f'[label="{e["seconds"][1]:.1f}"];'
            if e.get("seconds")
            else ('[label="overlap"];' if e["overlap"] else '[label="unknown"];')
        )
        for e in graph["edges"]
        if e["adjacent"]
    ]
    st.graphviz_chart(
        "digraph { rankdir=LR; node [style=filled "
        'fillcolor="#c4efe6" fontcolor="#102939" shape=circle]; '
        + " ".join(nodes + edges)
        + " }"
    )
    if graph["edges"]:
        st.dataframe(graph["edges"], hide_index=True)
    else:
        st.info("Uncalibrated graph. No known routes.")


def faculty():
    data = json.loads((ROOT / "cases.json").read_bytes())
    st.caption(f"Faculty  /  {data['samples']} annotated samples  /  Frozen CLIP-ReID")
    st.info("Reference boxes for retrieval. Separate from automatic tracking metrics.")
    cases = list(data["cases"])
    if not cases:
        st.info("No reserved examples available.")
        return
    names = [f"Case {i + 1}" for i in range(len(cases))]
    selected = st.radio("Example", names, horizontal=True)
    choice = cases[names.index(selected)]
    case = data["cases"][choice]
    st.subheader(f"Camera {case['camera']}   /   Frame {case['frame']}")
    st.write(f"Top two cosine scores differ by {case['gap']:.4f}.")
    if not case["ranking"]:
        st.info("No ranked candidates available.")
        return
    reveal = st.toggle("Reveal annotated reference", key=selected)
    st.dataframe(
        [
            dict(rank=i, **{k: v for k, v in row.items() if reveal or k != "correct"})
            for i, row in enumerate(case["ranking"], 1)
        ],
        hide_index=True,
    )
    if reveal:
        st.subheader(choice)
        st.write(
            {
                "Success": "The highest-ranked crop matches the reference person.",
                "Ambiguous": "Top two differ by under 0.02 and show different people.",
                "Failure": "Wrong top result despite a true match in the gallery.",
            }[choice]
        )
    st.caption(
        "Selected examples illustrate behaviour. They do not estimate overall accuracy."
    )


def browse(api):
    page = st.sidebar.number_input("Run page", min_value=1, step=1)
    jobs = api.jobs((page - 1) * 20)
    if not jobs:
        st.info(
            "No runs on this page. Check the run page or register a processing job."
        )
        return
    jobs.sort(key=lambda j: j.payload.mode != "saved")
    by_id = {j.id: j for j in jobs}
    requested = st.query_params.get("run")
    if requested and requested not in by_id:
        try:
            linked = api.status(requested)
            by_id[linked.id] = linked
        except (ValueError, APIError):
            st.warning("Requested recording unavailable. Choose a run below.")
    if "selected_run" not in st.session_state:
        if requested in by_id:
            st.session_state.selected_run = requested
            section = {"search": "Person search", "map": "Performance & topology"}
            st.session_state.section = section.get(
                st.query_params.get("view"), "Replay"
            )
    run_id = st.sidebar.selectbox(
        "Run",
        list(by_id),
        format_func=lambda rid: f"{by_id[rid].payload.mode.title()} / {rid[:8]}",
        key="selected_run",
    )
    job = by_id[run_id]
    st.sidebar.caption(f"Status / {job.status.title()}")
    st.sidebar.progress(len(job.checkpoint) / 3)
    st.sidebar.caption(
        f"Attempt {job.attempt}  /  {len(job.checkpoint)} of 3 stages saved"
    )
    st.sidebar.button("Refresh status")
    if job.error:
        st.error(job.error)
    if job.status != "completed":
        st.subheader("Processing status")
        st.write(
            "Live worker active" if job.status == "running" else "Worker " + job.status
        )
        for stage in ("tracking", "association", "evaluation"):
            st.write(
                stage.title(), " / ", "Saved" if stage in job.checkpoint else "Pending"
            )

        @st.fragment(run_every=5)
        def monitor():
            try:
                with Client(BASE) as live:
                    if live.status(job.id) != job:
                        st.rerun()
            except APIError as exc:
                st.warning(str(exc))

        monitor()
        if job.status != "running":
            st.code(
                f".venv-main/Scripts/python.exe -m "
                f"scripts.processing.job --resume {job.id}"
            )
        return
    if not job.model_id:
        st.warning("Completed run has no encoder ID. Select another run.")
        return
    st.sidebar.caption("Model " + job.model_id[:12])
    if "navigate" in st.session_state:
        st.session_state.section = st.session_state.pop("navigate")
    section = st.radio(
        "Workspace",
        ["Replay", "Person search", "Performance & topology"],
        horizontal=True,
        key="section",
        label_visibility="collapsed",
    )
    if section == "Replay":
        replay(job)
    elif section == "Person search":
        search(api, job)
    else:
        research(api, job)


st.sidebar.header("SCOUT")
mode = st.sidebar.radio(
    "Review mode",
    ["Run explorer", "Faculty cases", "Offline replay"],
    index=2 if st.query_params.get("offline") == "1" else 0,
)
st.sidebar.caption(
    "Private academic use. Group IDs are predictions within a recording."
)
st.title(
    {
        "Run explorer": "Multi-camera review",
        "Faculty cases": "Faculty cases",
        "Offline replay": "Offline replay",
    }[mode]
)
try:
    if mode == "Offline replay":
        st.caption("Saved frozen baseline  /  Cameras 1 and 2  /  No API required")
        replay()
    elif mode == "Faculty cases":
        faculty()
    else:
        with Client(BASE) as client:
            browse(client)
except APIError as exc:
    st.error(str(exc))
    st.button("Retry connection")
    st.info("Choose Offline replay or Faculty cases while the API is unavailable.")
except (OSError, json.JSONDecodeError):
    st.warning("Replay unavailable. See docs/guides/scout_demo_walkthrough.md to restore them.")

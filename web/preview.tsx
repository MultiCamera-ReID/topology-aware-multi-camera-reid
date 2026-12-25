import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Cctv,
  ClipboardCheck,
  Download,
  ExternalLink,
  FileImage,
  Info,
  Lock,
  MapPin,
  Network,
  Play,
  ScanSearch,
  Search,
  Settings2,
  Unlock,
  UploadCloud,
  X,
} from "lucide-react";
import "./preview.css";
import { Detections } from "./detections";
import { CameraGraph } from "./camera-graph";
import { useRecording } from "./person-lock";

const showResearchTools = false;
const pages = showResearchTools
  ? ["search", "map", "rehearsal"]
  : ["search", "map"];
export const previewPage = pages.includes(location.pathname.slice(1))
  ? location.pathname.slice(1)
  : "";
const run = new URLSearchParams(location.search).get("run");
const query = run ? "?run=" + encodeURIComponent(run) : "";
export function Navigation({ review }: { review: string }) {
  const previewPage = location.pathname.slice(1);
  const current = new URLSearchParams(location.search).get("run");
  const target = review.slice(review.indexOf("?"));
  const suffix =
    target === "?run=" && current
      ? "?run=" + encodeURIComponent(current)
      : target;
  return (
    <header>
      <div className="wrap flex items-center justify-between gap-4 flex-wrap">
        <a className="brand" href={"/" + query}>
          <span>
            <ScanSearch />
          </span>
          SCOUT
        </a>
        <nav className="flex gap-1">
          <a
            aria-current={!previewPage ? "page" : undefined}
            href={previewPage ? "/" + suffix : location.search || "/"}
          >
            <Cctv />
            Cameras
          </a>
          <a
            aria-current={previewPage === "search" ? "page" : undefined}
            href={"/search" + review.slice(review.indexOf("?"))}
          >
            <ScanSearch />
            Person Search
          </a>
          <a
            aria-current={previewPage === "map" ? "page" : undefined}
            href={
              "/map" +
              suffix +
              (new URLSearchParams(location.search).get("demo") === "1"
                ? "&demo=1"
                : "")
            }
          >
            <Network />
            Camera Map
          </a>
        </nav>
        {showResearchTools && (
          <div className="flex items-center gap-2">
            <a
              className="review"
              aria-label="Release rehearsal"
              title="Release rehearsal"
              href={"/rehearsal" + review.slice(review.indexOf("?"))}
            >
              <ClipboardCheck />
            </a>
            <a className="review" href={review}>
              <Settings2 />
              Run explorer
            </a>
          </div>
        )}
      </div>
    </header>
  );
}

const names = [
  "Entrance",
  "Lobby",
  "East hall",
  "Courtyard",
  "Library",
  "Exit",
];
const times = ["09:12:04", "09:12:23", "09:12:51", "09:14:08", "09:14:39"];
const visits = [0, 1, 2, 3, 1];
const colors = [
  "#c7473c",
  "#314658",
  "#e0a44e",
  "#197e78",
  "#87599d",
  "#69788b",
];
const aliases = [12, 27, 41, 58, 63, 79];
const fmt = (n: number) => "CAM " + String(n + 1).padStart(2, "0");
function Portrait({ person, pose = 0 }: { person: number; pose?: number }) {
  const reverse = (pose + person) % 2;
  return (
    <svg
      className="portrait"
      viewBox="0 0 180 152"
      aria-hidden="true"
      preserveAspectRatio="xMidYMid slice"
    >
      <rect
        width="180"
        height="152"
        fill={["#d4e1e0", "#ddded8", "#d0dadf"][pose % 3]}
      />
      <path d="M0 0H180V92H0Z" fill="#ffffff50" />
      <path d="M0 0H35V92H0ZM145 0H180V92H145Z" fill="#21373912" />
      <path
        d="M0 92H180M35 92L0 129M145 92L180 129M0 125H180"
        stroke="#ffffffb0"
        fill="none"
      />
      <ellipse cx="91" cy="139" rx="34" ry="5" fill="#112e341c" />
      <g transform={reverse ? "translate(180 0) scale(-1 1)" : ""}>
        <path
          d="M80 78L79 108 70 134M100 78L101 108 112 134"
          stroke="#273b49"
          strokeWidth="15"
          strokeLinecap="round"
        />
        <path
          d="M70 136H61M112 136H121"
          stroke="#17252d"
          strokeWidth="8"
          strokeLinecap="round"
        />
        <path
          d="M69 55L62 77 54 84M111 55L119 81"
          stroke="#a57254"
          strokeWidth="9"
          fill="none"
          strokeLinecap="round"
        />
        <path
          d="M65 44L82 37H98L115 44L121 62 109 66 106 59 109 88H71L74 59 70 66 59 62Z"
          fill={colors[person]}
        />
        <path d="M89 31V39" stroke="#a57254" strokeWidth="12" />
        <ellipse cx="89" cy="25" rx="12" ry="14" fill="#b67e5e" />
        <path
          d="M77 28Q69 6 90 8Q108 9 101 30L96 24V18L81 21Z"
          fill="#263338"
        />
        {person % 2 === 1 && (
          <path
            d="M88 40Q109 49 90 83"
            stroke="#172730"
            fill="none"
            strokeWidth="6"
          />
        )}
      </g>
    </svg>
  );
}
function Tabs({
  labels,
  value,
  set,
}: {
  labels: string[];
  value: number;
  set: (n: number) => void;
}) {
  return (
    <div className="pv-tabs">
      {labels.map((label, i) => (
        <button
          key={label}
          type="button"
          aria-pressed={i === value}
          onClick={() => set(i)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label>
      {label}
      {children}
    </label>
  );
}
function Cameras({
  all = false,
  initial = 0,
}: {
  all?: boolean;
  initial?: number;
}) {
  return (
    <select defaultValue={all ? "all" : String(initial)}>
      {all && <option value="all">All cameras</option>}
      {names.map((n, i) => (
        <option key={n} value={i}>
          {fmt(i)} · {n}
        </option>
      ))}
    </select>
  );
}
function Action({
  children,
  primary = false,
}: {
  children: ReactNode;
  primary?: boolean;
}) {
  return (
    <button
      type="button"
      data-pending=""
      className={primary ? "solid" : "pv-secondary"}
    >
      {children}
    </button>
  );
}

function Gallery({ select }: { select: (n: number) => void }) {
  const [mode, change] = useState(0);
  const [description, describe] = useState("");
  const [empty, show] = useState(false);
  return (
    <div className="pv-columns">
      <aside className="pv-panel">
        <h2>Find a person</h2>
        <Tabs
          labels={["Text", "Image", "Both", "ID"]}
          value={mode}
          set={(i) =>
            i === 3 ? location.assign("/search" + query) : change(i)
          }
        />
        {(mode === 0 || mode === 2) && (
          <Field label="Description">
            <textarea
              rows={3}
              value={description}
              onChange={(event) => describe(event.target.value)}
              placeholder="Person wearing a red shirt and carrying a black backpack"
            />
          </Field>
        )}
        {(mode === 1 || mode === 2) && (
          <>
            <button className="pv-drop" data-pending="">
              <UploadCloud />
              <b>Paste or drop a screenshot</b>
              <small>Ctrl + V or browse images</small>
            </button>
            <Action>Choose subject or adjust crop</Action>
          </>
        )}
        <Field label="Camera">
          <Cameras all />
        </Field>
        <div className="pv-pair">
          <Field label="From">
            <input type="time" />
          </Field>
          <Field label="Until">
            <input type="time" />
          </Field>
        </div>
        <label className="pv-check">
          <input type="checkbox" />
          Use camera and time as a route anchor
        </label>
        <Action primary>
          <Search />
          Search people
        </Action>
      </aside>
      <div className="pv-stack">
        <div className="pv-row">
          <h2>Example matches</h2>
          <Tabs
            labels={["Gallery", "No match"]}
            value={Number(empty)}
            set={(n) => show(!!n)}
          />
        </div>
        {empty ? (
          <div className="pv-panel pv-empty">
            <ScanSearch />
            <h2>No reliable match</h2>
            <p>Try a clearer image or broaden the time range.</p>
            <Action>Show lower-ranked candidates</Action>
          </div>
        ) : (
          <div className="pv-gallery">
            {aliases.map((id, i) => (
              <button className="pv-card" onClick={() => select(i)} key={id}>
                <Portrait person={i} />
                <div>
                  <strong>
                    Person {id}
                    <ArrowRight />
                  </strong>
                  <p>4 cameras · 5 sightings</p>
                  <small>
                    {times[0]} – {times[4]}
                  </small>
                  <div className="pv-meter">
                    <i style={{ width: 94 - i * 7 + "%" }} />
                  </div>
                  <small>Similarity {(0.94 - i * 0.07).toFixed(2)}</small>
                </div>
              </button>
            ))}
          </div>
        )}
        <p className="pv-note">
          Illustrations and scores are examples. Similarity is not a
          probability.
        </p>
      </div>
    </div>
  );
}

function Sightings({
  person,
  visit,
  choose,
}: {
  person: number;
  visit: number;
  choose: (n: number) => void;
}) {
  const [view, set] = useState(0);
  return (
    <div className="pv-stack">
      <div className="pv-row">
        <h2>Appearance history</h2>
        <Tabs labels={["Sightings", "All detections"]} value={view} set={set} />
      </div>
      <div className="pv-visits">
        {visits.map((cam, i) => (
          <button
            key={i}
            onMouseEnter={() => choose(i)}
            onFocus={() => choose(i)}
            onClick={() => choose(i)}
            aria-pressed={i === visit}
          >
            <Portrait person={person} pose={i} />
            <b>{names[cam]}</b>
            <small>
              {times[i]}
              {view ? " · #" + (310 + i * 12) : ""}
            </small>
          </button>
        ))}
      </div>
      {view === 1 && (
        <div className="pv-row">
          <small>Sample frames · Page 1</small>
          <Action>
            Next detections <ArrowRight />
          </Action>
        </div>
      )}
      <div className="pv-detail">
        <div className="pv-frame">
          <Portrait person={person} pose={visit} />
          <span>
            {fmt(visits[visit])} · {times[visit]}
          </span>
          <i />
        </div>
        <div className="pv-stack">
          <h2>{names[visits[visit]]}</h2>
          <dl>
            <dt>Detector score</dt>
            <dd>0.96</dd>
            <dt>Appearance similarity</dt>
            <dd>{visit === 3 ? "0.62" : "0.87"}</dd>
            <dt>Link confidence</dt>
            <dd>Uncalibrated</dd>
            <dt>Route evidence</dt>
            <dd>
              {visit === 3
                ? "Uncertain"
                : visit === 0
                  ? "First visit"
                  : "Plausible"}
            </dd>
          </dl>
          <div className="pv-row">
            <Action>
              <Play />
              View clip
            </Action>
            <Action>Open camera</Action>
          </div>
        </div>
      </div>
      <details>
        <summary>Association evidence and alternatives</summary>
        <p>
          Example decision · A gap in coverage leaves two possible routes. No
          alternative has been confirmed.
        </p>
        <Action>Review alternative matches</Action>
      </details>
    </div>
  );
}
const locations = [
  [13, 49],
  [38, 49],
  [63, 22],
  [63, 76],
  [88, 22],
  [88, 76],
];
const links = [
  [0, 1],
  [1, 2],
  [2, 3],
  [3, 1],
  [2, 4],
  [3, 5],
];
function Graph({ person }: { person?: number }) {
  const route = person !== undefined;
  const [node, pick] = useState(1);
  const [edge, inspect] = useState(-1);
  const [layer, change] = useState(0);
  const [visit, select] = useState(1);
  function focus(i: number) {
    pick(i);
    inspect(-1);
    const n = visits.indexOf(i);
    if (n >= 0) select(n);
  }
  function jump(i: number) {
    select(i);
    pick(visits[i]);
    inspect(-1);
  }
  const from = links[edge]?.[0],
    to = links[edge]?.[1];
  return (
    <div className="pv-stack">
      <div className="pv-row">
        <h2>{route ? "Predicted journey" : "Camera connectivity"}</h2>
        <Tabs labels={["Graph", "Floor plan"]} value={layer} set={change} />
      </div>
      <div className={"pv-graph " + (layer ? "pv-floor" : "")}>
        <svg
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {layer === 1 && (
            <path
              d="M4 8H96V92H4ZM24 8V36M24 92V62M50 8V31M50 69V92M50 49H96M76 49V35M76 49V65"
              fill="none"
              stroke="#bad0d0"
              strokeWidth="1.2"
            />
          )}
          {links.map(([a, b], i) => (
            <line
              key={i}
              x1={locations[a][0]}
              y1={locations[a][1]}
              x2={locations[b][0]}
              y2={locations[b][1]}
              stroke={
                route && i > 3 ? "#c7d9da" : i === 2 ? "#b87519" : "#21988b"
              }
              strokeWidth={edge === i ? 5 : 2.5}
              vectorEffect="non-scaling-stroke"
              strokeDasharray={i === 2 ? "6 5" : undefined}
            />
          ))}
        </svg>
        {links.map(([a, b], i) => (
          <button
            className="pv-edge"
            key={i}
            aria-label={names[a] + " to " + names[b]}
            style={{
              left: (locations[a][0] + locations[b][0]) / 2 + "%",
              top: (locations[a][1] + locations[b][1]) / 2 + "%",
            }}
            onFocus={() => inspect(i)}
            onMouseEnter={() => inspect(i)}
            onClick={() => inspect(i)}
          >
            {["→", "↗", "↓", "↖", "→", "→"][i]}
          </button>
        ))}
        {locations.map(([x, y], i) => (
          <button
            key={i}
            className="pv-node"
            style={{ left: x + "%", top: y + "%" }}
            aria-pressed={node === i && edge < 0}
            onMouseEnter={() => focus(i)}
            onFocus={() => focus(i)}
            onClick={() => focus(i)}
          >
            <span>
              <Cctv />
              {route && visits.includes(i) && (
                <sup>
                  {visits
                    .map((v, n) => (v === i ? n + 1 : 0))
                    .filter(Boolean)
                    .join(",")}
                </sup>
              )}
            </span>
            <small>{names[i]}</small>
          </button>
        ))}
      </div>
      <div className="pv-row">
        <small>
          ● {route ? "Observed visits" : "Camera"}　 → Inferred link　{" "}
          <em>┄ Uncertain</em>
        </small>
        <small>
          {layer
            ? "Illustrative layout · No scale"
            : "Connectivity only · Not to scale"}
        </small>
      </div>
      <div className="pv-panel pv-inspect">
        {edge >= 0 ? (
          <>
            <h3>
              {names[from]} → {names[to]}
            </h3>
            <p>
              {edge === 2
                ? "Gap in coverage · Inferred transition · Review required"
                : route && edge > 3
                  ? "No visit in this example journey"
                  : "14 example transitions · 12–36 s · No overlap"}
            </p>
            <small>Travel speed unavailable without calibration.</small>
          </>
        ) : (
          <>
            <h3>
              {fmt(node)} · {names[node]}
            </h3>
            {person !== undefined ? (
              <div className="pv-row">
                {visits.includes(node) ? (
                  visits.map(
                    (v, i) =>
                      v === node && (
                        <button
                          className="pv-mini"
                          key={i}
                          aria-pressed={visit === i}
                          onClick={() => jump(i)}
                        >
                          <Portrait person={person} pose={i} />
                          Visit {i + 1} · {times[i]}
                        </button>
                      ),
                  )
                ) : (
                  <p>No appearances here.</p>
                )}
                <Action>View footage</Action>
              </div>
            ) : (
              <p>
                {links.filter(([a]) => a === node).length} outgoing links ·{" "}
                {links.filter(([, b]) => b === node).length} incoming links
              </p>
            )}
          </>
        )}
      </div>
      {route && (
        <>
          <div className="pv-row">
            <h2>Journey timeline</h2>
            <Action>
              <Play />
              Play journey
            </Action>
          </div>
          <div className="pv-timeline">
            {visits.map((v, i) => (
              <button
                key={i}
                onClick={() => jump(i)}
                aria-pressed={visit === i}
              >
                <b>
                  {i + 1}. {names[v]}
                </b>
                <small>{times[i]}</small>
              </button>
            ))}
          </div>
          <p className="pv-note">
            No camera coverage between East hall and Courtyard. The exact
            walking path is unknown.
          </p>
          <Sightings person={person!} visit={visit} choose={jump} />
        </>
      )}
    </div>
  );
}

function MapSettings() {
  const [tab, set] = useState(0);
  return (
    <aside className="pv-panel">
      <Tabs labels={["Graph", "Edit", "Scoring"]} value={tab} set={set} />
      {tab === 0 ? (
        <>
          <h2>Map settings</h2>
          <Field label="Graph version">
            <select>
              <option>Estimated · v2</option>
              <option>Manual · v1</option>
              <option>Calibrated · SCOUT</option>
              <option>Unknown</option>
            </select>
          </Field>
          <dl>
            <dt>Cameras</dt>
            <dd>6</dd>
            <dt>Directed links</dt>
            <dd>6</dd>
            <dt>Uncertain links</dt>
            <dd>1</dd>
          </dl>
          <p>
            Example links use travel time, appearance and overlapping
            visibility. Cameras with too little evidence remain unlinked.
          </p>
          <Action primary>Generate graph</Action>
          <Action>Review transition evidence</Action>
        </>
      ) : tab === 1 ? (
        <>
          <Action>
            <FileImage />
            Upload floor plan
          </Action>
          <Action>Position cameras</Action>
          <Field label="From">
            <Cameras />
          </Field>
          <Field label="To">
            <Cameras initial={1} />
          </Field>
          <Field label="Connection">
            <select>
              <option>One way</option>
              <option>Both directions</option>
              <option>Overlap</option>
              <option>Blocked</option>
            </select>
          </Field>
          <div className="pv-pair">
            {[
              "Distance (m)",
              "Scale (px/m)",
              "Min time (s)",
              "Max time (s)",
              "Speed (m/s)",
            ].map((l) => (
              <Field key={l} label={l}>
                <input type="number" min="0" placeholder="—" />
              </Field>
            ))}
          </div>
          <Action>Preview differences</Action>
          <Action primary>Save revision</Action>
          <Action>Revert revision</Action>
          <Action>Reassociate tracks</Action>
        </>
      ) : (
        <>
          <h2>Identity review</h2>
          <Field label="Ranking">
            <select>
              <option>Appearance + topology</option>
              <option>Appearance only</option>
            </select>
          </Field>
          <dl>
            <dt>Appearance</dt>
            <dd>0.87</dd>
            <dt>Travel time</dt>
            <dd>23 s</dd>
            <dt>Route</dt>
            <dd>Possible</dd>
            <dt>Confidence</dt>
            <dd>Unavailable</dd>
          </dl>
          <p>
            Unknown routes use appearance alone. Conflicting observations
            require review.
          </p>
          <small>
            Proposed thresholds · Review 85% / automatic link 90%. Both require
            validation.
          </small>
          <Action>Compare rankings</Action>
          <Action>Review conflicts</Action>
          <Action>Merge or split groups</Action>
        </>
      )}
    </aside>
  );
}

function Export({ person }: { person: number }) {
  return (
    <div className="pv-columns">
      <aside className="pv-panel">
        <h2>Export settings</h2>
        <Field label="File format">
          <select>
            {[
              "PDF · Journey report",
              "PNG · Path map",
              "CSV · Sightings",
              "JSON · Evidence",
              "MP4 · Journey montage",
            ].map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
        </Field>
        <label className="pv-check">
          <input type="checkbox" defaultChecked />
          Include link evidence
        </label>
        <label className="pv-check">
          <input type="checkbox" />
          Include approved images
        </label>
        <small>
          Metadata only by default. For closed academic demonstrations only.
        </small>
        <Action primary>
          <Download />
          Create export
        </Action>
        <Action>Cancel export</Action>
      </aside>
      <div className="pv-panel">
        <h2>Report preview · Person {aliases[person]}</h2>
        <small>
          Example session · Local time · Graph v2 · Model version unavailable
        </small>
        {visits.map((v, i) => (
          <div className="pv-row pv-report" key={i}>
            <strong>
              {i + 1}. {names[v]}
            </strong>
            <span>{times[i]}</span>
            <small>
              {
                [
                  "Observed",
                  "Inferred",
                  "Inferred",
                  "Uncertain",
                  "Return visit",
                ][i]
              }
            </small>
          </div>
        ))}
        <p>
          Route links are inferred. The recording gap precedes visit 4.
          Calibrated confidence is unavailable.
        </p>
      </div>
    </div>
  );
}

function Rehearsal({ review }: { review: string }) {
  return (
    <div className="pv-columns">
      <div className="pv-panel">
        <h2>Review session</h2>
        <Field label="Model">
          <select>
            <option>Frozen baseline</option>
            <option>Fine-tuned candidate</option>
          </select>
        </Field>
        {["Revision", "Session and run", "Reviewers"].map((x) => (
          <Field label={x} key={x}>
            <input placeholder="Unrecorded" />
          </Field>
        ))}
        <Action>Compare predictions</Action>
        <Action>Reveal faculty reference</Action>
        <a className="pv-secondary" href={review.split("?")[0] + "?offline=1"}>
          Open existing offline viewer <ExternalLink />
        </a>
      </div>
      <div className="pv-panel">
        <h2>Release checklist</h2>
        {[
          "Upload and synchronized playback",
          "Description, paste and image search",
          "Person lock and journey review",
          "Map editing and calibration",
          "Metadata export and media permissions",
          "Startup, latency and failure recovery",
          "Keyboard, touch and browser checks",
          "Rollback and independent review",
        ].map((x) => (
          <label className="pv-check" key={x}>
            <input type="checkbox" />
            {x}
          </label>
        ))}
        <Field label="Outstanding issues">
          <textarea placeholder="Record any issues before sign-off" />
        </Field>
        <Action primary>Save review</Action>
      </div>
    </div>
  );
}

type Screen = "gallery" | "story" | "journey" | "export";
export function Preview({ review }: { review: string }) {
  const [screen, view] = useState<Screen>(history.state?.screen || "gallery");
  const [person, select] = useState(history.state?.person ?? 0);
  const [visit, choose] = useState(0);
  const [locked, lock] = useState<boolean>(history.state?.locked ?? false);
  const [pending, notify] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const search = previewPage === "search";
  const live =
    search && new URLSearchParams(location.search).get("demo") !== "1";
  const map = previewPage === "map";
  useRecording(run ?? undefined);
  const alias = "Person " + aliases[person];
  function go(next: Screen, target = person) {
    history.replaceState({ screen, person, locked }, "");
    history.pushState(
      {
        screen: next,
        person: target,
        locked: next === "story" ? false : locked,
      },
      "",
      location.pathname +
        location.search +
        (next === "gallery" ? "" : "#" + next),
    );
    view(next);
    window.scrollTo(0, 0);
  }
  useEffect(() => {
    function pop() {
      view(history.state?.screen || "gallery");
      select(history.state?.person ?? 0);
      lock(history.state?.locked ?? false);
    }
    function paste(e: ClipboardEvent) {
      if (
        !live &&
        search &&
        screen === "gallery" &&
        e.clipboardData?.files.length
      ) {
        e.preventDefault();
        notify("Image paste");
      }
    }
    window.addEventListener("popstate", pop);
    window.addEventListener("paste", paste);
    return () => {
      window.removeEventListener("popstate", pop);
      window.removeEventListener("paste", paste);
    };
  }, [screen, search]);
  useEffect(() => {
    if (pending) dialog.current?.showModal();
  }, [pending]);
  const title = map
    ? "Camera Map"
    : !search
      ? "Release rehearsal"
      : screen === "gallery"
        ? "Person Search"
        : screen === "story"
          ? alias
          : screen === "journey"
            ? "Person Map"
            : "Export journey";
  return (
    <>
      <Navigation review={review} />
      <main
        className="wrap preview"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (!live) notify("File upload");
        }}
        onClick={(e) => {
          const button = (e.target as Element).closest<HTMLButtonElement>(
            "button[data-pending]",
          );
          if (button) notify(button.innerText.split("\n")[0]);
        }}
      >
        <div className="heading pv-row">
          <div>
            {search && screen !== "gallery" && (
              <button className="pv-back" onClick={() => history.back()}>
                <ArrowLeft />
                Back
              </button>
            )}
            <h1>{title}</h1>
          </div>
          {search && screen !== "gallery" ? (
            <div className="pv-row">
              {screen === "story" && (
                <button className="pv-secondary" onClick={() => lock(!locked)}>
                  {locked ? (
                    <>
                      <Unlock />
                      Unlock {alias}
                    </>
                  ) : (
                    <>
                      <Lock />
                      Lock {alias}
                    </>
                  )}
                </button>
              )}
              {screen === "story" && locked && (
                <button className="solid" onClick={() => go("journey")}>
                  <MapPin />
                  Person Map
                </button>
              )}
              {screen === "journey" && (
                <>
                  <span className="pv-badge">
                    <Lock />
                    {alias}
                  </span>
                  <button className="solid" onClick={() => go("export")}>
                    <Download />
                    Export journey
                  </button>
                </>
              )}
            </div>
          ) : (
            showResearchTools && (
              <a
                className="pv-secondary"
                href={
                  review + (map ? "&view=map" : search ? "&view=search" : "")
                }
              >
                {map
                  ? "Existing topology viewer"
                  : search
                    ? "Existing track search"
                    : "Run explorer"}
                <ExternalLink />
              </a>
            )
          )}
        </div>
        {map && new URLSearchParams(location.search).get("demo") !== "1" ? (
          <CameraGraph requested={run} />
        ) : live ? (
          <div className="pv-stack" style={{ marginTop: 24 }}>
            <Detections requested={run} />
          </div>
        ) : (
          <>
            <div className="pv-banner">
              <Info />
              <span>
                <b>UI preview</b> · Illustrative data only. No processing,
                uploads or changes are saved.
              </span>
            </div>
            {search ? (
              <>
                <div hidden={screen !== "gallery"}>
                  <Gallery
                    select={(i) => {
                      select(i);
                      choose(0);
                      lock(false);
                      go("story", i);
                    }}
                  />
                </div>
                {screen === "story" && (
                  <div className="pv-columns">
                    <aside className="pv-panel">
                      <Portrait person={person} />
                      <h2>{alias}</h2>
                      <dl>
                        <dt>First seen</dt>
                        <dd>{times[0]}</dd>
                        <dt>Last seen</dt>
                        <dd>{times[4]}</dd>
                        <dt>Cameras</dt>
                        <dd>4</dd>
                        <dt>Sightings</dt>
                        <dd>5</dd>
                      </dl>
                      <small>
                        {locked
                          ? "Locked for this preview. Open Person Map to review the journey."
                          : "Lock this example person to preview their map."}
                      </small>
                    </aside>
                    <Sightings person={person} visit={visit} choose={choose} />
                  </div>
                )}
                {screen === "journey" && <Graph person={person} />}
                {screen === "export" && <Export person={person} />}
              </>
            ) : map ? (
              <div className="pv-columns">
                <MapSettings />
                <Graph />
              </div>
            ) : (
              <Rehearsal review={review} />
            )}
          </>
        )}
        <dialog
          ref={dialog}
          className="pv-dialog"
          aria-labelledby="pv-title"
          onClose={() => notify("")}
        >
          <button
            className="pv-close"
            aria-label="Close"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
          <div className="pv-badge">
            <Info />
            UI preview
          </div>
          <h2 id="pv-title">Yet to be developed</h2>
          <p>{pending} is a preview only. No data was sent or saved.</p>
          <button className="solid" onClick={() => dialog.current?.close()}>
            Got it
          </button>
        </dialog>
      </main>
    </>
  );
}

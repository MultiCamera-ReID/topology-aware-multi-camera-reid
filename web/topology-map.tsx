import { useWorkspaceActive } from "./workspace-active";
import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent,
} from "react";
import { Camera, Minus, Plus, Redo2, Undo2 } from "lucide-react";
import { MapGeneration, type MapSuggestion } from "./map-generation";
import { MapUpdates } from "./map-updates";
import "./topology-map.css";

type Point = { x: number; y: number };
type Entry = { id: string; name: string };
type Registry = {
  cameras: (Entry & { location_id: string | null })[];
  locations: (Entry & { parent_id: string | null })[];
};
type Edge = {
  source_camera_id: string;
  target_camera_id: string;
  relationship: "transition" | "overlap";
  travel_seconds: [number, number, number] | null;
  distance_m: number | null;
  uncertainty: "low" | "medium" | "high";
  provenance: string;
  notes?: string | null;
  effective_from: string | null;
  effective_to: string | null;
};
type Content = { layout: Record<string, Point>; edges: Edge[] };
type Revision = Content & { revision: number };
type SavedDraft = Content & { version: number; base_revision: number };
type RecoveryDraft = { base: number; content: Content; version?: number };
type SearchMap = { revision: number | null; version: number; available: boolean };
type HistoryEntry = {
  revision: number;
  created_at: string;
  edge_count: number;
};
type Validation = {
  warnings: {
    code: string;
    message: string;
    camera_id?: string;
    source_camera_id?: string;
    target_camera_id?: string;
  }[];
};
type Drag = { id: string; start: Point; origin: Point };
const MIN_ZOOM = 0.4;
const MAX_ZOOM = 1.5;
const clampZoom = (value: number) =>
  Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, Math.round(value * 1000) / 1000));

const clampPoint = ({ x, y }: Point) => ({
  x: Math.round(Math.max(0, Math.min(1440, x))),
  y: Math.round(Math.max(0, Math.min(970, y))),
});

const gridPoint = (index: number) =>
  clampPoint({
    x: 70 + (index % 6) * 240,
    y: 65 + Math.floor(index / 6) * 130,
  });

function openPosition(layout: Content["layout"]): Point {
  const occupied = Object.values(layout);
  return (
    Array.from({ length: 48 }, (_, index) => gridPoint(index)).find(
      (candidate) =>
        !occupied.some(
          (other) =>
            Math.abs(other.x - candidate.x) < 155 &&
            Math.abs(other.y - candidate.y) < 78,
        ),
    ) ?? gridPoint(0)
  );
}

async function request<T>(url: string, body?: object, method = "POST"): Promise<T> {
  const response = await fetch(
    url,
    body && {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
  const data = await response.json();
  if (!response.ok) {
    const detail = data.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : detail?.map?.((item: { msg: string }) => item.msg).join(" ") ||
            "The map could not be loaded or saved.",
    );
  }
  return data;
}

function contentKey(content: Content) {
  return JSON.stringify([content.layout, content.edges], (_key, value) =>
    value && typeof value === "object" && !Array.isArray(value)
      ? Object.fromEntries(Object.keys(value).sort().map((key) => [key, value[key]]))
      : value,
  );
}

function ConnectionForm({
  cameras,
  edge,
  first,
  disabled,
  onApply,
}: {
  cameras: Entry[];
  edge?: Edge;
  first: string;
  disabled: boolean;
  onApply: (edge: Edge) => void;
}) {
  const [kind, setKind] = useState(edge?.relationship ?? "transition");
  const [timed, setTimed] = useState(Boolean(edge?.travel_seconds));
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const value = (name: string) => String(values.get(name) ?? "").trim();
    const from = value("from");
    const to = value("to");
    const [source, target] =
      kind === "overlap" && from > to ? [to, from] : [from, to];
    onApply({
      source_camera_id: source,
      target_camera_id: target,
      relationship: kind,
      travel_seconds:
        kind === "transition" && timed
          ? [
              Number(value("fastest")),
              Number(value("typical")),
              Number(value("slowest")),
            ]
          : null,
      distance_m: value("distance") ? Number(value("distance")) : null,
      uncertainty: value("uncertainty") as Edge["uncertainty"],
      provenance: value("provenance") || "manual",
      notes: value("notes") || null,
      effective_from: value("effective_from") || null,
      effective_to: value("effective_to") || null,
    });
  }
  return (
    <form className="site-map-form" onSubmit={apply}>
      <fieldset disabled={disabled}>
        <label>
          Relationship
          <select
            value={kind}
            onChange={(event) =>
              setKind(event.target.value as Edge["relationship"])
            }
          >
            <option value="transition">Directed transition</option>
            <option value="overlap">Overlapping views</option>
          </select>
        </label>
        <label>
          From camera
          <select
            name="from"
            defaultValue={edge?.source_camera_id ?? first}
            required
          >
            <option value="">Choose a camera</option>
            {cameras.map((camera) => (
              <option key={camera.id} value={camera.id}>
                {camera.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          To camera
          <select
            name="to"
            defaultValue={edge?.target_camera_id ?? ""}
            required
          >
            <option value="">Choose a camera</option>
            {cameras.map((camera) => (
              <option key={camera.id} value={camera.id}>
                {camera.name}
              </option>
            ))}
          </select>
        </label>
        {kind === "transition" && (
          <label className="site-map-check">
            <input
              type="checkbox"
              checked={timed}
              onChange={(event) => setTimed(event.target.checked)}
            />
            Enter travel times
          </label>
        )}
        {kind === "transition" && timed && (
          <div className="site-map-bounds">
            {["fastest", "typical", "slowest"].map((name, index) => (
              <label key={name}>
                {name} (s)
                <input
                  required
                  name={name}
                  type="number"
                  min="0"
                  max="86400"
                  step="any"
                  defaultValue={edge?.travel_seconds?.[index]}
                />
              </label>
            ))}
          </div>
        )}
        <label>
          Uncertainty
          <select name="uncertainty" defaultValue={edge?.uncertainty ?? "high"}>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>
        <label>
          Notes{" "}
          <textarea
            name="notes"
            maxLength={1000}
            defaultValue={edge?.notes ?? ""}
          />
        </label>
        <details>
          <summary>Distance, provenance and effective dates</summary>
          <label>
            Distance in metres
            <input
              name="distance"
              type="number"
              min="0.01"
              max="100000"
              step="any"
              defaultValue={edge?.distance_m ?? ""}
            />
          </label>
          <label>
            Provenance{" "}
            <input
              name="provenance"
              maxLength={120}
              defaultValue={edge?.provenance ?? "manual"}
            />
          </label>
          <label>
            Effective from{" "}
            <input
              name="effective_from"
              defaultValue={edge?.effective_from ?? ""}
              placeholder="ISO timestamp with offset"
            />
          </label>
          <label>
            Effective to{" "}
            <input
              name="effective_to"
              defaultValue={edge?.effective_to ?? ""}
              placeholder="ISO timestamp with offset"
            />
          </label>
        </details>
        <button className="site-map-primary">
          {edge ? "Apply connection edit" : "Add connection"}
        </button>
      </fieldset>
    </form>
  );
}

export function TopologyMap({ site, zone }: { site: string; zone: string }) {
  const url = "/v2/sites/" + site + "/topology";
  const storageKey = "personreid-map-draft:" + site;
  const [registry, setRegistry] = useState<Registry>();
  const workspaceActive = useWorkspaceActive();
  const loaded = useRef(false);
  const [published, setPublished] = useState<Revision>();
  const [base, setBase] = useState(0);
  const [content, setContent] = useState<Content>();
  const [savedDraft, setSavedDraft] = useState<SavedDraft | null>(null);
  const [draftVersion, setDraftVersion] = useState(0);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [searchMap, setSearchMap] = useState<SearchMap>();
  const [searchRevision, setSearchRevision] = useState<number>();
  const [undo, setUndo] = useState<Content[]>([]);
  const [redo, setRedo] = useState<Content[]>([]);
  const [selectedCamera, selectCamera] = useState("");
  const [selectedEdge, selectEdge] = useState<number>();
  const [formVersion, setFormVersion] = useState(0);
  const [review, setReview] = useState<Validation>();
  const [zoom, setZoom] = useState(0.8);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [dragged, setDragged] = useState<{ id: string; point: Point }>();
  const drag = useRef<Drag | null>(null);
  const pan = useRef<{
    x: number;
    y: number;
    left: number;
    top: number;
  } | null>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const renderedZoom = useRef(zoom);
  const pinch = useRef<{ scale: number; anchor: Point; cursor: Point } | null>(
    null,
  );
  const ready = Boolean(content && published && registry);

  useLayoutEffect(() => {
    renderedZoom.current = zoom;
    const next = pinch.current;
    if (!next) return;
    viewport.current?.scrollTo(
      next.anchor.x * zoom - next.cursor.x,
      next.anchor.y * zoom - next.cursor.y,
    );
    pinch.current = null;
  }, [zoom]);

  useEffect(() => {
    const view = viewport.current;
    if (!view) return;
    function wheel(event: WheelEvent) {
      // Chromium and Firefox send trackpad pinches as Ctrl+wheel.
      if (!event.ctrlKey || !view) return;
      event.preventDefault();
      const delta =
        event.deltaY *
        (event.deltaMode === 1
          ? 16
          : event.deltaMode === 2
            ? view.clientHeight
            : 1);
      const originScale = renderedZoom.current;
      const previousScale = pinch.current?.scale ?? originScale;
      const scale = clampZoom(previousScale * Math.exp(-delta / 180));
      if (scale === previousScale) return;
      if (scale === originScale) {
        pinch.current = null;
        setZoom(scale);
        return;
      }
      const bounds = view.getBoundingClientRect();
      const cursor = {
        x: event.clientX - bounds.left - view.clientLeft,
        y: event.clientY - bounds.top - view.clientTop,
      };
      pinch.current = {
        scale,
        cursor,
        anchor: {
          x: (view.scrollLeft + cursor.x) / originScale,
          y: (view.scrollTop + cursor.y) / originScale,
        },
      };
      setZoom(scale);
    }
    view.addEventListener("wheel", wheel, { passive: false });
    return () => view.removeEventListener("wheel", wheel);
  }, [ready]);

  function initialContent(revision: Revision): Content {
    const linked = [
      ...new Set(
        revision.edges.flatMap((edge) => [
          edge.source_camera_id,
          edge.target_camera_id,
        ]),
      ),
    ];
    const layout = Object.keys(revision.layout).length
      ? revision.layout
      : Object.fromEntries(linked.map((id, index) => [id, gridPoint(index)]));
    return { layout, edges: revision.edges };
  }

  useEffect(() => {
    const abort = { cancelled: false };
    Promise.all([
      request<Registry>("/v2/sites/" + site),
      request<Revision>(url),
      request<HistoryEntry[]>(url + "/history"),
      request<SavedDraft | null>(url + "/draft"),
      request<SearchMap>(url + "/search"),
    ])
      .then(([info, revision, revisions, saved, preference]) => {
        if (abort.cancelled) return;
        loaded.current = true;
        setRegistry(info);
        setPublished(revision);
        setHistory(revisions);
        setSavedDraft(saved);
        setSearchMap(preference);
        let recovery: RecoveryDraft | null = null;
        try {
          recovery = JSON.parse(
            window.sessionStorage.getItem(storageKey) ??
              (!saved ? window.localStorage.getItem(storageKey) : null) ??
              "null",
          );
        } catch {
          setMessage("The local draft could not be loaded.");
        }
        setDraftVersion(recovery?.version ?? saved?.version ?? 0);
        setBase(recovery?.base ?? saved?.base_revision ?? revision.revision);
        setContent(recovery?.content ??
          (saved ? { edges: saved.edges, layout: saved.layout } : initialContent(revision)));
      })
      .catch((reason) => {
        if (!abort.cancelled) setError(String(reason));
      });
    return () => {
      abort.cancelled = true;
    };
  }, [site, storageKey, url]);

  useEffect(() => {
    if (!content || !published) return;
    try {
      if (savedDraft?.version === draftVersion && savedDraft.base_revision === base &&
          contentKey(savedDraft) === contentKey(content)) {
        window.sessionStorage.removeItem(storageKey);
        return;
      }
      window.sessionStorage.setItem(
        storageKey,
        JSON.stringify({ base, content, version: draftVersion }),
      );
    } catch {
      setMessage("This browser cannot save the draft locally.");
    }
  }, [base, content, draftVersion, published, savedDraft, storageKey]);

  useEffect(() => {
    if (!workspaceActive || !loaded.current) return;
    let live = true;
    Promise.all([
      request<Revision>(url),
      request<HistoryEntry[]>(url + "/history"),
      request<Registry>("/v2/sites/" + site),
      request<SearchMap>(url + "/search"),
    ])
      .then(([revision, revisions, info, preference]) => {
        if (!live) return;
        setRegistry(info);
        setPublished(previous => previous && previous.revision > revision.revision ? previous : revision);
        setHistory(previous => previous.length > revisions.length ? previous : revisions);
        setSearchMap(previous => previous && previous.version > preference.version ? previous : preference);
      })
      .catch(reason => { if (live) setError(String(reason)); });
    return () => { live = false; };
  }, [workspaceActive, url, site]);

  if (!content || !published || !registry)
    return (
      <>
        <h1>Camera map</h1>
        <p role={error ? "alert" : "status"}>
          {error || "Loading camera map…"}
        </p>
      </>
    );

  const draft = content;
  const cameras = registry.cameras;
  const currentRevision = published;
  const name = (id: string) =>
    cameras.find((camera) => camera.id === id)?.name ?? "Unknown camera";
  const placeName = (id: string | null) =>
    registry.locations.find((place) => place.id === id)?.name ?? "Unassigned";
  const stale = base !== currentRevision.revision;
  const targetRevision = searchRevision ?? currentRevision.revision;
  const matchesSaved = Boolean(
    savedDraft && savedDraft.base_revision === base &&
    contentKey(savedDraft) === contentKey(draft),
  );
  const draftConflict = draftVersion !== (savedDraft?.version ?? 0);
  const changes = contentKey(draft) !== contentKey(currentRevision);
  const requestBody = { expected_revision: base, edges: draft.edges, layout: draft.layout };

  function edit(next: Content) {
    setUndo((previous) => [...previous.slice(-49), draft]);
    setRedo([]);
    setContent(next);
    setReview(undefined);
    setError("");
    setMessage("");
  }

  function resetSelection() {
    selectEdge(undefined);
    setFormVersion((version) => version + 1);
    setReview(undefined);
  }

  function placeCamera(id: string) {
    const point = openPosition(draft.layout);
    edit({ ...draft, layout: { ...draft.layout, [id]: point } });
    selectCamera(id);
    resetSelection();
    viewport.current?.scrollTo({
      left: Math.max(0, point.x * zoom - 160),
      top: Math.max(0, point.y * zoom - 130),
    });
  }

  function dragPoint(event: PointerEvent<HTMLButtonElement>, move: Drag) {
    return clampPoint({
      x: move.origin.x + (event.clientX - move.start.x) / zoom,
      y: move.origin.y + (event.clientY - move.start.y) / zoom,
    });
  }

  function setPosition(id: string, next: Point) {
    edit({ ...draft, layout: { ...draft.layout, [id]: next } });
  }

  function applyConnection(edge: Edge) {
    if (edge.source_camera_id === edge.target_camera_id) {
      setError("Choose two different cameras.");
      return;
    }
    const layout = { ...draft.layout };
    const from = (layout[edge.source_camera_id] ??= openPosition(layout));
    const to = (layout[edge.target_camera_id] ??= openPosition(layout));
    edit({
      layout,
      edges:
        selectedEdge === undefined
          ? [...draft.edges, edge]
          : draft.edges.map((item, index) =>
              index === selectedEdge ? edge : item,
            ),
    });
    const view = viewport.current;
    if (view) {
      view.scrollTo({
        left: ((from.x + to.x) / 2 + 74) * zoom - view.clientWidth / 2,
        top: ((from.y + to.y) / 2 + 28) * zoom - view.clientHeight / 2,
      });
    }
    selectEdge(selectedEdge ?? draft.edges.length);
    setFormVersion((version) => version + 1);
  }

  function addSuggestion(suggestion: MapSuggestion, run: string) {
    const {
      source_camera_id,
      target_camera_id,
      relationship,
      travel_seconds,
      support,
    } = suggestion;
    if (
      draft.edges.some(
        (edge) =>
          edge.relationship === relationship &&
          ((edge.source_camera_id === source_camera_id &&
            edge.target_camera_id === target_camera_id) ||
            (relationship === "overlap" &&
              edge.source_camera_id === target_camera_id &&
              edge.target_camera_id === source_camera_id)),
      )
    ) {
      return "This connection is already in the draft.";
    }
    const layout = { ...draft.layout };
    layout[source_camera_id] ??= openPosition(layout);
    layout[target_camera_id] ??= openPosition(layout);
    const edge: Edge = {
      source_camera_id,
      target_camera_id,
      relationship,
      travel_seconds,
      uncertainty: "high",
      provenance: "indexed archive suggestion",
      notes: `Experimental map generation run ${run} · ${support} separate time windows.`,
      distance_m: null,
      effective_from: null,
      effective_to: null,
    };
    edit({ layout, edges: [...draft.edges, edge] });
    selectEdge(draft.edges.length);
    setFormVersion((version) => version + 1);
    return "Connection added to the draft. Review changes to publish the map.";
  }

  function loadContent(next: Content, revision: number) {
    setBase(revision);
    setContent({ edges: next.edges, layout: next.layout });
    setUndo([]);
    setRedo([]);
    resetSelection();
  }

  async function reloadLatest() {
    const [revision, revisions, saved] = await Promise.all([
      request<Revision>(url),
      request<HistoryEntry[]>(url + "/history"),
      request<SavedDraft | null>(url + "/draft"),
    ]);
    setPublished(revision);
    loadContent(initialContent(revision), revision.revision);
    setHistory(revisions);
    setSavedDraft(saved);
    setDraftVersion(saved?.version ?? 0);
  }

  async function saveMap() {
    const saved = await request<SavedDraft>(
      url + "/draft",
      {
        expected_version: draftVersion,
        base_revision: base,
        edges: draft.edges,
        layout: draft.layout,
      },
      "PUT",
    );
    setSavedDraft(saved);
    setDraftVersion(saved.version);
    setMessage("Map draft saved.");
  }

  async function applySearchMap(revision: number | null) {
    if (!searchMap) return;
    try {
      const saved = await request<SearchMap>(
        url + "/search",
        { revision, expected_version: searchMap.version },
        "PUT",
      );
      setSearchMap(saved);
      setMessage(revision ? `Search will use map revision ${revision}.` : "Map use is off for new searches.");
    } catch (reason) {
      setSearchMap(await request<SearchMap>(url + "/search").catch(() => searchMap));
      throw reason;
    }
  }

  async function loadSavedDraft() {
    const saved = await request<SavedDraft | null>(url + "/draft");
    if (!saved) {
      setMessage("There is no saved map draft for this site.");
      return;
    }
    setSavedDraft(saved);
    setDraftVersion(saved.version);
    loadContent(saved, saved.base_revision);
    setMessage("Saved map draft loaded.");
  }

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await action();
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  const chosen =
    selectedEdge === undefined ? undefined : draft.edges[selectedEdge];
  const shownPoint = (id: string) =>
    dragged?.id === id ? dragged.point : draft.layout[id];
  const groups = [...new Set(cameras.map((camera) => camera.location_id))].sort(
    (a, b) => placeName(a).localeCompare(placeName(b)),
  );
  const formatEdge = (edge: Edge) =>
    name(edge.source_camera_id) +
    (edge.relationship === "overlap" ? " ↔ " : " → ") +
    name(edge.target_camera_id);

  return (
    <div className="site-map">
      <header className="site-map-header">
        <div>
          <h1>Camera map</h1>
          <p>
            Published revision {currentRevision.revision} · {draft.edges.length}{" "}
            connections in draft
          </p>
          <p>
            {draftConflict
              ? "A newer saved draft is available."
              : matchesSaved
                ? "Draft saved"
                : changes || savedDraft
                  ? "Draft changes are unsaved"
                  : "No draft changes"}
          </p>
        </div>
        <div className="site-map-actions">
          <button
            disabled={busy || matchesSaved || draftConflict}
            onClick={() => void perform(saveMap)}
          >
            Save map
          </button>
          <button
            disabled={busy}
            onClick={() => {
              if (!matchesSaved && (changes || savedDraft) &&
                !window.confirm("Replace your current editor changes with the saved draft?")) return;
              void perform(loadSavedDraft);
            }}
          >
            Load saved draft
          </button>
          <button
            disabled={busy || !undo.length}
            onClick={() => {
              setRedo((previous) => [draft, ...previous]);
              setContent(undo.at(-1));
              setUndo(undo.slice(0, -1));
              resetSelection();
            }}
          >
            <Undo2 size={16} /> Undo
          </button>
          <button
            disabled={busy || !redo.length}
            onClick={() => {
              setUndo((previous) => [...previous, draft]);
              setContent(redo[0]);
              setRedo(redo.slice(1));
              resetSelection();
            }}
          >
            <Redo2 size={16} /> Redo
          </button>
          <button
            className="site-map-primary"
            disabled={busy || stale || !changes}
            onClick={() =>
              void perform(async () =>
                setReview(await request(url + "/validate", requestBody)),
              )
            }
          >
            Review changes
          </button>
        </div>
      </header>
      {error && (
        <p className="site-map-error" role="alert">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {stale && (
        <p role="alert">
          This draft is based on revision {base}. Load the current revision
          before publishing.
        </p>
      )}
      {searchMap && (
        <section className="site-map-review" aria-label="Camera map for search">
          <h2>Camera map for search</h2>
          <p>
            {!searchMap.available
              ? `Revision ${searchMap.revision} is unavailable. Select another published revision or turn map use off.`
              : searchMap.revision
                ? `New searches use published revision ${searchMap.revision}.`
                : "Map use is off for new searches."}
          </p>
          {searchMap.version === 0 && currentRevision.revision > 0 && (
            <p>Earlier versions of PersonReId used the latest published map automatically. Choose a revision here to use it for new searches.</p>
          )}
          {currentRevision.revision > 0 && (
            <div className="site-map-actions">
              <label>
                Published revision{" "}
                <select
                  value={targetRevision}
                  disabled={busy}
                  onChange={(event) => setSearchRevision(Number(event.target.value))}
                >
                  {[...new Set([currentRevision.revision, ...history.map((item) => item.revision)])].map(revision => (
                    <option value={revision} key={revision}>
                      Revision {revision}
                      {revision === currentRevision.revision ? " · latest" : ""}
                      {revision === searchMap.revision ? " · in use" : ""}
                    </option>
                  ))}
                </select>
              </label>
              <button
                disabled={busy || targetRevision === searchMap.revision}
                onClick={() => void perform(() => applySearchMap(targetRevision))}
              >
                Use this map for search
              </button>
            </div>
          )}
          {!currentRevision.revision && <p>Publish a map to make it available for search.</p>}
          {searchMap.revision !== null && (
            <button disabled={busy} onClick={() => void perform(() => applySearchMap(null))}>
              Turn off map for search
            </button>
          )}
        </section>
      )}
      <MapGeneration
        site={site}
        zone={zone}
        cameras={registry.cameras}
        disabled={busy || stale}
        onDraft={addSuggestion}
      />
      <MapUpdates
        site={site}
        zone={zone}
        cameras={registry.cameras}
        disabled={busy || stale}
        onDraft={addSuggestion}
      />
      <details className="site-map-history">
        <summary>Published revisions</summary>
        {history.map((version) => (
          <p key={version.revision}>
            Revision {version.revision} · {version.edge_count} connections{" "}
            <button
              disabled={busy || stale}
              onClick={() =>
                void perform(async () => {
                  const old = await request<Revision>(
                    url + "/revisions/" + version.revision,
                  );
                  edit(initialContent(old));
                  resetSelection();
                  setMessage(
                    "Revision " + version.revision + " loaded as a draft.",
                  );
                })
              }
            >
              Load as draft
            </button>
          </p>
        ))}
        {!history.length && <p>No map published yet.</p>}
        <button
          disabled={busy}
          onClick={() => {
            if (!matchesSaved && changes &&
              !window.confirm("Replace your unsaved changes with the published map?")) return;
            void perform(reloadLatest);
          }}
        >
          Load latest published map
        </button>
      </details>
      {review && (
        <section className="site-map-review" aria-label="Publication preview">
          <h2>Publish map</h2>
          <p>
            {currentRevision.edges.length} published connections →{" "}
            {draft.edges.length} in the draft.{" "}
            {Object.keys(draft.layout).length} cameras placed.
          </p>
          <ul>
            {draft.edges
              .filter(
                (edge) =>
                  !currentRevision.edges.some(
                    (other) => JSON.stringify(other) === JSON.stringify(edge),
                  ),
              )
              .map((edge, index) => (
                <li key={"new-" + index}>Added or edited {formatEdge(edge)}</li>
              ))}
            {currentRevision.edges
              .filter(
                (edge) =>
                  !draft.edges.some(
                    (other) => JSON.stringify(other) === JSON.stringify(edge),
                  ),
              )
              .map((edge, index) => (
                <li key={"old-" + index}>
                  Removed or replaced {formatEdge(edge)}
                </li>
              ))}
          </ul>
          {review.warnings
            .filter((warning) => warning.code !== "camera_without_links")
            .map((warning, index) => (
              <p key={index}>
                {warning.source_camera_id && name(warning.source_camera_id)} →{" "}
                {warning.target_camera_id && name(warning.target_camera_id)}.{" "}
                {warning.message}
              </p>
            ))}
          <div className="site-map-actions">
            <button
              className="site-map-primary"
              disabled={busy || stale}
              onClick={() =>
                void perform(async () => {
                  const next = await request<Revision>(url, requestBody);
                  await reloadLatest();
                  setMessage("Published revision " + next.revision + ".");
                })
              }
            >
              Publish map
            </button>
            <button disabled={busy} onClick={() => setReview(undefined)}>
              Continue editing
            </button>
          </div>
        </section>
      )}
      <div className="site-map-workspace">
        <aside className="site-map-cameras" aria-label="Camera locations">
          <h2>Cameras</h2>
          {groups.map((location) => (
            <section key={location ?? "unassigned"}>
              <h3>{placeName(location)}</h3>
              {cameras
                .filter((camera) => camera.location_id === location)
                .map((camera) => (
                  <button
                    key={camera.id}
                    disabled={busy}
                    aria-pressed={selectedCamera === camera.id}
                    onClick={() => {
                      if (!draft.layout[camera.id]) {
                        placeCamera(camera.id);
                        return;
                      }
                      const point = draft.layout[camera.id];
                      selectCamera(camera.id);
                      resetSelection();
                      viewport.current?.scrollTo({
                        left: Math.max(0, point.x * zoom - 160),
                        top: Math.max(0, point.y * zoom - 130),
                      });
                    }}
                  >
                    <span>{camera.name}</span>
                    <small>
                      {draft.layout[camera.id] ? "Placed" : "Place on map"}
                    </small>
                  </button>
                ))}
            </section>
          ))}
          {!cameras.length && <p>Add cameras in Setup to draw a map.</p>}
        </aside>
        <section className="site-map-canvas" aria-label="Camera layout">
          <div className="site-map-canvas-bar">
            <p>
              Drag the background to pan or pinch to zoom. Drag a camera or use
              its arrow keys to move it.
            </p>
            <div className="site-map-actions">
              <button
                aria-label="Zoom out"
                disabled={zoom <= MIN_ZOOM}
                onClick={() => setZoom((value) => clampZoom(value - 0.1))}
              >
                <Minus size={16} />
              </button>
              <button
                aria-label="Reset map zoom"
                onClick={() => {
                  setZoom(0.8);
                  viewport.current?.scrollTo(0, 0);
                }}
              >
                {Math.round(zoom * 100)}%
              </button>
              <button
                aria-label="Zoom in"
                disabled={zoom >= MAX_ZOOM}
                onClick={() => setZoom((value) => clampZoom(value + 0.1))}
              >
                <Plus size={16} />
              </button>
            </div>
          </div>
          <div
            className="site-map-viewport"
            ref={viewport}
            onPointerDown={(event) => {
              if (
                (event.target as Element).closest("button") ||
                event.button !== 0
              )
                return;
              pan.current = {
                x: event.clientX,
                y: event.clientY,
                left: event.currentTarget.scrollLeft,
                top: event.currentTarget.scrollTop,
              };
              event.currentTarget.setPointerCapture(event.pointerId);
            }}
            onPointerMove={(event) => {
              const start = pan.current;
              if (start)
                event.currentTarget.scrollTo(
                  start.left + start.x - event.clientX,
                  start.top + start.y - event.clientY,
                );
            }}
            onLostPointerCapture={() => {
              pan.current = null;
            }}
          >
            <div
              className="site-map-surface"
              style={{ width: 1600 * zoom, height: 1040 * zoom }}
            >
              <div
                className="site-map-board"
                style={{ transform: "scale(" + zoom + ")" }}
              >
                <svg
                  className="site-map-lines"
                  width="1600"
                  height="1040"
                  aria-hidden="true"
                >
                  <defs>
                    <marker
                      id="site-map-arrow"
                      markerUnits="userSpaceOnUse"
                      markerWidth="18"
                      markerHeight="18"
                      refX="17"
                      refY="9"
                      orient="auto"
                    >
                      <path
                        d="M1 1 L17 9 L1 17 Z"
                        className="site-map-arrowhead"
                      />
                    </marker>
                  </defs>
                  {draft.edges.map((edge, index) => {
                    const a = shownPoint(edge.source_camera_id),
                      b = shownPoint(edge.target_camera_id);
                    if (!a || !b || (a.x === b.x && a.y === b.y)) return null;
                    const dx = b.x - a.x,
                      dy = b.y - a.y;
                    const t = Math.min(
                      0.46,
                      1 / Math.max(Math.abs(dx) / 80, Math.abs(dy) / 35),
                    );
                    const length = Math.hypot(dx, dy);
                    const offset = edge.relationship === "transition" ? 9 : 0;
                    const x = 74 - (dy / length) * offset,
                      y = 28 + (dx / length) * offset;
                    const transition = edge.relationship === "transition";
                    const angle = (Math.atan2(dy, dx) * 180) / Math.PI;
                    return (
                      <g key={index}>
                        <line
                          x1={a.x + x + t * dx}
                          y1={a.y + y + t * dy}
                          x2={b.x + x - t * dx}
                          y2={b.y + y - t * dy}
                          className={
                            index === selectedEdge
                              ? "selected"
                              : edge.relationship
                          }
                          strokeDasharray={transition ? undefined : "7 5"}
                          markerEnd={
                            transition ? "url(#site-map-arrow)" : undefined
                          }
                        />
                        {transition && (
                          <g
                            className="site-map-direction"
                            transform={`translate(${(a.x + b.x) / 2 + x} ${(a.y + b.y) / 2 + y}) rotate(${angle})`}
                          >
                            <circle r="15" />
                            <path d="M-7 0 H7 M1 -6 L7 0 L1 6" />
                          </g>
                        )}
                      </g>
                    );
                  })}
                </svg>
                {cameras
                  .filter((camera) => draft.layout[camera.id])
                  .map((camera) => {
                    const point = shownPoint(camera.id);
                    const endpoint =
                      chosen?.relationship === "transition"
                        ? chosen.source_camera_id === camera.id
                          ? "From"
                          : chosen.target_camera_id === camera.id
                            ? "To"
                            : null
                        : null;
                    return (
                      <button
                        key={camera.id}
                        className="site-map-node"
                        aria-pressed={selectedCamera === camera.id}
                        style={{ left: point.x, top: point.y }}
                        disabled={busy}
                        onClick={() => {
                          selectCamera(camera.id);
                          resetSelection();
                        }}
                        onPointerDown={(event) => {
                          if (event.button !== 0) return;
                          drag.current = {
                            id: camera.id,
                            origin: point,
                            start: { x: event.clientX, y: event.clientY },
                          };
                          event.currentTarget.setPointerCapture(
                            event.pointerId,
                          );
                        }}
                        onPointerMove={(event) => {
                          if (drag.current?.id === camera.id)
                            setDragged({
                              id: camera.id,
                              point: dragPoint(event, drag.current),
                            });
                        }}
                        onPointerUp={(event) => {
                          if (drag.current?.id !== camera.id) return;
                          const next = dragPoint(event, drag.current);
                          if (
                            next.x !== drag.current.origin.x ||
                            next.y !== drag.current.origin.y
                          )
                            setPosition(camera.id, next);
                        }}
                        onLostPointerCapture={() => {
                          drag.current = null;
                          setDragged(undefined);
                        }}
                        onKeyDown={(event) => {
                          const x =
                            event.key === "ArrowRight"
                              ? 16
                              : event.key === "ArrowLeft"
                                ? -16
                                : 0;
                          const y =
                            event.key === "ArrowDown"
                              ? 16
                              : event.key === "ArrowUp"
                                ? -16
                                : 0;
                          if (x || y) {
                            event.preventDefault();
                            setPosition(
                              camera.id,
                              clampPoint({ x: point.x + x, y: point.y + y }),
                            );
                          }
                        }}
                      >
                        {endpoint && (
                          <span className="site-map-endpoint">{endpoint}</span>
                        )}
                        <Camera size={18} />
                        <span>
                          {camera.name}
                          <small>{placeName(camera.location_id)}</small>
                        </span>
                      </button>
                    );
                  })}
              </div>
            </div>
          </div>
          <p className="site-map-legend">
            Solid arrows show directed transitions. Dashed lines show
            overlapping views. Diagram positions have no physical scale.
          </p>
        </section>
        <aside className="site-map-inspector">
          <h2>Connections</h2>
          <div className="site-map-connection-list">
            {draft.edges.map((edge, index) => (
              <button
                key={index}
                aria-pressed={selectedEdge === index}
                disabled={busy}
                onClick={() => {
                  selectEdge(index);
                  setFormVersion((version) => version + 1);
                }}
              >
                <span>{formatEdge(edge)}</span>
                <small>
                  {edge.relationship === "overlap"
                    ? "Overlap"
                    : edge.travel_seconds
                      ? edge.travel_seconds.join(" / ") + " s"
                      : "Travel time unknown"}
                </small>
              </button>
            ))}
          </div>
          {chosen && (
            <div className="site-map-actions">
              <button disabled={busy} onClick={resetSelection}>
                New connection
              </button>
              <button
                disabled={busy}
                onClick={() => {
                  edit({
                    ...draft,
                    edges: draft.edges.filter(
                      (_, index) => index !== selectedEdge,
                    ),
                  });
                  resetSelection();
                }}
              >
                Remove connection
              </button>
            </div>
          )}
          {cameras.length >= 2 && (
            <ConnectionForm
              key={formVersion}
              cameras={cameras}
              first={selectedCamera}
              edge={chosen}
              onApply={applyConnection}
              disabled={busy}
            />
          )}
          {selectedCamera && draft.layout[selectedCamera] && (
            <button
              disabled={
                busy ||
                draft.edges.some(
                  (edge) =>
                    edge.source_camera_id === selectedCamera ||
                    edge.target_camera_id === selectedCamera,
                )
              }
              onClick={() => {
                const layout = { ...draft.layout };
                delete layout[selectedCamera];
                edit({ ...draft, layout });
                selectCamera("");
              }}
            >
              Unplace {name(selectedCamera)}
            </button>
          )}
        </aside>
      </div>
    </div>
  );
}

import { readJsonStorage, removeStorage, writeStorage } from "./browser-storage";
import { useUnsavedWork, useWorkspaceActive } from "./workspace-active";
import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent,
} from "react";
import { Camera, Minus, Plus, Redo2, Undo2 } from "lucide-react";
import {
  MapGeneration, SuggestionCard, connectionKey, suggestionProtected,
  type MapReviewPolicy, type MapSuggestion,
} from "./map-generation";
import { MapUpdates } from "./map-updates";
import { MapVersions } from "./map-versions";
import "./topology-map.css";

type Point = { x: number; y: number };
type Entry = { id: string; name: string };
type Registry = {
  cameras: (Entry & { location_id: string | null })[];
  locations: (Entry & { parent_id: string | null })[];
};
export type Edge = {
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
export type Revision = Content & { revision: number };
type EditSnapshot = { content: Content; base: number };
type SuggestionReview = { original: MapSuggestion; edge: MapSuggestion; run: string };
type SavedDraft = Content & { version: number; base_revision: number };
type RecoveryDraft = { base: number; content: Content; version?: number };
type SearchMap = { revision: number | null; version: number; available: boolean };
export type HistoryEntry = {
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

function autoArrangeLayout(cameras: Entry[], edges: Edge[]): Content["layout"] {
  const ids = cameras.map((camera) => camera.id);
  const outgoing = new Map<string, string[]>();
  const indegree = new Map<string, number>();
  for (const id of ids) {
    outgoing.set(id, []);
    indegree.set(id, 0);
  }
  for (const edge of edges) {
    if (!outgoing.has(edge.source_camera_id) || !outgoing.has(edge.target_camera_id)) continue;
    outgoing.get(edge.source_camera_id)!.push(edge.target_camera_id);
    if (edge.relationship === "transition") {
      indegree.set(edge.target_camera_id, (indegree.get(edge.target_camera_id) ?? 0) + 1);
    } else {
      outgoing.get(edge.target_camera_id)!.push(edge.source_camera_id);
    }
  }
  const linked = new Set(edges.flatMap((edge) => [edge.source_camera_id, edge.target_camera_id]));
  const layer = new Map<string, number>();
  const queue = ids.filter((id) => linked.has(id) && (indegree.get(id) ?? 0) === 0);
  if (!queue.length) {
    const first = ids.find((id) => linked.has(id));
    if (first) queue.push(first);
  }
  for (const id of queue) layer.set(id, 0);
  let head = 0;
  while (head < queue.length) {
    const cur = queue[head++];
    const nextLayer = (layer.get(cur) ?? 0) + 1;
    for (const target of outgoing.get(cur) ?? []) {
      if (!layer.has(target)) {
        layer.set(target, nextLayer);
        queue.push(target);
      }
    }
  }
  for (const id of ids) {
    if (linked.has(id) && !layer.has(id)) layer.set(id, 0);
  }
  const buckets = new Map<number, string[]>();
  for (const [id, depth] of layer.entries()) {
    const list = buckets.get(depth) ?? [];
    list.push(id);
    buckets.set(depth, list);
  }
  const layout: Content["layout"] = {};
  const maxDepth = Math.max(0, ...buckets.keys());
  const stepX = maxDepth > 0 ? Math.min(250, Math.floor((1440 - 70) / maxDepth)) : 250;
  let maxRow = 0;
  for (const [depth, list] of buckets.entries()) {
    list.forEach((id, row) => {
      maxRow = Math.max(maxRow, row + 1);
      layout[id] = clampPoint({ x: 70 + depth * stepX, y: 65 + row * 125 });
    });
  }
  const unlinked = ids.filter((id) => !linked.has(id));
  const startY = buckets.size > 0 ? Math.min(820, 65 + (maxRow + 0.5) * 125) : 65;
  unlinked.forEach((id, index) => {
    layout[id] = clampPoint({
      x: 70 + (index % 5) * 240,
      y: startY + Math.floor(index / 5) * 120,
    });
  });
  return layout;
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
  second,
  disabled,
  onApply,
}: {
  cameras: Entry[];
  edge?: Edge;
  first: string;
  second?: string;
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
            defaultValue={edge?.target_camera_id ?? second ?? ""}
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
        <small className="site-map-guide-note">
          {kind === "overlap"
            ? "Overlapping views: both cameras see the same area at once, so no travel time is used."
            : "One-way walk from From camera to To camera (e.g., 10 / 20 / 40 s for fastest / typical / slowest)."}
        </small>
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
        <details>
          <summary>Advanced relationship details</summary>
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
            <textarea name="notes" maxLength={1000} defaultValue={edge?.notes ?? ""} />
          </label>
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
  const arrowId = useId();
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
  const [undo, setUndo] = useState<EditSnapshot[]>([]);
  const [redo, setRedo] = useState<EditSnapshot[]>([]);
  const [selectedCamera, selectCamera] = useState("");
  const [connectMode, setConnectMode] = useState(false);
  const [connectTo, setConnectTo] = useState("");
  const [layoutPreview, setLayoutPreview] = useState<Content["layout"] | null>(null);
  const [selectedEdge, selectEdge] = useState<number>();
  const [formVersion, setFormVersion] = useState(0);
  const [review, setReview] = useState<Validation>();
  const [policy, setPolicy] = useState<MapReviewPolicy>({ rejected: [], protected: [] });
  const [suggestion, setSuggestion] = useState<SuggestionReview>();
  const [cameraQuery, setCameraQuery] = useState("");
  const [neighbourFocus, setNeighbourFocus] = useState("");
  const [listOnly, setListOnly] = useState(false);
  const [tool, setTool] = useState<"once" | "updates" | "versions">();
  const toolTrigger = useRef<HTMLButtonElement | null>(null);
  const toolClose = useRef<HTMLButtonElement>(null);
  const toolId = useId();
  const toolLabels = { once: "Suggest once", updates: "Keep suggesting", versions: "Version history" } as const;
  const inspector = useRef<HTMLElement>(null);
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
  const savedScroll = useRef<[number, number]>([0, 0]);
  const renderedZoom = useRef(zoom);
  useLayoutEffect(() => {
    const view = viewport.current;
    if (!view || !workspaceActive) return;
    if (savedScroll.current[0] || savedScroll.current[1]) {
      view.scrollTo(savedScroll.current[0], savedScroll.current[1]);
    }
  }, [workspaceActive]);
  useEffect(() => {
    const view = viewport.current;
    if (!view) return;
    const track = () => {
      if (workspaceActive) savedScroll.current = [view.scrollLeft, view.scrollTop];
    };
    view.addEventListener("scroll", track, { passive: true });
    return () => view.removeEventListener("scroll", track);
  }, [workspaceActive]);
  const pinch = useRef<{ scale: number; anchor: Point; cursor: Point } | null>(
    null,
  );
  const ready = Boolean(content && published && registry);

  useEffect(() => {
    if (!tool || !workspaceActive) return;
    function dismiss(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented || document.querySelector("dialog[open]")) return;
      event.preventDefault();
      closeTool();
    }
    document.addEventListener("keydown", dismiss);
    return () => document.removeEventListener("keydown", dismiss);
  }, [tool, workspaceActive]);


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
      request<MapReviewPolicy>(url + "/updates"),
    ])
      .then(([info, revision, revisions, saved, preference, reviewPolicy]) => {
        if (abort.cancelled) return;
        loaded.current = true;
        setRegistry(info);
        setPublished(revision);
        setHistory(revisions);
        setSavedDraft(saved);
        setSearchMap(preference);
        setPolicy(reviewPolicy);
        let recovery: RecoveryDraft | null = null;
        const sessionRecovery = readJsonStorage<RecoveryDraft>("session", storageKey);
        const localRecovery =
          !saved && !sessionRecovery.value && !sessionRecovery.corrupt
            ? readJsonStorage<RecoveryDraft>("local", storageKey)
            : { value: null, corrupt: false };
        if (sessionRecovery.corrupt || localRecovery.corrupt) {
          setMessage("The local draft could not be loaded.");
          removeStorage("session", storageKey);
          removeStorage("local", storageKey);
        } else {
          recovery = sessionRecovery.value ?? localRecovery.value;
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
    if (savedDraft?.version === draftVersion && savedDraft.base_revision === base &&
        contentKey(savedDraft) === contentKey(content)) {
      removeStorage("session", storageKey);
      return;
    }
    writeStorage(
      "session",
      storageKey,
      JSON.stringify({ base, content, version: draftVersion }),
    );
  }, [base, content, draftVersion, published, savedDraft, storageKey]);

  useEffect(() => {
    if (!workspaceActive || !loaded.current) return;
    let live = true;
    Promise.all([
      request<Revision>(url),
      request<HistoryEntry[]>(url + "/history"),
      request<Registry>("/v2/sites/" + site),
      request<SearchMap>(url + "/search"),
      request<MapReviewPolicy>(url + "/updates"),
    ])
      .then(([revision, revisions, info, preference, reviewPolicy]) => {
        if (!live) return;
        setRegistry(info);
        setPublished(previous => previous && previous.revision > revision.revision ? previous : revision);
        setHistory(previous => previous.length > revisions.length ? previous : revisions);
        setSearchMap(previous => previous && previous.version > preference.version ? previous : preference);
        setPolicy(reviewPolicy);
      })
      .catch(reason => { if (live) setError(String(reason)); });
    return () => { live = false; };
  }, [workspaceActive, url, site]);

  const mapChanges = Boolean(content && published && contentKey(content) !== contentKey(published));
  const mapMatchesSaved = Boolean(
    content && savedDraft && savedDraft.base_revision === base &&
    contentKey(savedDraft) === contentKey(content),
  );
  useUnsavedWork("camera-map", mapChanges && !mapMatchesSaved ? "Camera map edits" : null);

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
  const placeName = (id: string | null) =>
    registry.locations.find((place) => place.id === id)?.name ?? "Unassigned";
  const labelledCameras = cameras.map((camera) => {
    const peers = cameras.filter((other) => other.name === camera.name);
    if (peers.length < 2) return camera;
    const place = placeName(camera.location_id);
    const duplicateLocation = peers.filter((other) => placeName(other.location_id) === place).length > 1;
    return {...camera, name: `${camera.name} · ${place}${duplicateLocation ? ` · ${camera.id.slice(0, 8)}` : ""}`};
  });
  const name = (id: string) =>
    labelledCameras.find((camera) => camera.id === id)?.name ?? "Unknown camera";
  const stale = base !== currentRevision.revision;
  const targetRevision = searchRevision ?? currentRevision.revision;
  const matchesSaved = Boolean(
    savedDraft && savedDraft.base_revision === base &&
    contentKey(savedDraft) === contentKey(draft),
  );
  const draftConflict = draftVersion !== (savedDraft?.version ?? 0);
  const changes = contentKey(draft) !== contentKey(currentRevision);
  const hasUnsaved = !matchesSaved && changes;
  const requestBody = { expected_revision: base, edges: draft.edges, layout: draft.layout };

  function edit(next: Content) {
    setUndo((previous) => [...previous.slice(-49), {content: draft, base}]);
    setRedo([]);
    setContent(next);
    setReview(undefined);
    setError("");
    setMessage("");
  }

  function resetSelection() {
    setSuggestion(undefined);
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

  function addSuggestion(reviewed: SuggestionReview) {
    const { edge: suggestion, original, run } = reviewed;
    const {
      source_camera_id,
      target_camera_id,
      relationship,
      travel_seconds,
      support,
    } = suggestion;
    if (draft.edges.some((edge) => connectionKey(edge) === connectionKey(suggestion))) {
      setMessage("This connection is already in the draft.");
      return;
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
      notes: `Suggestion check ${run} · ${support} separate time windows.` +
        (suggestion.source_camera_id !== original.source_camera_id ? " Direction corrected by operator." : ""),
      distance_m: null,
      effective_from: null,
      effective_to: null,
    };
    edit({ layout, edges: [...draft.edges, edge] });
    setSuggestion(undefined);
    selectEdge(draft.edges.length);
    setFormVersion((version) => version + 1);
    setMessage("Connection added to the draft.");
  }

  function focusArea(points: Point[]) {
    if (!points.length) return;
    requestAnimationFrame(() => {
      const view = viewport.current;
      if (!view?.clientWidth) return;
      const left = Math.min(...points.map((point) => point.x));
      const top = Math.min(...points.map((point) => point.y));
      const right = Math.max(...points.map((point) => point.x)) + 148;
      const bottom = Math.max(...points.map((point) => point.y)) + 56;
      const scale = clampZoom(Math.min(
        MAX_ZOOM, (view.clientWidth - 48) / (right - left),
        (view.clientHeight - 48) / (bottom - top),
      ));
      const anchor = { x: (left + right) / 2, y: (top + bottom) / 2 };
      const cursor = { x: view.clientWidth / 2, y: view.clientHeight / 2 };
      if (scale === renderedZoom.current) {
        view.scrollTo(anchor.x * scale - cursor.x, anchor.y * scale - cursor.y);
      } else {
        pinch.current = { scale, anchor, cursor };
        setZoom(scale);
      }
    });
  }

  function evidencePositions(edge: MapSuggestion) {
    const layout = { ...draft.layout };
    for (const id of [edge.source_camera_id, edge.target_camera_id]) layout[id] ??= openPosition(layout);
    return layout;
  }

  function closeTool() {
    setTool(undefined);
    toolTrigger.current?.focus();
  }


  function reviewSuggestion(edge: MapSuggestion, run: string) {
    setTool(undefined);
    selectEdge(undefined);
    setSuggestion({ original: edge, edge, run });
    setListOnly(false);
    setNeighbourFocus("");
    const layout = evidencePositions(edge);
    focusArea([layout[edge.source_camera_id], layout[edge.target_camera_id]]);
    requestAnimationFrame(() => {
      inspector.current?.focus({ preventScroll: true });
      inspector.current?.scrollIntoView({ block: "nearest" });
    });
  }

  async function setDecision(key: string, kind: "rejected" | "protected", value: boolean) {
    const [relationship, source_camera_id, target_camera_id] = key.split(":");
    setPolicy(await request<MapReviewPolicy>(url + "/updates/decision",
      { relationship, source_camera_id, target_camera_id, [kind]: value }, "PUT"));
    if (kind === "rejected" && value) setSuggestion(undefined);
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
  const evidenceLayout = suggestion ? evidencePositions(suggestion.edge) : {};
  const shownPoint = (id: string) =>
    dragged?.id === id ? dragged.point : layoutPreview?.[id] ?? draft.layout[id] ?? evidenceLayout[id];
  const visibleCameras = cameras.filter((camera) => {
    const value = `${camera.name} ${placeName(camera.location_id)}`.toLowerCase();
    return value.includes(cameraQuery.trim().toLowerCase());
  });
  const nearbyIds = new Set(neighbourFocus ? [
    neighbourFocus,
    ...draft.edges.flatMap((edge) => edge.source_camera_id === neighbourFocus
      ? [edge.target_camera_id]
      : edge.target_camera_id === neighbourFocus ? [edge.source_camera_id] : []),
  ] : []);
  const groups = [...new Set(cameras.map((camera) => camera.location_id))].sort(
    (a, b) => placeName(a).localeCompare(placeName(b)),
  );
  const formatEdge = (edge: Edge) =>
    name(edge.source_camera_id) +
    (edge.relationship === "overlap" ? " ↔ " : " → ") +
    name(edge.target_camera_id);
  const protectedSuggestion = suggestion && suggestionProtected(suggestion.edge, policy);
  const duplicateSuggestion = suggestion && draft.edges.some((edge) => connectionKey(edge) === connectionKey(suggestion.edge));
  const overlappingSuggestion = suggestion && draft.edges.filter((edge) =>
    [edge.source_camera_id, edge.target_camera_id].includes(suggestion.edge.source_camera_id) &&
    [edge.source_camera_id, edge.target_camera_id].includes(suggestion.edge.target_camera_id));
  const reversedSuggestion = suggestion && suggestion.edge.source_camera_id !== suggestion.original.source_camera_id;
  const publishedKeys = currentRevision.edges.map(connectionKey);
  const draftedKeys = draft.edges.map(connectionKey);
  const placedCount = cameras.filter((camera) => Boolean(draft.layout[camera.id])).length;
  const showGuide = cameras.length >= 2 && (!currentRevision.revision || !draft.edges.length);

  function handleCameraPick(id: string) {
    if (connectMode && selectedCamera && selectedCamera !== id) {
      setConnectTo(id);
      selectEdge(undefined);
      setSuggestion(undefined);
      setFormVersion((version) => version + 1);
      setConnectMode(false);
      setMessage(`Selected ${name(selectedCamera)} → ${name(id)}. Review travel time and click Add connection.`);
      requestAnimationFrame(() => inspector.current?.focus({ preventScroll: true }));
      return;
    }
    selectCamera(id);
    setConnectTo("");
    resetSelection();
  }

  return (
    <main className="site-map">
      <header className="site-map-header">
        <div>
          <h1>Camera map</h1>
          {searchMap && <strong role="status">
            {!searchMap.available ? "Search map unavailable"
              : searchMap.revision ? `Active search map · Version ${searchMap.revision}`
              : "Search map off"}
          </strong>}
          <p>
            {currentRevision.revision ? `Published revision ${currentRevision.revision}` : "No published map"} ·{" "}
            {draft.edges.length} connections in draft
          </p>
          <p>
            {draftConflict
              ? "A newer saved draft is available."
              : matchesSaved
                ? "Draft saved"
                : hasUnsaved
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
              if (hasUnsaved &&
                !window.confirm("Replace your current editor changes with the saved draft?")) return;
              void perform(loadSavedDraft);
            }}
          >
            Load saved draft
          </button>
          <button
            disabled={busy || !undo.length}
            onClick={() => {
              const previous = undo.at(-1)!;
              setRedo((entries) => [{content: draft, base}, ...entries]);
              setContent(previous.content);
              setBase(previous.base);
              setUndo(undo.slice(0, -1));
              resetSelection();
            }}
          >
            <Undo2 size={16} /> Undo
          </button>
          <button
            disabled={busy || !redo.length}
            onClick={() => {
              setUndo((previous) => [...previous, {content: draft, base}]);
              setContent(redo[0].content);
              setBase(redo[0].base);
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
            <div className="site-map-actions site-map-activation">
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
          {!currentRevision.revision && <p>Publish a map to make it available for search. Publishing does not automatically turn on map use.</p>}
          {currentRevision.revision > 0 && targetRevision === searchMap.revision && (
            <p className="site-map-guide-note">Revision {targetRevision} is already active for new searches.</p>
          )}
          {searchMap.revision !== null && (
            <button disabled={busy} onClick={() => void perform(() => applySearchMap(null))}>
              Turn off map for search
            </button>
          )}
        </section>
      )}
      {showGuide && !review && (
        <section className="site-map-guide" aria-label="First-time map setup">
          <h2>Set up your camera map</h2>
          <ol>
            <li data-done={placedCount >= 2}>
              <strong>1. Place cameras</strong> ({placedCount} of {cameras.length} placed) — click a camera on the left or drag it on the grid.
            </li>
            <li data-done={draft.edges.length > 0}>
              <strong>2. Connect cameras</strong> ({draft.edges.length} in draft) — use <em>Connect two cameras</em> or the Connections list.
            </li>
            <li data-done={currentRevision.revision > 0}>
              <strong>3. Review &amp; publish</strong> — publishing saves a version without changing search until you enable <em>Use this map for search</em>.
            </li>
          </ol>
        </section>
      )}
      {layoutPreview && (
        <section className="site-map-review" aria-label="Auto-arrange preview">
          <h2>Auto-arrange preview</h2>
          <p>Previewing arranged positions for {Object.keys(layoutPreview).length} cameras. Your draft has not changed yet.</p>
          <div className="site-map-actions">
            <button className="site-map-primary" onClick={() => {
              edit({ ...draft, layout: layoutPreview });
              setLayoutPreview(null);
              focusArea(Object.values(layoutPreview));
              setMessage("Applied arranged layout. Use Undo to revert.");
            }}>Apply layout</button>
            <button onClick={() => setLayoutPreview(null)}>Cancel preview</button>
          </div>
        </section>
      )}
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
      <div className="site-map-tool-groups">
        <div className="site-map-tool-group" role="group" aria-label="Build map">
          <span className="site-map-group-label">Build map</span>
          <div className="map-navigation site-map-actions" aria-label="Map navigation">
            <button aria-pressed={!listOnly} onClick={() => setListOnly(false)}>Diagram view</button>
            <button aria-pressed={listOnly} onClick={() => setListOnly(true)}>List view</button>
            {cameras.length >= 2 && (
              <button
                type="button"
                aria-pressed={connectMode}
                disabled={busy}
                onClick={() => {
                  const next = !connectMode;
                  setConnectMode(next);
                  setConnectTo("");
                  setMessage(next
                    ? (selectedCamera
                        ? `Select the destination camera to connect from ${name(selectedCamera)}.`
                        : "Select the starting camera, then select the destination camera.")
                    : "");
                }}
              >
                {connectMode ? "Cancel connect" : "Connect two cameras"}
              </button>
            )}
            <button hidden={listOnly} disabled={!Object.keys(draft.layout).length}
              onClick={() => {
                setNeighbourFocus("");
                focusArea(Object.values(layoutPreview ?? draft.layout));
              }}>Fit map to view</button>
            <button hidden={listOnly} disabled={!selectedCamera || !draft.layout[selectedCamera]}
              aria-pressed={Boolean(neighbourFocus)}
              onClick={() => {
                if (neighbourFocus) {
                  setNeighbourFocus("");
                  focusArea(Object.values(draft.layout));
                  return;
                }
                const neighbours = draft.edges.flatMap((edge) => edge.source_camera_id === selectedCamera
                  ? [edge.target_camera_id] : edge.target_camera_id === selectedCamera ? [edge.source_camera_id] : []);
                setNeighbourFocus(selectedCamera);
                focusArea([selectedCamera, ...neighbours].map((id) => draft.layout[id]).filter(Boolean));
              }}>
              {neighbourFocus ? "Show all cameras" : "Focus neighbours"}
            </button>
            <button hidden={listOnly} disabled={busy || !cameras.length}
              onClick={() => {
                const arranged = autoArrangeLayout(cameras, draft.edges);
                setLayoutPreview(arranged);
                focusArea(Object.values(arranged));
              }}>Auto-arrange</button>
          </div>
        </div>
        <div className="site-map-tool-group" role="group" aria-label="Suggestions">
          <span className="site-map-group-label">Suggestions</span>
          <div className="map-tools site-map-actions" role="group" aria-label="Suggestion tools">
            {(["once", "updates"] as const).map((key) => (
              <button key={key} type="button" aria-expanded={tool === key} aria-controls={toolId}
                onClick={(event) => {
                  toolTrigger.current = event.currentTarget;
                  if (tool === key) closeTool();
                  else {
                    setTool(key);
                    requestAnimationFrame(() => toolClose.current?.focus({ preventScroll: true }));
                  }
                }}>{toolLabels[key]}</button>
            ))}
          </div>
        </div>
        <div className="site-map-tool-group" role="group" aria-label="Versions">
          <span className="site-map-group-label">Versions</span>
          <div className="map-tools site-map-actions" role="group" aria-label="Version tools">
            <button type="button" aria-expanded={tool === "versions"} aria-controls={toolId}
              onClick={(event) => {
                toolTrigger.current = event.currentTarget;
                if (tool === "versions") closeTool();
                else {
                  setTool("versions");
                  requestAnimationFrame(() => toolClose.current?.focus({ preventScroll: true }));
                }
              }}>{toolLabels.versions}</button>
          </div>
        </div>
      </div>
      <div className={`site-map-workspace${tool ? " map-tools-open" : ""}`}>
        <aside className="site-map-cameras" aria-label="Camera locations">
          <h2>Cameras</h2>
          <label className="map-camera-finder">Find a camera
            <input type="search" value={cameraQuery} placeholder="Camera or location"
              onChange={(event) => setCameraQuery(event.target.value)} />
          </label>
          {groups.map((location) => (
            visibleCameras.some((camera) => camera.location_id === location) &&
            <section key={location ?? "unassigned"}>
              <h3>{placeName(location)}</h3>
              {visibleCameras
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
                      handleCameraPick(camera.id);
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
          {cameras.length > 0 && !visibleCameras.length && <p>No matching cameras.</p>}
        </aside>
        <section className="site-map-canvas" aria-label="Camera layout" hidden={listOnly}>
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
                      id={arrowId}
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
                  {[...draft.edges, ...(suggestion ? [suggestion.edge] : [])].map((edge, index) => {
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
                    const overlay = index === draft.edges.length;
                    const faded = nearbyIds.size > 0 && !(nearbyIds.has(edge.source_camera_id) && nearbyIds.has(edge.target_camera_id));
                    const angle = (Math.atan2(dy, dx) * 180) / Math.PI;
                    return (
                      <g key={index} className={overlay ? "map-evidence-arrow" : faded ? "map-dimmed" : undefined}>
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
                          strokeDasharray={transition && !overlay ? undefined : "7 5"}
                          markerEnd={
                            transition ? `url(#${arrowId})` : undefined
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
                {suggestion && [suggestion.edge.source_camera_id, suggestion.edge.target_camera_id]
                  .filter((id) => !draft.layout[id]).map((id) => (
                    <div className="map-evidence-camera" key={id}
                      style={{left: evidenceLayout[id].x, top: evidenceLayout[id].y}}>
                      <Camera size={17} /> {name(id)}
                    </div>
                  ))}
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
                        className={`site-map-node${nearbyIds.size && !nearbyIds.has(camera.id) ? " map-dimmed" : ""}`}
                        aria-pressed={selectedCamera === camera.id}
                        style={{ left: point.x, top: point.y }}
                        disabled={busy}
                        onClick={() => handleCameraPick(camera.id)}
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
            {suggestion && " The highlighted arrow shows the suggestion under review."}
          </p>
        </section>
        <section id={toolId} className="site-map-tool-panel" aria-label={tool ? toolLabels[tool] : "Map tools"} hidden={!tool}>
          <header>
            <h2>{tool ? toolLabels[tool] : ""}</h2>
            <button ref={toolClose} type="button" onClick={closeTool} aria-label="Close map panel">Close</button>
          </header>
          <div className="site-map-tool-content">
            <div hidden={tool !== "once"}>
              <MapGeneration
                opened={tool === "once"}
                site={site}
                zone={zone}
                cameras={labelledCameras}
                policy={policy}
                published={publishedKeys}
                drafted={draftedKeys}
                onReview={reviewSuggestion}
              />
            </div>
            <div hidden={tool !== "updates"}>
              <MapUpdates
                open={tool === "updates"}
                site={site}
                zone={zone}
                cameras={labelledCameras}
                policy={policy}
                drafted={draftedKeys}
                onReview={reviewSuggestion}
              />
              {(policy.protected.length > 0 || policy.rejected.length > 0) && (
                <details className="site-map-history">
                  <summary>Suggestion decisions</summary>
                  {(["protected", "rejected"] as const).flatMap((kind) => policy[kind].map((key) => {
                    const [relationship, from, to] = key.split(":");
                    return <p key={kind + key}>
                      {name(from)} {relationship === "overlap" ? "↔" : "→"} {name(to)}{" "}
                      <span className="ops-pill">{kind === "protected" ? "Protected" : "Rejected"}</span>{" "}
                      <button disabled={busy} onClick={() => void perform(() => setDecision(key, kind, false))}>
                        {kind === "protected" ? "Remove protection" : "Restore for review"}
                      </button>
                    </p>;
                  }))}
                </details>
              )}
            </div>
            <div hidden={tool !== "versions"}>
              <MapVersions
                history={history} latest={currentRevision} active={searchMap?.revision ?? null}
                zone={zone} busy={busy} formatEdge={formatEdge} name={name}
                read={(revision) => request<Revision>(url + "/revisions/" + revision)}
                restore={(revision) => {
                  if (hasUnsaved && !window.confirm("Replace your unsaved draft changes with this published revision? You can undo the restore.")) return;
                  closeTool();
                  edit(initialContent(revision));
                  setBase(currentRevision.revision);
                  setNeighbourFocus("");
                  resetSelection();
                  setMessage(`Revision ${revision.revision} restored into the draft.`);
                }}
                loadLatest={() => {
                  if (hasUnsaved && !window.confirm("Replace your unsaved changes with the latest published map?")) return;
                  void perform(reloadLatest);
                }}
              />
            </div>
          </div>
        </section>
        <aside className="site-map-inspector" hidden={!!tool} ref={inspector} tabIndex={-1}
          aria-label={suggestion ? "Review suggestion" : "Map connections"}>
          {suggestion && (
            <section className="map-suggestion-review" aria-label="Selected suggestion">
              <h2>Review suggestion</h2>
              <SuggestionCard site={site} zone={zone} name={name} runId={suggestion.run} suggestion={suggestion.original}>
                {reversedSuggestion && <p>Proposed direction {name(suggestion.edge.source_camera_id)} → {name(suggestion.edge.target_camera_id)}. Enter travel times in the draft if you have evidence for this direction.</p>}
                {protectedSuggestion && <p>This camera pair has a protected manual connection.</p>}
                {duplicateSuggestion && <p>This connection is already in the draft.</p>}
                {!duplicateSuggestion && !protectedSuggestion && Boolean(overlappingSuggestion?.length) &&
                  <p>{overlappingSuggestion!.length} existing connection(s) between these cameras. Accepting adds a separate connection.</p>}
                <div className="site-map-actions">
                  {suggestion.edge.relationship === "transition" && (
                    <button disabled={busy} onClick={() => {
                      const next = reversedSuggestion ? suggestion.original : {
                        ...suggestion.edge,
                        source_camera_id: suggestion.edge.target_camera_id,
                        target_camera_id: suggestion.edge.source_camera_id,
                        travel_seconds: null,
                      };
                      setSuggestion({ ...suggestion, edge: next });
                    }}>{reversedSuggestion ? "Use suggested direction" : "Reverse direction"}</button>
                  )}
                  <button className="site-map-primary" disabled={busy || stale || protectedSuggestion || duplicateSuggestion}
                    onClick={() => void perform(async () => {
                      const currentPolicy = await request<MapReviewPolicy>(url + "/updates");
                      setPolicy(currentPolicy);
                      if (suggestionProtected(suggestion.edge, currentPolicy) ||
                          currentPolicy.rejected.includes(connectionKey(suggestion.original))) {
                        throw new Error("This suggestion is protected or rejected. Review the current decisions.");
                      }
                      addSuggestion(suggestion);
                    })}>Accept into draft</button>
                  <button disabled={busy} onClick={() => void perform(() =>
                    setDecision(connectionKey(suggestion.original), "rejected", true))}>Reject suggestion</button>
                  <button onClick={() => setSuggestion(undefined)}>Close review</button>
                </div>
              </SuggestionCard>
            </section>
          )}
          <h2>Connections</h2>
          <div className="site-map-connection-list">
            {draft.edges.map((edge, index) => (
              <button
                key={index}
                aria-pressed={selectedEdge === index}
                disabled={busy}
                onClick={() => {
                  selectEdge(index);
                  setSuggestion(undefined);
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
              {chosen.provenance !== "indexed archive suggestion" && (
                <button disabled={busy} aria-pressed={policy.protected.includes(connectionKey(chosen))}
                  onClick={() => void perform(() => setDecision(connectionKey(chosen), "protected",
                    !policy.protected.includes(connectionKey(chosen))))}>
                  {policy.protected.includes(connectionKey(chosen)) ? "Remove protection" : "Protect manual link"}
                </button>
              )}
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
          {!suggestion && cameras.length >= 2 && (
            <ConnectionForm
              key={formVersion}
              cameras={labelledCameras}
              first={selectedCamera}
              second={connectTo}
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
    </main>
  );
}

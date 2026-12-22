import { useState, useRef, useEffect, type FormEvent } from "react";
import {
  UploadCloud,
  ArrowLeft,
  Trash2,
  FolderOpen,
  Plus,
  RefreshCw,
  X,
  Save,
  Clock3,
} from "lucide-react";
import "./sessions.css";

type Header = {
  id: string;
  name: string;
  revision: number;
  start: string;
  timezone: string;
};
type Media = {
  id: string;
  original_name: string;
  width: number;
  height: number;
  duration_us: number;
  fps: string;
  time_base: string;
  bytes: number;
  sha256: string;
};
type Camera = {
  id: string;
  camera: number;
  name: string;
  offset_us: number;
  media: Media;
};
type Draft = Header & { cameras: Camera[] };
type Pending = { file: File; key: string; progress: number; error?: string };
const base = "/v1/sessions";
function message(code: number, data?: { detail?: string | { msg: string }[] }) {
  if (code === 413) return "Recording exceeds the upload size limit.";
  if (Array.isArray(data?.detail))
    return data.detail.map((v) => v.msg).join(". ");
  return data?.detail || "Transfer failed. Check the connection and retry.";
}
async function request<T>(
  path: string,
  method = "GET",
  data?: unknown,
): Promise<T> {
  const r = await fetch(base + path, {
    method,
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (r.status === 204) return undefined as T;
  const result = await r.json().catch(() => null);
  if (!r.ok || !result) throw Error(message(r.status, result));
  return result;
}
function send(
  draft: Draft,
  entry: Pending,
  xhr: XMLHttpRequest,
  onProgress: (n: number) => void,
) {
  const slot = Array.from({ length: 8 }, (_, i) => i).find(
    (i) => !draft.cameras.some((c) => c.camera === i),
  );
  if (slot === undefined) throw Error("Eight cameras already added.");
  let name = "Camera " + String(slot).padStart(2, "0");
  while (draft.cameras.some((c) => c.name.toLowerCase() === name.toLowerCase()))
    name += " new";
  const query = new URLSearchParams({
    filename: entry.file.name,
    name,
    revision: String(draft.revision),
  });
  return new Promise<Draft>((resolve, reject) => {
    xhr.open("PUT", base + "/" + draft.id + "/media/" + slot + "?" + query);
    xhr.responseType = "json";
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable)
        onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () =>
      xhr.status === 201
        ? resolve(xhr.response)
        : reject(Error(message(xhr.status, xhr.response)));
    xhr.onerror = () =>
      reject(
        Error("Connection lost. Reload the draft to check what was saved."),
      );
    xhr.onabort = () => reject(Error("Upload cancelled."));
    xhr.send(entry.file);
  });
}
function Clip({ url, label }: { url: string; label: string }) {
  const [failed, setFailed] = useState(false);
  return failed ? (
    <p className="clipFallback">Browser preview unavailable for this codec.</p>
  ) : (
    <video
      src={url}
      aria-label={label}
      controls
      preload="metadata"
      playsInline
      onError={() => setFailed(true)}
    />
  );
}
function localTime() {
  const now = new Date();
  return new Date(now.valueOf() - now.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 19);
}

export function Sessions({ leave }: { leave: () => void }) {
  const [drafts, list] = useState<Header[]>([]);
  const [draft, set] = useState<Draft>();
  const [reload, resetFields] = useState(0);
  const [pending, queue] = useState<Pending[]>([]);
  const [working, work] = useState(false);
  const [starting, begin] = useState(false);
  const busy = working || starting;
  const [dirty, edit] = useState(false);
  const [error, fail] = useState("");
  const [note, notify] = useState("");
  const [active, mark] = useState("");
  const [drag, hover] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const current = useRef<XMLHttpRequest | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const [initial] = useState(localTime);
  function refresh() {
    return request<Header[]>("").then(list);
  }
  useEffect(() => {
    refresh().catch((e) => fail(e.message));
    return () => current.current?.abort();
  }, []);
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    if (working || dirty || pending.length)
      window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [working, dirty, pending.length]);
  async function action(fn: () => Promise<void>) {
    work(true);
    fail("");
    notify("");
    try {
      await fn();
      await refresh();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      work(false);
    }
  }
  function confirmLeave() {
    return (
      (!dirty && !pending.length) ||
      window.confirm(
        "Leave unsaved edits and queued files? Uploaded recordings will remain in the session.",
      )
    );
  }
  function open(id: string) {
    if (!confirmLeave()) return;
    action(async () => {
      set(id ? await request<Draft>("/" + id) : undefined);
      resetFields((value) => value + 1);
      queue([]);
      edit(false);
    });
  }
  function add(files: FileList | null) {
    hover(false);
    if (!files?.length || busy) return;
    fail("");
    notify("");
    if (files.length + pending.length + (draft?.cameras.length || 0) > 8) {
      fail("A session can contain up to eight cameras.");
      return;
    }
    const next = Array.from(files);
    if (next.some((f) => !f.size || !/[.](mp4|mov|avi|mkv)$/i.test(f.name))) {
      fail("Select non-empty MP4, MOV, AVI or MKV recordings.");
      return;
    }
    queue((items) => [
      ...items,
      ...next.map((file) => ({ file, key: crypto.randomUUID(), progress: 0 })),
    ]);
  }
  async function persist() {
    const data = new FormData(form.current!);
    const header = {
      name: data.get("name"),
      start: data.get("start"),
      timezone: data.get("timezone"),
    };
    const cameras = draft?.cameras.map((c) => ({
      id: c.id,
      name: data.get("name" + c.id),
      offset_us: Math.round(Number(data.get("offset" + c.id)) * 1e6),
    }));
    const next = draft
      ? await request<Draft>("/" + draft.id, "PUT", {
          ...header,
          revision: draft.revision,
          cameras,
        })
      : await request<Draft>("", "POST", header);
    set(next);
    edit(false);
    return next;
  }
  function save(e: FormEvent) {
    e.preventDefault();
    action(async () => {
      let next = draft && !dirty ? draft : await persist();
      let failures = 0;
      for (const item of pending) {
        const patch = (values: Partial<Pending>) =>
          queue((items) =>
            items.map((r) => (r.key === item.key ? { ...r, ...values } : r)),
          );
        mark(item.key);
        patch({ error: undefined, progress: 0 });
        try {
          current.current = new XMLHttpRequest();
          next = await send(next, item, current.current, (n) =>
            patch({ progress: n }),
          );
          set(next);
          queue((items) => items.filter((r) => r.key !== item.key));
        } catch (ex) {
          failures++;
          patch({ error: (ex as Error).message });
        } finally {
          mark("");
          current.current = null;
        }
      }
      if (failures)
        fail(
          "Some files need attention. Remove them or retry the remaining uploads.",
        );
      else notify("Session saved. Recordings are ready for review.");
    });
  }
  async function start() {
    if (!draft || busy || dirty || pending.length || starting) return;
    if (
      !window.confirm(
        "Start processing? This locks recordings and timing for this run.",
      )
    )
      return;
    begin(true);
    try {
      const run = await request<{ id: string }>(
        "/" + draft.id + "/start",
        "POST",
        { revision: draft.revision },
      );
      location.assign("/?run=" + run.id);
    } catch (e) {
      begin(false);
      fail((e as Error).message);
    }
  }
  function remove(c: Camera) {
    if (
      !draft ||
      !window.confirm(
        "Permanently remove " + c.media.original_name + " from this draft?",
      )
    )
      return;
    action(async () =>
      set(
        await request<Draft>(
          "/" +
            draft.id +
            "/media/" +
            c.media.id +
            "?revision=" +
            draft.revision,
          "DELETE",
        ),
      ),
    );
  }
  function discard() {
    if (
      !draft ||
      !window.confirm("Delete this empty draft and its timing history?")
    )
      return;
    action(async () => {
      await request("/" + draft.id + "?revision=" + draft.revision, "DELETE");
      set(undefined);
      edit(false);
    });
  }
  return (
    <main className="wrap sessions">
      <button
        className="back"
        disabled={busy}
        onClick={() => {
          if (confirmLeave()) leave();
        }}
      >
        <ArrowLeft />
        Back to cameras
      </button>
      <div className="sessionHead">
        <div>
          <h1>{draft ? "Recording session" : "Upload camera videos"}</h1>
          <p>One recording per camera · Up to eight cameras</p>
        </div>
        <div className="draftChoice">
          <FolderOpen />
          <select
            aria-label="Saved drafts"
            disabled={busy}
            value={draft?.id || ""}
            onChange={(e) => open(e.target.value)}
          >
            <option value="">New recording session</option>
            {drafts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} · {d.start.replace("T", " ")} · v{d.revision}
              </option>
            ))}
          </select>
          <button
            type="button"
            aria-label="Reload drafts"
            disabled={busy}
            onClick={() => open(draft?.id || "")}
          >
            <RefreshCw />
          </button>
        </div>
      </div>
      {error && (
        <p className="warning" role="alert">
          {error}
        </p>
      )}
      {note && (
        <p role="status" className="saved">
          {note}
        </p>
      )}
      <form onSubmit={save} ref={form} key={(draft?.id || "new") + reload}>
        <fieldset
          className="sessionFields"
          disabled={busy}
          onChange={() => {
            edit(true);
            notify("");
          }}
        >
          <label>
            Session name
            <input
              name="name"
              placeholder="North campus"
              required
              maxLength={80}
              defaultValue={draft?.name}
            />
          </label>
          <label>
            Recording start
            <input
              name="start"
              type="datetime-local"
              step="1"
              required
              defaultValue={draft?.start || initial}
            />
          </label>
          <label>
            Time zone
            <select
              name="timezone"
              defaultValue={
                draft?.timezone ||
                Intl.DateTimeFormat().resolvedOptions().timeZone
              }
            >
              {[
                ...new Set([
                  "UTC",
                  draft?.timezone ||
                    Intl.DateTimeFormat().resolvedOptions().timeZone,
                  ...Intl.supportedValuesOf("timeZone"),
                ]),
              ].map((zone) => (
                <option key={zone}>{zone}</option>
              ))}
            </select>
          </label>
        </fieldset>
        <input
          type="file"
          ref={input}
          hidden
          multiple
          accept=".mp4,.mov,.mkv,.avi"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          disabled={busy}
          className={"drop " + (drag ? "hovering" : "")}
          onClick={() => input.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            hover(true);
          }}
          onDragLeave={() => hover(false)}
          onDrop={(e) => {
            e.preventDefault();
            add(e.dataTransfer.files);
          }}
        >
          <UploadCloud />
          <b>Drop videos here or browse files</b>
          <small>MP4, MOV, AVI or MKV · Up to 2 GiB per video</small>
        </button>
        {pending.map((item) => (
          <div key={item.key} className="queued">
            <div>
              <b>{item.file.name}</b>
              <p>
                {(item.file.size / 1048576).toFixed(2)} MiB ·{" "}
                {item.key === active
                  ? item.progress === 100
                    ? "Checking video"
                    : item.progress + "%"
                  : "Queued"}
              </p>
              {active === item.key && (
                <progress max="100" value={item.progress} />
              )}
              {item.error && <p className="problem">{item.error}</p>}
            </div>
            {active === item.key ? (
              <button type="button" onClick={() => current.current?.abort()}>
                Cancel transfer
              </button>
            ) : (
              <button
                type="button"
                disabled={busy}
                aria-label={"Remove " + item.file.name}
                onClick={() =>
                  queue((items) => items.filter((r) => r.key !== item.key))
                }
              >
                <X />
              </button>
            )}
          </div>
        ))}
        {draft && draft.cameras.length > 0 && (
          <>
            <h2>
              <Clock3 />
              Camera timing
            </h2>
            <p>
              Enter seconds relative to the recording start. Positive values
              mean a later start. Save edits before removing a recording.
            </p>
            {draft.cameras.map((c) => (
              <div className="recording" key={c.id}>
                <Clip
                  url={base + "/" + draft.id + "/media/" + c.media.id}
                  label={c.name}
                />
                <div>
                  <b>{c.media.original_name}</b>
                  <p>
                    {c.media.width} × {c.media.height} ·{" "}
                    {(c.media.duration_us / 1e6).toFixed(2)} s · {c.media.fps}{" "}
                    fps
                  </p>
                  <fieldset
                    disabled={busy}
                    onChange={() => {
                      edit(true);
                      notify("");
                    }}
                  >
                    <label>
                      Camera name
                      <input
                        name={"name" + c.id}
                        defaultValue={c.name}
                        required
                        maxLength={80}
                      />
                    </label>
                    <label>
                      Offset (seconds)
                      <input
                        name={"offset" + c.id}
                        type="number"
                        required
                        step="0.000001"
                        min="-86400"
                        max="86400"
                        defaultValue={c.offset_us / 1e6}
                      />
                    </label>
                  </fieldset>
                </div>
                <button
                  type="button"
                  aria-label={"Remove " + c.name}
                  disabled={busy || dirty}
                  onClick={() => remove(c)}
                >
                  <Trash2 />
                </button>
              </div>
            ))}
          </>
        )}
        <div className="actions">
          <button
            className="solid"
            disabled={busy || (!pending.length && !!draft && !dirty)}
          >
            {pending.length ? <Plus /> : <Save />}
            {busy
              ? "Saving…"
              : pending.length
                ? pending.some((i) => i.error)
                  ? "Retry remaining uploads"
                  : "Upload " +
                    pending.length +
                    " recording" +
                    (pending.length === 1 ? "" : "s")
                : "Save session"}
          </button>
          {draft && (
            <small>
              Draft · Revision {draft.revision} · Processing has not started
            </small>
          )}
          {!!draft?.cameras.length && (
            <button
              className="solid"
              type="button"
              disabled={busy || dirty || !!pending.length}
              onClick={start}
            >
              {starting ? "Registering…" : "Start processing"}
            </button>
          )}
          {draft && !pending.length && !draft.cameras.length && (
            <button type="button" disabled={busy} onClick={discard}>
              Delete empty draft
            </button>
          )}
        </div>
      </form>
    </main>
  );
}

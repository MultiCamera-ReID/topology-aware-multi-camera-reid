import { useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronDown, Layers, Pencil } from "lucide-react";
import { defaultName } from "./recordings";
import type { Run } from "./src";

const key = (r: Run) => "scout.recordingName." + r.id;
function title(r: Run) {
  try {
    return localStorage.getItem(key(r)) || defaultName(r);
  } catch {
    return defaultName(r);
  }
}
function label(r: Run) {
  const count = r.payload.sources.length;
  return title(r) + " · " + count + (count === 1 ? " camera" : " cameras");
}
export function RecordingPicker({
  list,
  run,
  choose,
  search = false,
}: {
  list: Run[];
  run: Run;
  choose: (id: string) => void;
  search?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, edit] = useState("");
  const [error, fail] = useState("");
  function save(reset = false) {
    const value = reset ? defaultName(run) : name.trim();
    if (!value) return fail("Enter a recording name.");
    if (
      !reset &&
      list.some(
        (r) =>
          r.id !== run.id && title(r).toLowerCase() === value.toLowerCase(),
      )
    )
      return fail("Choose a distinct name for this recording.");
    try {
      if (reset) localStorage.removeItem(key(run));
      else localStorage.setItem(key(run), value);
      dialog.current?.close();
      edit("");
    } catch {
      fail("Browser storage is unavailable. Allow site storage to save names.");
    }
  }
  return (
    <div className="record-pick">
      <label className="selector">
        <Layers />
        <select
          aria-label={search ? "Recording" : "Recording session"}
          value={run.id}
          onChange={(e) => choose(e.target.value)}
        >
          {list.map((r) => (
            <option key={r.id} value={r.id}>
              {label(r)}
            </option>
          ))}
        </select>
        <ChevronDown />
      </label>
      <button
        type="button"
        className="rename"
        title="Rename recording"
        aria-label="Rename recording"
        onClick={() => {
          edit(title(run));
          fail("");
          dialog.current?.showModal();
        }}
      >
        <Pencil />
      </button>
      {createPortal(
        <dialog
          className="rename-dialog"
          ref={dialog}
          aria-label="Rename recording"
        >
          <form
            onSubmit={(e) => {
              e.stopPropagation();
              e.preventDefault();
              save();
            }}
          >
            <h2>Rename recording</h2>
            <label>
              Recording name
              <input
                required
                maxLength={60}
                value={name}
                onChange={(e) => edit(e.target.value)}
                onFocus={(e) => e.target.select()}
              />
            </label>
            <p>Saved in this browser for Cameras and Person Search.</p>
            {error && <p role="alert">{error}</p>}
            <div className="flex flex-wrap gap-3">
              <button type="button" onClick={() => save(true)}>
                Reset name
              </button>
              <button type="button" onClick={() => dialog.current?.close()}>
                Cancel
              </button>
              <button className="solid">Save name</button>
            </div>
          </form>
        </dialog>,
        document.body,
      )}
    </div>
  );
}

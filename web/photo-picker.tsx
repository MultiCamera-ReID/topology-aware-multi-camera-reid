import { useEffect, useId, useRef, useState, type PointerEvent } from "react";
import { ImagePlus, Crop, X } from "lucide-react";
import { useWorkspaceActive } from "./workspace-active";
import { SearchPhoto, type PhotoBox } from "./search-photo";
import "./photo-picker.css";

type Source = { url: string; width: number; height: number };
export const inputLabel = (mode?: string) =>
  mode === "combined" ? "Image + text" : mode === "image" ? "Image" : "Text";

function boxArea(box: PhotoBox) {
  return Math.max(1, (box[2] - box[0]) * (box[3] - box[1]));
}

function boxesOverlap(a: PhotoBox, b: PhotoBox) {
  return Math.min(a[2], b[2]) > Math.max(a[0], b[0]) &&
    Math.min(a[3], b[3]) > Math.max(a[1], b[1]);
}

function style(box: PhotoBox, source: Source, zIndex?: number) {
  const [x, y, r, b] = box;
  return {
    left: (x / source.width) * 100 + "%",
    top: (y / source.height) * 100 + "%",
    width: ((r - x) / source.width) * 100 + "%",
    height: ((b - y) / source.height) * 100 + "%",
    ...(zIndex !== undefined ? { zIndex } : {}),
  };
}

export function usePhotoPicker(
  photo: SearchPhoto,
  busy: boolean,
  invalidate: () => void,
  clearOrigin?: () => void,
) {
  const active = useWorkspaceActive();
  const file = useRef<HTMLInputElement>(null);
  const photoFile = useRef<File | undefined>(undefined);
  const generation = useRef(0);
  const playbackSource = useRef(false);
  const [source, show] = useState<Source>();
  const [preview, setPreview] = useState<number>();
  const pinned = useRef<HTMLButtonElement | null>(null);
  const confirm = useRef<HTMLButtonElement>(null);
  const cropButton = useRef<HTMLButtonElement>(null);
  const cancelButton = useRef<HTMLButtonElement>(null);
  const previewClip = useId();
  const [boxes, detect] = useState<PhotoBox[]>([]);
  const [chosen, choose] = useState<PhotoBox>();
  const [manual, crop] = useState<PhotoBox>();
  const [progress, report] = useState("");
  const [issue, warn] = useState("");
  const origin = useRef<number[]>([]);
  useEffect(
    () => () => {
      if (source) URL.revokeObjectURL(source.url);
    },
    [source?.url],
  );
  useEffect(() => {
    const clear = () => {
      generation.current++;
      photo.clear();
    };
    window.addEventListener("pagehide", clear);
    return () => {
      window.removeEventListener("pagehide", clear);
      clear();
    };
  }, [photo]);

  useEffect(() => {
    if (!active) return;
    const paste = (e: ClipboardEvent) => {
      if (e.defaultPrevented || busy || document.querySelector("dialog[open]"))
        return;
      const item = e.clipboardData?.files[0];
      if (item) {
        e.preventDefault();
        void attach(item);
      }
    };
    window.addEventListener("paste", paste);
    return () => window.removeEventListener("paste", paste);
  });
  function remove(keepOrigin = false, notify = true) {
    playbackSource.current = keepOrigin;
    if (!keepOrigin) clearOrigin?.();
    generation.current++;
    photo.clear();
    photoFile.current = undefined;
    show(undefined);
    detect([]);
    pinned.current = null;
    setPreview(undefined);
    choose(undefined);
    crop(undefined);
    report("");
    warn("");
    if (notify) invalidate();
  }
  async function attach(item?: File, playback = false) {
    if (!item || busy) return;
    if (
      !["image/png", "image/jpeg", "image/webp"].includes(item.type) ||
      !item.size ||
      item.size > 8388608
    ) {
      invalidate();
      warn("Choose a JPEG, PNG or WebP photo up to 8 MiB.");
      return;
    }
    remove(playback);
    photoFile.current = item;
    const index = generation.current;
    report("Finding people…");
    const image = new Image();
    image.src = URL.createObjectURL(item);
    try {
      await image.decode();
      if (index !== generation.current) {
        URL.revokeObjectURL(image.src);
        return;
      }
      if (image.naturalWidth * image.naturalHeight > 16000000)
        throw Error("Choose a photo up to 16 megapixels.");
    } catch (error) {
      URL.revokeObjectURL(image.src);
      if (index === generation.current) {
        report("");
        warn(
          error instanceof DOMException
            ? "Cannot read this photo. Choose another file."
            : String(error),
        );
      }
      return;
    }
    const src = {
      url: image.src,
      width: image.naturalWidth,
      height: image.naturalHeight,
    };
    show(src);
    try {
      const result = await photo.detect(item);
      if (index !== generation.current) return;
      show({ ...src, width: result.width, height: result.height });
      detect(result.boxes);
      report("");
      if (result.boxes.length === 1) await select(result.boxes[0]);
      else if (!result.boxes.length)
        warn("No person detected. Crop manually or use a single-person photo.");
    } catch (error) {
      if (index === generation.current) {
        report("");
        warn(String(error).replace(/^Error: /, ""));
      }
    }
  }
  async function select(box: PhotoBox) {
    pinned.current = null;
    setPreview(undefined);
    const index = ++generation.current;
    invalidate();
    report("Selecting person…");
    warn("");
    choose(undefined);
    try {
      await photo.select(box);
      if (index === generation.current) {
        choose(box);
        crop(undefined);
      }
    } catch (error) {
      if (index === generation.current)
        warn(String(error).replace(/^Error: /, ""));
    } finally {
      if (index === generation.current) report("");
    }
  }
  function point(e: PointerEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    return [
      Math.max(
        0,
        Math.min(
          source!.width,
          Math.round(((e.clientX - rect.left) / rect.width) * source!.width),
        ),
      ),
      Math.max(
        0,
        Math.min(
          source!.height,
          Math.round(((e.clientY - rect.top) / rect.height) * source!.height),
        ),
      ),
    ];
  }
  function cancelPreview() {
    const origin = pinned.current;
    pinned.current = null;
    origin?.focus();
    setPreview(undefined);
  }
  function cancelCrop() {
    crop(undefined);
    requestAnimationFrame(() => cropButton.current?.focus());
  }
  function previewActions(index: number) {
    return {
      onPointerEnter: (event: React.PointerEvent) => {
        if (!pinned.current && event.pointerType !== "touch") setPreview(index);
      },
      onFocus: () => {
        pinned.current = null;
        setPreview(index);
      },
      onClick: (event: React.MouseEvent<HTMLButtonElement>) => {
        // Keep the preview stable as the pointer crosses other boxes.
        pinned.current = event.currentTarget;
        setPreview(index);
        requestAnimationFrame(() => confirm.current?.focus());
      },
    };
  }
  const overlappingIndices = new Set<number>();
  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      if (boxesOverlap(boxes[i], boxes[j])) {
        overlappingIndices.add(i);
        overlappingIndices.add(j);
      }
    }
  }
  const areaOrder = boxes
    .map((box, index) => ({ index, area: boxArea(box) }))
    .sort((a, b) => b.area - a.area)
    .reduce((map, entry, rank) => map.set(entry.index, rank + 1), new Map<number, number>());
  const detail = preview === undefined ? undefined : boxes[preview];
  const thumbnail = source && !manual && chosen && (
    <svg
      className="person-thumbnail"
      role="img"
      aria-label="Selected person"
      viewBox={[
        chosen[0],
        chosen[1],
        chosen[2] - chosen[0],
        chosen[3] - chosen[1],
      ].join(" ")}
      preserveAspectRatio="xMidYMid slice"
    >
      <image href={source.url} width={source.width} height={source.height} />
    </svg>
  );
  const trigger = (
    <button
      type="button"
      disabled={busy}
      className="filter-action"
      onClick={() => file.current?.click()}
    >
      <ImagePlus size={17} aria-hidden="true" />{" "}
      {source ? "Change image" : "Share image"}
    </button>
  );
  const panel = (
    <>
      <input
        hidden
        type="file"
        ref={file}
        aria-label="Choose file"
        accept="image/jpeg,image/png,image/webp"
        onChange={(e) => {
          void attach(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      {!source && !progress && (
        <small>
          You can also paste or drop a photo (JPEG, PNG or WebP, up to 8 MiB).
        </small>
      )}
      {progress && <p role="status">{progress}</p>}
      {issue && (
        <div role="alert" className="plan-note photo-alert">
          <span>{issue}</span>
          {source && photoFile.current && !chosen && !manual && !progress && !!issue && (
            <button type="button" disabled={busy}
              onClick={() => void attach(photoFile.current, playbackSource.current)}>
              Retry detection
            </button>
          )}
        </div>
      )}
      {source && (
        <fieldset className="photo-picker" disabled={busy} onKeyDown={(event) => {
          if (event.key !== "Escape" || progress || (!manual && preview === undefined)) return;
          event.preventDefault();
          event.stopPropagation();
          if (manual) cancelCrop();
          else cancelPreview();
        }}>
          <div className="photo-tools">
            {thumbnail}
            <strong>
              {manual
                ? "Crop one person"
                : chosen
                  ? "Person selected"
                  : boxes.length > 1
                    ? "Which person?"
                    : "Reference photo"}
            </strong>
            {chosen && !manual && boxes.length > 1 && (
              <button
                type="button"
                onClick={() => {
                  invalidate();
                  choose(undefined);
                }}
              >
                Choose another person
              </button>
            )}
            {manual ? (
              <button type="button" ref={cancelButton} disabled={!!progress} onClick={cancelCrop}>
                Cancel crop
              </button>
            ) : (
              <button
                ref={cropButton}
                type="button"
                disabled={!!progress}
                onClick={() => {
                  invalidate();
                  pinned.current = null;
                  crop(chosen ?? [0, 0, source.width, source.height]);
                  requestAnimationFrame(() => cancelButton.current?.focus());
                }}
              >
                <Crop size={16} /> Crop
              </button>
            )}
            <button type="button" onClick={() => remove()}>
              <X size={16} /> Remove
            </button>
          </div>
          {(!chosen || manual) && !progress && (
            <>
              <small>
                {manual
                  ? "Drag around one person or adjust the four edges."
                  : boxes.length
                    ? "Preview a person or number, then choose Use this person."
                    : "Choose just one person."}
              </small>
              <div className={manual || !boxes.length ? "" : "person-preview-layout"}>
              <div
                className={"person-frame" + (manual ? " cropping" : "")}
                onPointerDown={(e) => {
                  if (!manual || busy) return;
                  origin.current = point(e);
                  e.currentTarget.setPointerCapture(e.pointerId);
                }}
                onPointerMove={(e) => {
                  if (
                    !manual ||
                    !e.currentTarget.hasPointerCapture(e.pointerId)
                  )
                    return;
                  const [x, y] = origin.current,
                    [r, b] = point(e);
                  if (x !== r && y !== b)
                    crop([
                      Math.min(x, r),
                      Math.min(y, b),
                      Math.max(x, r),
                      Math.max(y, b),
                    ]);
                }}
              >
                <img
                  src={source.url}
                  alt="Photo to search with"
                  draggable={false}
                />
                {manual ? (
                  <span
                    className="person-outline"
                    style={style(manual, source)}
                  />
                ) : (
                  boxes.map((box, i) => (
                    <button
                      key={i}
                      type="button"
                      className="person-outline"
                      style={style(box, source, areaOrder.get(i))}
                      aria-label={"Select person " + (i + 1)}
                      data-previewed={preview === i || undefined}
                      {...previewActions(i)}
                    />
                  ))
                )}
              </div>
                {!manual && boxes.length > 0 && (
                  <section className="person-preview-card" aria-label="Enlarged person preview">
                    <div className="person-preview-heading" aria-live="polite">
                      <span>Enlarged preview</span>
                      {detail && <strong>Person {(preview ?? 0) + 1}</strong>}
                      {overlappingIndices.size > 0 && (
                        <small>Overlapping people detected. Confirm the enlarged crop before selecting.</small>
                      )}
                    </div>
                    <div className="person-preview-image">
                      {detail ? <svg role="img" aria-label={"Enlarged crop of person " + ((preview ?? 0) + 1)}
                        viewBox={[detail[0], detail[1], detail[2] - detail[0], detail[3] - detail[1]].join(" ")}>
                        <defs><clipPath id={previewClip}>
                          <rect x={detail[0]} y={detail[1]} width={detail[2] - detail[0]} height={detail[3] - detail[1]} />
                        </clipPath></defs>
                        <image href={source.url} width={source.width} height={source.height}
                          clipPath={`url(#${previewClip})`} />
                      </svg> : <small>Point to a person or choose a number to see them here.</small>}
                    </div>
                    <button type="button" ref={confirm} className="plan-button" disabled={!detail} onClick={() => detail && void select(detail)}>
                      Use this person
                    </button>
                    {detail && <button type="button" className="watch" onClick={cancelPreview}>Cancel preview</button>}
                  </section>
                )}
              </div>
              {!manual && boxes.length > 1 && (
                <div className="photo-numbers" role="group" aria-label="Choose by number">
                  <small>{overlappingIndices.size > 0
                    ? "People in this frame (point or tap a number when boxes overlap)"
                    : "People in this frame"}</small>
                  {boxes.map((_, index) => (
                    <button type="button" key={index} aria-label={"Choose number " + (index + 1)}
                      data-previewed={preview === index || undefined}
                      {...previewActions(index)}>{index + 1}</button>
                  ))}
                </div>
              )}
              {manual && (
                <div className="photo-edges">
                  {["Left", "Top", "Right", "Bottom"].map((label, i) => (
                    <label key={label}>
                      {label}
                      <input
                        type="range"
                        min={i < 2 ? 0 : manual[i - 2] + 1}
                        max={
                          i < 2
                            ? manual[i + 2] - 1
                            : i === 2
                              ? source.width
                              : source.height
                        }
                        value={manual[i]}
                        onChange={(e) => {
                          const next: PhotoBox = [...manual];
                          next[i] = Number(e.target.value);
                          crop(next);
                        }}
                      />
                    </label>
                  ))}
                </div>
              )}
              <div className="photo-tools">
                {manual && (
                  <button
                    type="button"
                    className="plan-button"
                    onClick={() => select(manual)}
                  >
                    Use crop
                  </button>
                )}
                {boxes.length <= 1 && (
                  <button
                    type="button"
                    onClick={() => select([0, 0, source.width, source.height])}
                  >
                    Use full image
                  </button>
                )}
              </div>
            </>
          )}
          <small>
            Used only on this PersonReId server. The selection expires after 15
            minutes idle or one hour total. History saves matches without the
            photo.
          </small>
        </fieldset>
      )}
    </>
  );
  return {
    trigger,
    attachFrame: (item: File) => attach(item, true),
    panel,
    thumbnail,
    remove,
    detach: () => remove(false, false),
    hasSource: !!source,
    ready: !!chosen && !manual,
    blocked: !!progress || (!!source && (!chosen || !!manual)),
    blocker: progress ? progress + " Please wait or remove the photo."
      : manual ? "Use or cancel the crop before reviewing."
      : source && !chosen ? (boxes.length ? "Choose a person and confirm with Use this person, or remove the photo."
        : "Crop one person, use the full image or remove the photo.")
      : "",
    events: {
      onDragOver: (e: React.DragEvent) => e.preventDefault(),
      onDrop: (e: React.DragEvent) => {
        e.preventDefault();
        void attach(e.dataTransfer.files[0]);
      },
    },
  };
}

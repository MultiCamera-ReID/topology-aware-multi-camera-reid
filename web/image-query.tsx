import { useEffect, useRef, useState } from "react";

type Box = [number, number, number, number];
export type Scores = Record<string, number>;

export function ImageQuery({
  id,
  update,
}: {
  id: string;
  update: (s?: Scores) => void;
}) {
  const [photo, show] = useState<ImageBitmap>();
  const [boxes, detect] = useState<Box[]>([]);
  const [crop, select] = useState<Box>();
  const [status, tell] = useState("");
  const [busy, wait] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const start = useRef<number[] | null>(null);
  const current = useRef<AbortController | null>(null);

  useEffect(() => () => photo?.close(), [photo]);
  useEffect(() => () => current.current?.abort(), []);
  useEffect(() => {
    if (!photo || !canvas.current) return;
    const ctx = canvas.current.getContext("2d")!;
    ctx.drawImage(photo, 0, 0);
    ctx.lineWidth = Math.max(photo.width / 150, 2);
    for (const [index, [x, y, r, b]] of (crop ? [crop] : boxes).entries()) {
      ctx.strokeStyle = "black";
      ctx.strokeRect(x, y, r - x, b - y);
      ctx.strokeStyle = "#5eead4";
      ctx.strokeRect(x + ctx.lineWidth, y + ctx.lineWidth, r - x, b - y);
      if (!crop) {
        const label = String(index + 1);
        const size = Math.max(10, photo.width / 18);
        ctx.font = "bold " + size + "px sans-serif";
        ctx.fillStyle = "#0f766e";
        ctx.fillRect(x, y, size * 1.5, size * 1.25);
        ctx.fillStyle = "white";
        ctx.fillText(label, x + size / 5, y + size);
      }
    }
  }, [photo, boxes, crop]);

  async function submit(file?: File) {
    current.current?.abort();
    const request = new AbortController();
    current.current = request;
    wait(true);
    update();
    try {
      let body: Blob;
      if (file) {
        show(undefined);
        detect([]);
        select(undefined);
        tell("Detecting people…");
        if (!/^image\/(png|jpeg|webp)$/.test(file.type) || file.size > 8388608)
          throw Error("Choose a PNG, JPEG or WebP up to 8 MiB.");
        const image = await createImageBitmap(file);
        if (request.signal.aborted) return image.close();
        if (image.width * image.height > 16000000) {
          image.close();
          throw Error("Choose an image under 16 megapixels.");
        }
        show(image);
        body = file;
      } else {
        if (!crop || !photo) return;
        tell("Searching this recording…");
        const [x, y, r, b] = crop;
        const tile = document.createElement("canvas");
        tile.width = r - x;
        tile.height = b - y;
        tile.getContext("2d")!.drawImage(photo, -x, -y);
        body = await new Promise<Blob>((resolve, reject) =>
          tile.toBlob((blob) =>
            blob ? resolve(blob) : reject(Error("Invalid crop")),
          ),
        );
        if (body.size > 8388608) throw Error("Draw a smaller crop.");
      }
      const response = await fetch(
        "/v1/runs/" + id + "/image/" + (file ? "detect" : "search"),
        { method: "POST", body, signal: request.signal, cache: "no-store" },
      );
      const data = await response.json();
      if (request.signal.aborted) return;
      if (!response.ok) throw Error(data.detail || "Image search unavailable.");
      if (file) {
        const found = (data as Box[]).map((box) => box.map(Math.round) as Box);
        detect(found);
        select(found.length === 1 ? found[0] : undefined);
        tell(
          found.length
            ? "Select a person or drag to redraw the crop."
            : "No people detected. Drag to draw a crop.",
        );
      } else {
        update(data);
        show(undefined);
        select(undefined);
        detect([]);
        tell("Image search complete. Query image discarded.");
      }
    } catch (error) {
      if (!request.signal.aborted)
        tell(
          error instanceof SyntaxError
            ? "Image service unavailable."
            : String(error),
        );
    } finally {
      if (!request.signal.aborted) wait(false);
    }
  }

  useEffect(() => {
    function receive(event: ClipboardEvent | DragEvent) {
      if (location.pathname !== "/search") return;
      const files =
        "clipboardData" in event
          ? event.clipboardData?.files
          : event.dataTransfer?.files;
      if (files?.length) {
        event.preventDefault();
        void submit(files[0]);
      }
    }
    window.addEventListener("paste", receive);
    window.addEventListener("drop", receive);
    return () => {
      window.removeEventListener("paste", receive);
      window.removeEventListener("drop", receive);
    };
  });

  return (
    <section className="pv-panel">
      <h2>Search by image</h2>
      <label>
        Paste (Ctrl+V), drop or choose an image
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void submit(file);
            e.target.value = "";
          }}
        />
      </label>
      <p aria-live="polite">{status}</p>
      {photo && (
        <>
          <canvas
            aria-label="Select a detected person or drag to draw a crop"
            ref={canvas}
            width={photo.width}
            height={photo.height}
            style={{ width: "100%", touchAction: "none", cursor: "crosshair" }}
            onPointerDown={(e) => {
              if (busy) return;
              const el = e.currentTarget;
              el.setPointerCapture(e.pointerId);
              start.current = [
                (e.nativeEvent.offsetX * photo.width) / el.clientWidth,
                (e.nativeEvent.offsetY * photo.height) / el.clientHeight,
              ];
            }}
            onPointerCancel={() => (start.current = null)}
            onPointerUp={(e) => {
              if (!start.current) return;
              const [x, y] = start.current;
              start.current = null;
              const r = Math.max(
                0,
                Math.min(
                  photo.width,
                  (e.nativeEvent.offsetX * photo.width) /
                    e.currentTarget.clientWidth,
                ),
              );
              const b = Math.max(
                0,
                Math.min(
                  photo.height,
                  (e.nativeEvent.offsetY * photo.height) /
                    e.currentTarget.clientHeight,
                ),
              );
              if (Math.abs(x - r) > 3 && Math.abs(y - b) > 3)
                select([
                  Math.floor(Math.min(x, r)),
                  Math.floor(Math.min(y, b)),
                  Math.ceil(Math.max(x, r)),
                  Math.ceil(Math.max(y, b)),
                ]);
              else
                select(
                  boxes.find(
                    ([l, t, right, bottom]) =>
                      x >= l && x <= right && y >= t && y <= bottom,
                  ),
                );
            }}
          />
          <div className="pv-row">
            {boxes.map((box, i) => (
              <button
                key={i}
                className="pv-secondary"
                aria-pressed={crop === box}
                disabled={busy}
                onClick={() => select(box)}
              >
                Box {i + 1}
              </button>
            ))}
            <button
              className="pv-secondary"
              disabled={busy}
              onClick={() => select([0, 0, photo.width, photo.height])}
            >
              Full image
            </button>
          </div>
          <button
            className="solid"
            disabled={busy || !crop}
            onClick={() => void submit()}
          >
            Search crop
          </button>
        </>
      )}
      {status && (
        <button
          className="pv-secondary"
          onClick={() => {
            current.current?.abort();
            wait(false);
            show(undefined);
            detect([]);
            select(undefined);
            tell("");
            update();
          }}
        >
          Clear image search
        </button>
      )}
    </section>
  );
}

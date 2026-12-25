import type { Run } from "./src";
import type { Journey } from "./evidence";
import type { Transition } from "./person-map";

const meaning =
  "Cosine measures appearance similarity. Association is a weighted score, not a probability. Identity confidence is unavailable.";
const notice =
  "Recorded sightings belong to a predicted group. Connections are inferred. Gaps contain no recorded sighting. No walking path was observed between cameras.";
export function makeReport(
  run: Run,
  history: Journey,
  links: Transition[],
  name: (camera: number) => string,
  alias: string,
  graphVersion: string,
) {
  const restricted = run.payload.mode !== "video";
  const basis = restricted
    ? "SCOUT camera clock in seconds"
    : "Recording timeline in seconds including camera offsets";
  const access = restricted
    ? "SCOUT · Private academic review and closed demonstrations only"
    : "Private investigation · authorized recipients only";
  const visits = history.timeline.map((v, i) => {
    const t = links[i - 1];
    return {
      visit: i + 1,
      track: v.key,
      camera: v.camera,
      camera_name: name(v.camera),
      start_s: v.start,
      end_s: v.end,
      status: v.status,
      return_visit: history.timeline
        .slice(0, i)
        .some((p) => p.camera === v.camera),
      transition: t
        ? t.uncertain
          ? "uncertain"
          : "inferred"
        : "first sighting",
      from_track: t?.from.key ?? null,
      gap_s: t?.gap == null ? null : Math.max(0, t.gap),
      overlap_s: t?.gap == null ? null : Math.max(0, -t.gap),
      missing_coverage_s: t?.missing ?? null,
      expected_low_s: t?.edge?.seconds?.[0] ?? null,
      expected_mid_s: t?.edge?.seconds?.[1] ?? null,
      expected_high_s: t?.edge?.seconds?.[2] ?? null,
      route_uncertainty: t?.edge?.uncertainty ?? null,
      association_score: t?.decision?.[0] ?? null,
      cosine: t?.cosine ?? null,
      reason: t ? (t.decision?.[1] ?? "no_direct_association") : null,
      action: t?.decision?.[2] ?? null,
      confidence: null,
    };
  });
  return {
    metadata: {
      schema: "journey-v1",
      alias,
      run: run.id,
      identity: history.identity,
      time_basis: basis,
      graph_id: run.graph_id,
      graph_version: graphVersion,
      model_id: run.model_id,
      generated_at: new Date().toISOString(),
      access,
      meaning,
      notice,
    },
    visits,
    associations: (history.links ?? []).map((l) => ({
      from: l.a,
      to: l.b,
      cosine: l.cosine ?? null,
      combined: l.variants.combined ?? null,
    })),
  };
}
export type Report = ReturnType<typeof makeReport>;
type Row = Report["visits"][number];
export function csv(report: Report) {
  const quote = (value: unknown) => {
    let text = String(value ?? "");
    if (typeof value === "string" && /^(?:\s*[=+@-]|[\t\r\n])/.test(text))
      text = "'" + text;
    return '"' + text.replaceAll('"', '""') + '"';
  };
  const rows = report.visits.map((v) => ({ ...report.metadata, ...v }));
  return (
    "\uFEFF" +
    [Object.keys(rows[0]), ...rows.map((r) => Object.values(r))]
      .map((row) => row.map(quote).join(","))
      .join("\r\n") +
    "\r\n"
  );
}
const n = (v: number | null) => (v == null ? "unknown" : v.toFixed(3));
export const title = (v: Row) =>
  v.visit +
  "   " +
  v.camera_name +
  "  (camera " +
  v.camera +
  ")" +
  (v.return_visit ? "  ·  Return" : "");
export const times = (v: Row) => n(v.start_s) + " - " + n(v.end_s) + " s";
export function evidence(v: Row) {
  if (!v.from_track) return ["First recorded sighting"];
  return [
    v.transition.toUpperCase() +
      "   Gap " +
      n(v.gap_s) +
      " s   ·   Overlap " +
      n(v.overlap_s) +
      " s   ·   Missing coverage " +
      n(v.missing_coverage_s) +
      " s",
    "Expected " +
      n(v.expected_low_s) +
      " - " +
      n(v.expected_high_s) +
      " s   ·   " +
      v.reason?.replaceAll("_", " "),
    "Association " +
      n(v.association_score) +
      "   ·   Cosine " +
      n(v.cosine) +
      "   ·   Route uncertainty " +
      (v.route_uncertainty ?? "unavailable"),
  ];
}

type Photo = HTMLImageElement | null;
const ink = "#183344",
  teal = "#096c61",
  amber = "#914308";
type Text = (
  s: string,
  x: number,
  y: number,
  size: number,
  color: string,
  bold?: boolean,
) => void;
type Rect = (x: number, y: number, w: number, h: number, color: string) => void;
// Shared page geometry keeps the PDF and the PNG timeline in the same visit order.
function draw(
  report: Report,
  start: number,
  count: number,
  text: Text,
  rect: Rect,
  photo: (i: number, x: number, y: number) => void,
) {
  const m = report.metadata;
  text("SCOUT   /   INVESTIGATION REPORT", 26, 28, 10, teal, true);
  text(
    "Visits " +
      (start + 1) +
      " - " +
      (start + count) +
      " of " +
      report.visits.length,
    470,
    28,
    10,
    ink,
  );
  text(m.alias, 26, 58, 20, ink, true);
  text(m.access, 26, 79, 10, teal, true);
  text(m.time_basis + "   ·   " + m.generated_at, 26, 97, 10, ink);
  text("Run   " + m.run + "   ·   " + m.graph_version, 26, 114, 9, ink);
  text("Graph   " + m.graph_id, 26, 129, 9, ink);
  text("Model   " + m.model_id, 26, 144, 9, ink);
  text(
    "Recorded visits in start order   /   Dashed connections are inferred",
    26,
    171,
    12,
    teal,
    true,
  );
  report.visits.slice(start, start + count).forEach((v, j) => {
    const y = 188 + j * 113;
    const color = v.transition === "uncertain" ? amber : teal;
    if (j) for (let k = 0; k < 14; k++) rect(34, y - 88 + k * 8, 1.6, 4, color);
    rect(29, y + 10, 12, 12, teal);
    rect(50, y, 520, 105, v.transition === "uncertain" ? "#fff4df" : "#eff7f6");
    text(title(v), 62, y + 20, 12, ink, true);
    text(times(v) + "   ·   " + v.status, 62, y + 37, 10, ink);
    evidence(v).forEach((line, k) =>
      text(line, 62, y + 56 + k * 16, 9, color, k === 0),
    );
    photo(start + j, 495, y + 7);
  });
  const footer = 188 + count * 113;
  text(m.meaning, 26, footer + 16, 9, ink);
  text(
    "Predicted group · Unseen movement is unknown. Missing coverage means no recorded sighting.",
    26,
    footer + 32,
    9,
    ink,
  );
  text("Identity   " + m.identity, 26, footer + 49, 9, teal);
}
function fit(img: HTMLImageElement, x: number, y: number, w = 65, h = 90) {
  const scale = Math.min(w / img.naturalWidth, h / img.naturalHeight);
  const width = scale * img.naturalWidth,
    height = scale * img.naturalHeight;
  return { x: x + (w - width) / 2, y: y + (h - height) / 2, width, height };
}
function canvas(w: number, h: number) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  if (!ctx) throw Error("Canvas unavailable");
  ctx.fillStyle = "white";
  ctx.fillRect(0, 0, w, h);
  return ctx;
}
function font(size: number, bold = false) {
  return (bold ? "bold " : "") + size + "px Arial, sans-serif";
}
export async function png(report: Report, photos: Photo[]) {
  const count = report.visits.length,
    height = 252 + count * 113;
  if (height > 15500)
    throw Error("This journey exceeds the PNG size limit. Choose PDF or data.");
  const scale = Math.min(2, 15500 / height);
  const ctx = canvas(Math.ceil(595 * scale), Math.ceil(height * scale));
  ctx.scale(scale, scale);
  draw(
    report,
    0,
    count,
    (s, x, y, size, color, bold) => {
      ctx.fillStyle = color;
      ctx.font = font(size, bold);
      ctx.fillText(s, x, y, x === 62 ? 425 : 565 - x);
    },
    (x, y, w, h, color) => {
      ctx.fillStyle = color;
      ctx.fillRect(x, y, w, h);
    },
    (i, x, y) => {
      const img = photos[i];
      if (img) {
        const r = fit(img, x, y);
        ctx.drawImage(img, r.x, r.y, r.width, r.height);
      }
    },
  );
  return new Promise<Blob>((ok, no) =>
    ctx.canvas.toBlob(
      (b) => (b ? ok(b) : no(Error("PNG unavailable"))),
      "image/png",
    ),
  );
}

export async function pdf(
  report: Report,
  photos: Photo[],
  signal: AbortSignal,
) {
  const { PDFDocument, StandardFonts, rgb } = await import("pdf-lib");
  const doc = await PDFDocument.create();
  const regular = await doc.embedFont(StandardFonts.Helvetica),
    strong = await doc.embedFont(StandardFonts.HelveticaBold);
  const color = (hex: string) =>
    rgb(
      ...([1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as [
        number,
        number,
        number,
      ]),
    );
  for (let start = 0; start < report.visits.length; start += 5) {
    signal.throwIfAborted();
    const page = doc.addPage([595, 842]);
    const images: Promise<void>[] = [];
    const embed = async (
      c: HTMLCanvasElement,
      x: number,
      y: number,
      width: number,
      height: number,
    ) => {
      const img = await doc.embedPng(c.toDataURL());
      page.drawImage(img, { x, y: 842 - y - height, width, height });
    };
    draw(
      report,
      start,
      Math.min(5, report.visits.length - start),
      (s, x, y, size, hex, bold) => {
        const face = bold ? strong : regular,
          max = x === 62 ? 425 : 565 - x;
        if (/[^\x20-\x7e\u00a0-\u00ff]/.test(s)) {
          const ctx = canvas(max * 3, size * 5);
          ctx.scale(3, 3);
          ctx.font = font(size, bold);
          ctx.fillStyle = hex;
          ctx.fillText(s, 0, size, max);
          images.push(embed(ctx.canvas, x, y - size, max, (size * 5) / 3));
        } else
          page.drawText(s, {
            x,
            y: 842 - y,
            size: Math.min(
              size,
              (size * max) / face.widthOfTextAtSize(s, size),
            ),
            font: face,
            color: color(hex),
          });
      },
      (x, y, width, height, c) =>
        page.drawRectangle({
          x,
          y: 842 - y - height,
          width,
          height,
          color: color(c),
        }),
      (i, x, y) => {
        const img = photos[i];
        if (!img) return;
        const r = fit(img, x, y),
          ctx = canvas(Math.ceil(r.width * 3), Math.ceil(r.height * 3));
        ctx.drawImage(img, 0, 0, ctx.canvas.width, ctx.canvas.height);
        images.push(embed(ctx.canvas, r.x, r.y, r.width, r.height));
      },
    );
    await Promise.all(images);
  }
  return new Blob([new Uint8Array(await doc.save())], {
    type: "application/pdf",
  });
}

export const videoType = () => typeof VideoEncoder !== "undefined";
export async function montage(
  report: Report,
  photos: Photo[],
  signal: AbortSignal,
) {
  if (!videoType() || !photos.some(Boolean)) throw Error("MP4 unavailable");
  if (report.visits.length > 60)
    throw Error("Montage supports up to 60 visits.");
  const {
    Output,
    BufferTarget,
    Mp4OutputFormat,
    CanvasSource,
    canEncodeVideo,
  } = await import("mediabunny");
  const settings = { width: 1280, height: 720, bitrate: 1800000 };
  if (!(await canEncodeVideo("avc", settings)))
    throw Error("This browser cannot encode H.264. Choose PDF or PNG.");
  signal.throwIfAborted();
  const ctx = canvas(settings.width, settings.height);
  const output = new Output({
    format: new Mp4OutputFormat(),
    target: new BufferTarget(),
  });
  const source = new CanvasSource(ctx.canvas, {
    codec: "avc",
    bitrate: settings.bitrate,
  });
  output.addVideoTrack(source, { frameRate: 5 });
  await output.start();
  try {
    for (let i = 0; i < report.visits.length; i++) {
      const v = report.visits[i],
        img = photos[i];
      ctx.fillStyle = ink;
      ctx.fillRect(0, 0, 1280, 720);
      ctx.fillStyle = "white";
      ctx.font = font(33, true);
      ctx.fillText(report.metadata.alias, 52, 90, 680);
      ctx.fillText(title(v), 52, 185, 680);
      ctx.font = font(25);
      ctx.fillText(times(v), 52, 244);
      evidence(v).forEach((line, k) =>
        ctx.fillText(line, 52, 330 + 52 * k, 680),
      );
      ctx.fillText(
        "Recorded stills · Transitions inferred · Private",
        52,
        645,
        680,
      );
      if (img) {
        const r = fit(img, 770, 50, 460, 620);
        ctx.drawImage(img, r.x, r.y, r.width, r.height);
      } else ctx.fillText("No crop", 900, 350);

      for (let j = 0; j < 9; j++) {
        signal.throwIfAborted();
        await source.add((9 * i + j) / 5, 0.2, { keyFrame: j === 0 });
      }
    }
    signal.throwIfAborted();
    await output.finalize();
    return new Blob([output.target.buffer!], { type: "video/mp4" });
  } finally {
    if (output.state === "started") await output.cancel();
  }
}

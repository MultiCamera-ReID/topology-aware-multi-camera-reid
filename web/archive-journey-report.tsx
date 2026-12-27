import { useEffect, useMemo, useRef, useState } from "react";
import type { JourneyEvidence } from "./journey-review";

type Report = {
  id: string;
  zone: string;
  scope: { starts_at: string; ends_at: string };
  visits: JourneyEvidence[];
  referenceId: string;
  layout: Record<string, { x: number; y: number }>;
  coverage: {
    camera: string;
    covered_seconds: number;
    missing_seconds: number;
    index_gaps?: { starts_at: string; ends_at: string; reason: string }[];
  }[];
  topologyRevision: number;
  model: string;
  reviewedAt: string | null;
  dirty: boolean;
};

function mapLabel(revision: number) {
  return revision ? `Published map revision ${revision}` : "Camera map off";
}

const WIDTH = 1060;
function sheet(height: number) {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("The browser could not draw the journey report.");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, WIDTH, height);
  ctx.fillStyle = "#143943";
  ctx.font = "17px system-ui";
  return { canvas, ctx };
}

function stamp(value: string, zone: string) {
  return new Date(value).toLocaleString(undefined, {
    timeZone: zone,
    timeZoneName: "short",
  });
}

function coverageLine(row: Report["coverage"][number]) {
  return `${row.camera}  |  ${Math.round(row.covered_seconds)} s indexed  |  ${Math.round(row.missing_seconds)} s missing`;
}

function drawMap(report: Report) {
  const { canvas, ctx } = sheet(
    738 + (report.visits.length + report.coverage.length) * 24,
  );
  const visited = new Map<
    string,
    { name: string; numbers: number[]; x: number; y: number }
  >();
  report.visits.forEach((visit, index) => {
    const id = visit.camera_id ?? visit.camera;
    const known = visited.get(id);
    if (known) known.numbers.push(index + 1);
    else {
      const saved = report.layout[id];
      visited.set(id, {
        name: visit.camera,
        numbers: [index + 1],
        x: saved?.x ?? (visited.size % 5) * 260,
        y:
          saved?.y ??
          (Object.keys(report.layout).length ? 1080 : 0) +
            Math.floor(visited.size / 5) * 170,
      });
    }
  });
  const points = [...visited.values()];
  const minX = Math.min(...points.map((p) => p.x));
  const minY = Math.min(...points.map((p) => p.y));
  const maxX = Math.max(...points.map((p) => p.x));
  const maxY = Math.max(...points.map((p) => p.y));
  const scale = Math.min(
    820 / Math.max(maxX - minX, 1),
    365 / Math.max(maxY - minY, 1),
    1.4,
  );
  const position = (point: { x: number; y: number }) => ({
    x: WIDTH / 2 + (point.x - (minX + maxX) / 2) * scale,
    y: 373 + (point.y - (minY + maxY) / 2) * scale,
  });
  ctx.font = "bold 32px system-ui";
  ctx.fillText("Reviewed person journey", 32, 52);
  ctx.font = "17px system-ui";
  ctx.fillText(
    `${stamp(report.scope.starts_at, report.zone)} to ${stamp(report.scope.ends_at, report.zone)}`,
    32,
    82,
  );
  ctx.fillText(
    `Site time zone ${report.zone}  |  ${mapLabel(report.topologyRevision)}`,
    32,
    108,
  );
  const status =
    !report.reviewedAt || report.dirty
      ? "Unsaved review"
      : `Saved review ${stamp(report.reviewedAt, report.zone)}`;
  ctx.fillText(status, 32, 134);
  ctx.fillStyle = "#edf6f3";
  ctx.fillRect(26, 160, 1008, 433);
  ctx.strokeStyle = "#34786b";
  ctx.fillStyle = "#34786b";
  ctx.lineWidth = 3;
  ctx.setLineDash([9, 7]);
  for (let index = 1; index < report.visits.length; index++) {
    const from = report.visits[index - 1];
    const to = report.visits[index];
    const a = position(visited.get(from.camera_id ?? from.camera)!);
    const b = position(visited.get(to.camera_id ?? to.camera)!);
    if (a.x === b.x && a.y === b.y) continue;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
    ctx.save();
    ctx.translate((a.x + b.x) / 2, (a.y + b.y) / 2);
    ctx.rotate(Math.atan2(b.y - a.y, b.x - a.x));
    ctx.beginPath();
    ctx.moveTo(10, 0);
    ctx.lineTo(-8, 8);
    ctx.lineTo(-8, -8);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }
  ctx.setLineDash([]);
  for (const point of points) {
    const { x, y } = position(point);
    ctx.fillStyle = "#164c48";
    ctx.beginPath();
    ctx.arc(x, y, 20, 0, 2 * Math.PI);
    ctx.fill();
    ctx.fillStyle = "white";
    ctx.textAlign = "center";
    ctx.font = "bold 15px system-ui";
    ctx.fillText(String(point.numbers[0]), x, y + 5);
    ctx.fillStyle = "#143943";
    ctx.fillText(point.name, x, y + 39, 180);
    ctx.font = "13px system-ui";
    if (point.numbers.length > 1)
      ctx.fillText("Visits " + point.numbers.join(", "), x, y + 56, 180);
  }
  ctx.textAlign = "left";
  ctx.font = "17px system-ui";
  ctx.fillText(
    "Numbers mark reviewed visits. Dashed arrows indicate time order between sightings.",
    32,
    626,
  );
  ctx.fillText(
    "Footage between sightings may contain additional visits.",
    32,
    651,
  );
  let y = 690;
  ctx.font = "bold 20px system-ui";
  ctx.fillText("Visit timeline", 32, y);
  ctx.font = "17px system-ui";
  for (const [index, visit] of report.visits.entries()) {
    ctx.fillText(
      `${index + 1}. ${visit.camera}  |  ${stamp(visit.observed_at, report.zone)}${visit.track_id === report.referenceId ? "  |  Reference" : "  |  Accepted sighting"}`,
      32,
      (y += 24),
      WIDTH - 64,
    );
  }
  ctx.font = "bold 20px system-ui";
  ctx.fillText("Indexed coverage", 32, (y += 33));
  ctx.font = "17px system-ui";
  for (const row of report.coverage)
    ctx.fillText(coverageLine(row), 32, (y += 24), WIDTH - 64);
  return canvas;
}

async function pdfBytes(report: Report, map: HTMLCanvasElement) {
  const { PDFDocument } = await import("pdf-lib");
  const pdf = await PDFDocument.create();
  const mapImage = await pdf.embedPng(map.toDataURL("image/png"));
  const mapPage = pdf.addPage([792, Math.max(612, (map.height * 792) / WIDTH)]);
  mapPage.drawImage(mapImage, {
    x: 0,
    y: mapPage.getHeight() - (map.height * 792) / WIDTH,
    width: 792,
    height: (map.height * 792) / WIDTH,
  });
  const lines = [
    `Site time zone ${report.zone}. ${mapLabel(report.topologyRevision)}.`,
    `Appearance model ${report.model}`,
    "Evidence images and recordings follow the site's storage policy.",
    ...report.coverage.flatMap((row) => [
      coverageLine(row),
      ...(row.index_gaps ?? []).map(
        (gap) =>
          `  ${stamp(gap.starts_at, report.zone)} to ${stamp(gap.ends_at, report.zone)}  |  ${gap.reason.replaceAll("_", " ")}`,
      ),
    ]),
  ];
  for (let i = 0; i < lines.length; i += 35) {
    const { canvas, ctx } = sheet(990);
    ctx.font = "bold 26px system-ui";
    ctx.fillText("Coverage and evidence", 32, 53);
    ctx.font = "15px system-ui";
    lines
      .slice(i, i + 35)
      .forEach((line, index) =>
        ctx.fillText(line, 32, 86 + index * 25, WIDTH - 64),
      );
    const image = await pdf.embedPng(canvas.toDataURL("image/png"));
    const page = pdf.addPage([792, (990 * 792) / WIDTH]);
    page.drawImage(image, { x: 0, y: 0, width: 792, height: page.getHeight() });
  }
  return pdf.save();
}

export function JourneyReport({
  close,
  ...report
}: Report & { close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const map = useMemo(
    () => drawMap(report),
    [
      report.visits,
      report.coverage,
      report.layout,
      report.reviewedAt,
      report.dirty,
      report.scope,
      report.zone,
      report.topologyRevision,
      report.referenceId,
    ],
  );
  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  async function download(format: "pdf" | "png") {
    setBusy(true);
    setError("");
    try {
      const blob =
        format === "pdf"
          ? new Blob([new Uint8Array(await pdfBytes(report, map)).buffer], {
              type: "application/pdf",
            })
          : await new Promise<Blob>((resolve, reject) =>
              map.toBlob(
                (value) =>
                  value
                    ? resolve(value)
                    : reject(new Error("Could not create PNG.")),
                "image/png",
              ),
            );
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `journey-${report.id.slice(0, 8)}.${format}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not export the report.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={dialog}
      className="journey-report"
      aria-label="Journey export preview"
      onCancel={close}
    >
      <h3>Journey export preview</h3>
      <p>
        The PNG includes the map, visits and coverage summary. The PDF also
        lists coverage gap intervals.
      </p>
      <img
        src={map.toDataURL("image/png")}
        alt="Reviewed journey map with numbered visits and coverage summary"
      />
      {error && <p role="alert">{error}</p>}
      <div className="journey-verdict">
        <button
          className="watch"
          disabled={busy}
          onClick={() => void download("png")}
        >
          Download PNG
        </button>
        <button
          className="watch"
          disabled={busy}
          onClick={() => void download("pdf")}
        >
          Download PDF
        </button>
        <button className="watch" disabled={busy} onClick={close}>
          Close preview
        </button>
      </div>
    </dialog>
  );
}

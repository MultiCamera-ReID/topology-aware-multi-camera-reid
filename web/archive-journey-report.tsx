import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { JourneyEvidence } from "./journey-review";
import { diagram, hasRouteGap, visitLayout, type RouteCoverage } from "./archive-journey-route";

type Report = {
  id: string;
  zone: string;
  scope: { starts_at: string; ends_at: string };
  visits: JourneyEvidence[];
  referenceId: string;
  layout: Record<string, { x: number; y: number }>;
  coverage: (RouteCoverage & {
    camera: string;
    covered_seconds: number;
    missing_seconds: number;
    index_gaps?: { starts_at: string; ends_at: string; reason: string }[];
  })[];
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

function gapLines(report: Report) {
  return report.coverage.flatMap((row) => (row.index_gaps ?? []).map(
    (gap) => `${row.camera} | ${stamp(gap.starts_at, report.zone)} to ${stamp(gap.ends_at, report.zone)} | ${gap.reason.replaceAll("_", " ")}`,
  ));
}

function drawMap(report: Report) {
  const gaps = gapLines(report);
  const shownGaps = gaps.slice(0, 24);
  const { canvas, ctx } = sheet(
    775 + (report.visits.length + report.coverage.length + shownGaps.length + Number(gaps.length > shownGaps.length)) * 24,
  );
  const points = visitLayout(report.visits, report.layout);
  const position = (visit: JourneyEvidence) => {
    const point = points.get(visit.track_id)!;
    return { x: 530 + (point.x - diagram.width / 2) * 1.02,
      y: 377 + (point.y - diagram.height / 2) * 0.82 };
  };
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
    const a = position(from);
    const b = position(to);
    if (a.x === b.x && a.y === b.y) continue;
    const gap = hasRouteGap(from, to, report.coverage);
    ctx.strokeStyle = gap ? "#a55a13" : "#34786b";
    ctx.fillStyle = ctx.strokeStyle;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
    ctx.save();
    ctx.translate((a.x + b.x) / 2, (a.y + b.y) / 2);
    ctx.rotate(Math.atan2(b.y - a.y, b.x - a.x));
    ctx.beginPath();
    ctx.moveTo(10, 0);
    ctx.lineTo(-8, 7);
    ctx.lineTo(-8, -7);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }
  ctx.setLineDash([]);
  for (const [index, visit] of report.visits.entries()) {
    const { x, y } = position(visit);
    ctx.fillStyle = visit.track_id === report.referenceId ? "#174455" : "#17665c";
    ctx.beginPath();
    ctx.arc(x, y, 15, 0, 2 * Math.PI);
    ctx.fill();
    ctx.fillStyle = "white";
    ctx.textAlign = "center";
    ctx.font = "bold 13px system-ui";
    ctx.fillText(String(index + 1), x, y + 4);
    ctx.fillStyle = "#143943";
    ctx.font = "13px system-ui";
    ctx.fillText(visit.camera, x, y + 33, 130);
  }
  ctx.textAlign = "left";
  ctx.font = "17px system-ui";
  ctx.fillText(
    "Numbers mark reviewed sightings. Dashed arrows link observations. Amber marks archive gaps.",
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
      `${index + 1}. ${visit.camera} · ${visit.location ?? "Location unassigned"}  |  ${stamp(visit.observed_at, report.zone)}${visit.track_id === report.referenceId ? "  |  Reference" : "  |  Accepted sighting"}`,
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
  if (shownGaps.length) {
    ctx.font = "bold 20px system-ui";
    ctx.fillText("Coverage gaps", 32, (y += 33));
    ctx.font = "15px system-ui";
    for (const line of shownGaps) ctx.fillText(line, 32, (y += 24), WIDTH - 64);
    if (gaps.length > shownGaps.length)
      ctx.fillText(`The PDF lists all ${gaps.length} gap intervals.`, 32, (y += 24));
  }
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
  const printMap = useRef<HTMLCanvasElement>(null);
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
  useEffect(() => {
    // Keep the diagram together and paginate the full timeline as text.
    printMap.current?.getContext("2d")?.drawImage(map, 0, 0);
  }, [map]);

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
  const gaps = gapLines(report);
  return (
    <>
    {createPortal(
      <section className="journey-print">
        <canvas ref={printMap} width={WIDTH} height={666} />
        <h2>Visit timeline</h2>
        <ol>{report.visits.map(visit => (
          <li key={visit.track_id}>
            {visit.camera} · {visit.location ?? "Location unassigned"} · {stamp(visit.observed_at, report.zone)}
            {visit.track_id === report.referenceId ? " · Reference" : " · Accepted sighting"}
          </li>
        ))}</ol>
        <h2>Indexed coverage</h2>
        {report.coverage.map(row => <p key={row.camera_id}>{coverageLine(row)}</p>)}
        {gaps.length > 0 && <h2>Coverage gaps</h2>}
        {gaps.map((line, index) => <p key={index}>{line}</p>)}
      </section>, document.body)}
    <dialog
      ref={dialog}
      className="journey-report"
      aria-label="Journey export preview"
      onCancel={close}
    >
      <h3>Journey export preview</h3>
      <p>
        {report.visits.length === 1 ? "Only the locked sighting is on this map. Accept more sightings to include them." :
          `${report.visits.length} visits on this route. Print and PDF include all recorded coverage gaps.`}
      </p>
      {error && <p role="alert">{error}</p>}
      <div className="journey-verdict">
        <button className="watch journey-primary" disabled={busy} onClick={() => window.print()}>
          Print journey
        </button>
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
      <img
        src={map.toDataURL("image/png")}
        alt="Reviewed journey map with numbered visits and coverage summary"
      />
    </dialog>
    </>
  );
}

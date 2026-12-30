import { useEffect, useId, useRef, useState } from "react";
import { diagram, hasRouteGap, visitLayout, type Layout, type RouteCoverage } from "./archive-journey-route";
import type { JourneyEvidence } from "./journey-review";

export function ArchiveJourneyMap({
  reviewed, extra, extraKind, layout, coverage, selected, reference, stamp, select,
}: {
  reviewed: JourneyEvidence[];
  extra: JourneyEvidence[];
  extraKind: "possible" | "rejected";
  layout: Layout;
  coverage: RouteCoverage[];
  selected: string;
  reference: string;
  stamp: (when: string) => string;
  select: (id: string) => void;
}) {
  const [zoom, setZoom] = useState(1);
  const viewport = useRef<HTMLDivElement>(null);
  const selectedMarker = useRef<HTMLButtonElement>(null);
  const marker = useId();
  const visits = [...reviewed, ...extra];
  const points = visitLayout(visits, layout);
  const numbers = new Map(reviewed.map((visit, index) => [visit.track_id, index + 1]));

  useEffect(() => {
    const view = viewport.current;
    const element = selectedMarker.current;
    if (!view?.clientWidth || !element) return;
    const target = element.getBoundingClientRect();
    const bounds = view.getBoundingClientRect();
    if (target.left < bounds.left || target.right > bounds.right ||
        target.top < bounds.top || target.bottom > bounds.bottom) {
      view.scrollBy(target.left + target.width / 2 - (bounds.left + bounds.width / 2),
        target.top + target.height / 2 - (bounds.top + bounds.height / 2));
    }
  }, [selected, zoom]);

  return (
    <section className="journey-map" aria-label="Journey map">
      <div className="journey-panel-heading">
        <div>
          <h4>Journey map</h4>
          <p>{Object.keys(layout).length ? "Camera map positions" : "Camera diagram · schematic positions"}</p>
        </div>
        <div className="journey-controls">
          <button className="watch" aria-label="Zoom journey map out" disabled={zoom <= 1}
            onClick={() => setZoom((value) => Math.max(1, value - 0.25))}>−</button>
          <button className="watch" aria-label="Zoom journey map in" disabled={zoom >= 2.5}
            onClick={() => setZoom((value) => Math.min(2.5, value + 0.25))}>+</button>
          <button className="watch" onClick={() => { setZoom(1); viewport.current?.scrollTo(0, 0); }}>
            Fit route
          </button>
        </div>
      </div>
      <div className="journey-map-viewport" ref={viewport}>
        <div className="journey-map-surface" style={{width: `${zoom * 100}%`}}>
          <svg viewBox={`0 0 ${diagram.width} ${diagram.height}`} aria-hidden="true">
            <defs>
              <marker id={marker} markerWidth="12" markerHeight="12" refX="9" refY="5" orient="auto" markerUnits="strokeWidth">
                <path d="M0,0 L10,5 L0,10 Z" fill="context-stroke" />
              </marker>
            </defs>
            {reviewed.slice(1).map((to, index) => {
              const from = reviewed[index];
              const a = points.get(from.track_id)!;
              const b = points.get(to.track_id)!;
              const gap = hasRouteGap(from, to, coverage);
              const end = {x: (a.x + 3 * b.x) / 4, y: (a.y + 3 * b.y) / 4};
              return <g key={to.track_id} className={gap ? "journey-gap-line" : "journey-order-line"}>
                <line x1={a.x} y1={a.y} x2={end.x} y2={end.y} markerEnd={`url(#${marker})`} />
                <line x1={end.x} y1={end.y} x2={b.x} y2={b.y} />
              </g>;
            })}
          </svg>
          {visits.map((visit) => {
            const point = points.get(visit.track_id)!;
            const number = numbers.get(visit.track_id);
            const isReference = visit.track_id === reference;
            const isSelected = visit.track_id === selected;
            const label = number ? `Visit ${number}${isReference ? " · reference" : ""}`
              : extraKind === "rejected" ? "Rejected sighting" : "Possible sighting";
            return <button key={visit.track_id}
              ref={isSelected ? selectedMarker : undefined}
              className={`journey-marker${isReference ? " reference" : ""}${number ? "" : " candidate"}`}
              aria-label={`${label} · ${visit.camera}${visit.location ? ` · ${visit.location}` : ""} · ${stamp(visit.observed_at)}`}
              aria-pressed={isSelected}
              data-visit={visit.track_id}
              style={{left: `${point.x / diagram.width * 100}%`, top: `${point.y / diagram.height * 100}%`}}
              onClick={() => select(visit.track_id)}
            >{number ?? (extraKind === "rejected" ? "×" : "?")}
              {isSelected && <span>{visit.camera}{visit.location ? ` · ${visit.location}` : ""}<br />
                {stamp(visit.observed_at)}</span>}
            </button>;
          })}
        </div>
      </div>
      <p className="journey-map-legend">Numbers show reviewed sightings in time order. Dashed arrows link observations. Amber marks an archive gap between visits.</p>
    </section>
  );
}

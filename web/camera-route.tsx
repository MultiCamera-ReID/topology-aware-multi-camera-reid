import { useEffect, useRef } from "react";
import { hasRouteGap, type Layout, type Point, type RouteCoverage } from "./archive-journey-route";
import type { JourneyEvidence } from "./journey-review";
import { formatSiteDateTime } from "./ui-format";

export type Network = {
  revision: number;
  layout: Layout;
  cameras: Record<string, { name: string; location?: string | null }>;
  edges: { source_camera_id: string; target_camera_id: string; relationship: string }[];
};

type Route = {
  network?: Network | null;
  visits: JourneyEvidence[];
  coverage: RouteCoverage[];
  zone: string;
  selected?: string;
  searchRevision?: number;
};

export const missingMap = "No published layout was saved with this review. Publish a layout in Camera map and start a new review.";
export function stopLabel(v: JourneyEvidence, index: number, visits: JourneyEvidence[], zone: string) {
  const position = (index === 0 ? "Start · " : "") + (index === visits.length - 1 ? "End · " : "");
  return position + (v.gridNumber ? "#" + v.gridNumber : "Reference") + " · " + v.camera +
    (v.location ? " · " + v.location : "") + " · " + formatSiteDateTime(v.observed_at, zone);
}

function unplaced(network: Network) {
  return Object.keys(network.cameras).filter(id => !network.layout[id]).map(id => network.cameras[id].name);
}

export function networkCanvas({network, visits, coverage, zone, selected, searchRevision}: Route, windowLabel?: string) {
  if (!network || !Object.keys(network.layout).length) return null;
  const canvas = document.createElement("canvas");
  canvas.width = 1060;
  const missing = unplaced(network);
  canvas.height = 660 + (windowLabel ? (visits.length + missing.length + 1) * 25 : 0);
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "white";
  ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.fillStyle = "#173b42";
  ctx.font = "bold 23px system-ui";
  ctx.fillText(`Camera map · revision ${network.revision}${searchRevision ? "" : " · map search off"}`, 26, 34);
  ctx.font = "16px system-ui";
  if (windowLabel) ctx.fillText(windowLabel, 26, 62, 1000);
  const points = Object.values(network.layout);
  const xs = points.map(p => p.x), ys = points.map(p => p.y);
  const dx = Math.max(...xs)-Math.min(...xs), dy = Math.max(...ys)-Math.min(...ys);
  const scale = Math.min(850/(dx || 1), 405/(dy || 1));
  const pos: Layout = {};
  for (const [id,p] of Object.entries(network.layout)) {
    pos[id] = {x:530+(p.x-Math.min(...xs)-dx/2)*scale, y:310+(p.y-Math.min(...ys)-dy/2)*scale};
  }
  function line(a:Point,b:Point,color:string,arrow:boolean,route=false) {
    if (!a || !b || a === b) return;
    const distance = Math.hypot(b.x-a.x,b.y-a.y);
    if (distance < 1) return;
    ctx.save();
    ctx.translate(a.x,a.y);
    ctx.rotate(Math.atan2(b.y-a.y,b.x-a.x));
    ctx.translate(0,route ? -6 : 0);
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = route ? 4 : 2;
    if (route) ctx.setLineDash([9,5]);
    ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(distance,0);ctx.stroke();
    if (arrow) {
      ctx.translate(distance * .61,0);
      ctx.beginPath();ctx.moveTo(10,0);ctx.lineTo(-6,-7);ctx.lineTo(-6,7);ctx.fill();
    }
    ctx.restore();
  }
  for (const edge of network.edges)
    line(pos[edge.source_camera_id],pos[edge.target_camera_id],"#9cabb2",edge.relationship==="transition");
  const stops = new Map<string,number[]>();
  visits.forEach((v,i) => {
    const id = v.camera_id ?? "";
    stops.set(id, [...(stops.get(id) ?? []), i+1]);
    if (i) line(pos[visits[i-1].camera_id ?? ""],pos[id],
      hasRouteGap(visits[i-1],v,coverage) ? "#b86200" : "#007366",true,true);
  });
  ctx.textAlign = "center";
  for (const [id,p] of Object.entries(pos)) {
    const cam = network.cameras[id], numbers = stops.get(id);
    if (!cam) continue;
    const active = visits.some(v=>v.track_id===selected && v.camera_id===id);
    ctx.fillStyle = active ? "#143766" : numbers ? "#006659" : "#e4ecee";
    ctx.fillRect(p.x-78,p.y-29,156,58);
    ctx.fillStyle = numbers ? "#fff" : "#465864";
    ctx.font = "bold 16px system-ui";
    ctx.fillText(cam.name,p.x,p.y-10,148);
    ctx.font = "14px system-ui";
    ctx.fillText(cam.location ?? "",p.x,p.y+7,148);
    if (numbers) ctx.fillText("Visits " + numbers.join(", "),p.x,p.y+23,148);
  }
  ctx.textAlign = "left";
  ctx.font = "16px system-ui";
  ctx.fillStyle = "#153b40";
  ctx.fillText("Grey = configured connections · Numbered = confirmed stops · Dashed = inferred travel · Amber = coverage gap",25,602,1010);
  ctx.fillText("Arrows show direction. Visit numbers follow recording time. Unplaced cameras have no marker.",25,630);
  if (windowLabel) {
    let y=658;
    for (const name of missing) ctx.fillText("Unplaced · "+name,25,y+=25,1000);
    visits.forEach((v,i) => ctx.fillText((i+1)+". "+stopLabel(v,i,visits,zone)+
      (i && hasRouteGap(visits[i-1],v,coverage) ? " · Gap before visit" : ""),25,y+=25,1000));
  }
  return canvas;
}

export function CameraRoute(props: Route & { inspect: (id:string)=>void }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const {network,visits,zone,selected,coverage} = props;
  useEffect(()=>{
    const image = networkCanvas(props);
    if (image) ref.current?.getContext("2d")?.drawImage(image,0,0);
  },[props]);
  if (!network || !Object.keys(network.layout).length)
    return <p>{missingMap} {network && unplaced(network).join(", ")}</p>;
  const missing = unplaced(network);
  return <div className="camera-route">
    <div style={{overflow:"auto"}}><canvas ref={ref} width="1060" height="660" aria-label="Reviewed route on published camera map" /></div>
    {!!missing.length && <p>Unplaced cameras · {missing.join(", ")}</p>}
    <ol>{visits.map((v,i)=><li key={v.track_id}>
      {!!i && hasRouteGap(visits[i-1],v,coverage) && <strong>Coverage gap · </strong>}
      <button className="watch" aria-pressed={selected===v.track_id} onClick={()=>props.inspect(v.track_id)}>
        {stopLabel(v,i,visits,zone)}
      </button>
    </li>)}</ol>
  </div>;
}

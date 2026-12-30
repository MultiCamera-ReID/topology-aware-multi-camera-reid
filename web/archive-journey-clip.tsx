import { useEffect, useRef, useState } from "react";
import type { JourneyEvidence } from "./journey-review";

export function ArchiveJourneyClip({
  site, visit, active, mobileView,
}: {
  site: string;
  visit: JourneyEvidence;
  active: boolean;
  mobileView: string;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);
  const event = (Date.parse(visit.observed_at) - Date.parse(visit.recording_start)) / 1000;
  const duration = (Date.parse(visit.recording_end) - Date.parse(visit.recording_start)) / 1000;
  const offset = Math.max(0, event - 4);
  const available = Boolean(visit.revision_id) && Number.isFinite(event) && event >= 0 && event < duration;
  useEffect(() => {
    const narrow = window.matchMedia("(max-width: 740px)");
    function pauseWhenHidden() {
      if (!active || (narrow.matches && mobileView !== "footage")) video.current?.pause();
    }
    pauseWhenHidden();
    narrow.addEventListener("change", pauseWhenHidden);
    return () => narrow.removeEventListener("change", pauseWhenHidden);
  }, [active, mobileView]);
  if (!available || failed) {
    return <div className="journey-clip-unavailable">
      <p role="status">Footage unavailable for this sighting. You can keep reviewing the timeline or adjust the investigation scope.</p>
      {available && <button className="watch" onClick={() => setFailed(false)}>Retry clip</button>}
    </div>;
  }
  return <video ref={video} controls muted playsInline preload="metadata"
    aria-label={`Clip from ${visit.camera} at ${visit.observed_at}`}
    src={`/v2/sites/${site}/archive/${visit.revision_id}/playback?preview=true&seconds=12&offset=${offset.toFixed(3)}`}
    onError={() => setFailed(true)}
  />;
}

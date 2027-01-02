import { useCallback, createContext, useContext, useEffect, useRef, useState } from "react";
import { useWorkspaceActive } from "./workspace-active";

export type FrameDraft = {
  image?: File;
  camera: string;
  observed: string;
  cancel: () => void;
};

export const FrameSearch = createContext<(file: File, camera: string, observed: string) => void>(
  () => { throw Error("Open the archive to search this footage."); },
);

// A seek target can be between frames. Only the compositor knows the PTS on screen.
export function usePresentation() {
  const video = useRef<HTMLVideoElement>(null);
  const stamp = useRef<number | undefined>(undefined);
  const [frameReady, setFrameReady] = useState(false);
  const connect = useCallback((node: HTMLVideoElement | null) => {
    stamp.current = undefined;
    setFrameReady(false);
    video.current = node;
    if (!node) return;
    let handle = 0;
    let fallbackTimer = 0;
    const syncFallback = () => {
      window.clearTimeout(fallbackTimer);
      fallbackTimer = window.setTimeout(() => {
        if (
          node.readyState >= 2 &&
          node.videoWidth > 0 &&
          !node.seeking
        ) {
          if (stamp.current === undefined) stamp.current = node.currentTime;
          setFrameReady(node.paused);
        }
      }, 60);
    };
    function watch() {
      if (!node?.requestVideoFrameCallback) {
        syncFallback();
        return;
      }
      handle = node.requestVideoFrameCallback((_, frame) => {
        if (node && node.readyState >= 2 && node.videoWidth > 0 && !node.seeking) {
          window.clearTimeout(fallbackTimer);
          stamp.current = frame.mediaTime;
          setFrameReady(node.paused);
        }
        watch();
      });
    }
    function reset() {
      window.clearTimeout(fallbackTimer);
      stamp.current = undefined;
      setFrameReady(false);
    }
    // The wall renders the capture button before its playback effect pauses
    // the video. Make each settled pause a new readiness transition, even
    // when the clock is already in sync and no seek event will fire.
    const playing = () => setFrameReady(false);
    node.addEventListener("play", playing);
    node.addEventListener("seeking", reset);
    node.addEventListener("emptied", reset);
    node.addEventListener("seeked", syncFallback);
    node.addEventListener("loadeddata", syncFallback);
    node.addEventListener("pause", syncFallback);
    watch();
    if (node.readyState >= 2 && !node.seeking) syncFallback();
    return () => {
      window.clearTimeout(fallbackTimer);
      if (handle && node.cancelVideoFrameCallback) node.cancelVideoFrameCallback(handle);
      node.removeEventListener("play", playing);
      node.removeEventListener("seeking", reset);
      node.removeEventListener("emptied", reset);
      node.removeEventListener("seeked", syncFallback);
      node.removeEventListener("loadeddata", syncFallback);
      node.removeEventListener("pause", syncFallback);
      reset();
    };
  }, []);
  return { video, stamp, frameReady, connect };
}

type CaptureProps = {
  presentation: ReturnType<typeof usePresentation>;
  camera: string;
  start: string;
  end: string;
  offset: number;
  seconds: number;
  base: string;
  native?: boolean;
};

export function FindPerson({ presentation, camera, start, end, offset, seconds, base, native }: CaptureProps) {
  const open = useContext(FrameSearch);
  const active = useWorkspaceActive();
  const pending = useRef<AbortController | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [issue, setIssue] = useState("");
  useEffect(() => {
    setLoading(false);
    setIssue("");
    return () => pending.current?.abort();
  }, [active, base, offset, native]);

  async function capture() {
    const video = presentation.video.current;
    if (!active || pending.current) return;
    const presented = presentation.stamp.current;
    if (!video || !video.paused || video.seeking || video.readyState < 2 || video.error ||
        presented === undefined || !Number.isFinite(presented)) {
      setIssue("Pause on a visible frame and wait for playback to settle. If frame timing is unavailable, try another browser.");
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setIssue("");
    setLoading(true);
    try {
      let observed: string;
      let image: Blob;
      if (native && video.currentSrc === new URL(base + "/stream", location.href).href) {
        // Intrinsic dimensions omit CSS bars and zoom. drawImage applies the player's orientation.
        const canvas = document.createElement("canvas");
        if (video.videoWidth * video.videoHeight > 16000000) throw Error("This frame exceeds 16 megapixels.");
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const context = canvas.getContext("2d");
        if (!context) throw Error("Cannot copy the displayed video.");
        context.drawImage(video, 0, 0);
        observed = new Date(Date.parse(start) + presented * 1000).toISOString();
        image = await new Promise<Blob>((resolve, reject) => canvas.toBlob(
          blob => blob ? resolve(blob) : reject(Error("Cannot copy the displayed video.")), "image/jpeg", 0.95));
      } else {
        const source = new URL(video.currentSrc);
        if (source.origin !== location.origin || source.pathname !== base + "/playback" ||
            Number(source.searchParams.get("offset")) !== offset ||
            Number(source.searchParams.get("seconds") ?? 15) !== seconds)
          throw Error("The recording changed. Wait for the new clip.");
        const response = await fetch(base + "/frame?" + new URLSearchParams({
          offset: String(offset), seconds: String(seconds), presented: String(presented),
        }), { method: "POST", cache: "no-store", signal: controller.signal });
        if (!response.ok) throw Error("This exact frame is unavailable. Check the recording in Setup.");
        observed = response.headers.get("X-Recording-Time") ?? "";
        image = await response.blob();
      }
      if (controller.signal.aborted) return;
      if (presentation.video.current !== video || !(Date.parse(observed) >= Date.parse(start) && Date.parse(observed) < Date.parse(end)) ||
          !video.paused || video.seeking || video.error || presentation.stamp.current !== presented)
        throw Error("Playback changed. Pause and try again.");
      if (!image.size || image.size > 8388608 || image.type !== "image/jpeg")
        throw Error("The frame could not be loaded within the photo size limit.");
      open(new File([image], "frame.jpg", { type: image.type }), camera, observed);
    } catch (error) {
      if (!controller.signal.aborted) setIssue(error instanceof Error ? error.message : "Frame unavailable.");
    } finally {
      pending.current = undefined;
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  const videoNode = presentation.video.current;
  const validFrame = Boolean(
    presentation.frameReady &&
      videoNode &&
      videoNode.paused &&
      !videoNode.seeking &&
      videoNode.readyState >= 2 &&
      videoNode.videoWidth > 0 &&
      !videoNode.error,
  );
  return <>
    <button type="button" className="watch" title={"Find this person on " + camera} disabled={loading || !validFrame} onClick={capture}>
      {loading ? "Checking frame..." : "Find this person"}
    </button>
    {issue && <span role="alert">{issue}</span>}
  </>;
}

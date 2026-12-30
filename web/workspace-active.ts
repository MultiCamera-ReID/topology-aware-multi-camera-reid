import { createContext, useContext, useEffect } from "react";
import { clearStoragePrefix, removeStorage } from "./browser-storage";

export const WorkspaceActive = createContext(true);

export function useWorkspaceActive() {
  return useContext(WorkspaceActive);
}

export type UnsavedWorkRegistry = {
  setDirty: (source: string, label: string | null) => void;
  getReasons: () => string[];
};

const noopUnsaved: UnsavedWorkRegistry = {
  setDirty: () => {},
  getReasons: () => [],
};

export const UnsavedWorkContext = createContext<UnsavedWorkRegistry>(noopUnsaved);

export function useUnsavedWork(source: string, label: string | null) {
  const { setDirty } = useContext(UnsavedWorkContext);
  useEffect(() => {
    setDirty(source, label);
    return () => setDirty(source, null);
  }, [setDirty, source, label]);
}

export function clearTemporarySiteState(siteId: string) {
  if (!siteId) return;
  clearStoragePrefix("session", `personreid-locked:${siteId}:`);
  removeStorage("session", `personreid-map-draft:${siteId}`);
  removeStorage("local", `personreid-map-draft:${siteId}`);
}

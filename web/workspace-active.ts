import { createContext, useContext, useEffect } from "react";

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
  try {
    const prefix = `personreid-locked:${siteId}:`;
    const remove: string[] = [];
    for (let i = 0; i < sessionStorage.length; i++) {
      const key = sessionStorage.key(i);
      if (key && key.startsWith(prefix)) remove.push(key);
    }
    for (const key of remove) sessionStorage.removeItem(key);
  } catch {
    // Ignore storage access errors in restricted browser contexts.
  }
}

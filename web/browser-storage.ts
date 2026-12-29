import { useSyncExternalStore } from "react";

export type StorageKind = "local" | "session";

const PROBE_KEY = "__personreid_storage_probe__";
const memoryFallback = new Map<string, string>();
const sessionValues = new Map<string, string>();
const tombstones = new Set<string>();
const pendingPrefixes: Record<StorageKind, Set<string>> = {
  local: new Set(),
  session: new Set(),
};
const listeners = new Set<() => void>();

let probed = false;
let persistenceUnavailable = false;

function scoped(kind: StorageKind, key: string): string {
  return `${kind}:${key}`;
}

function notify() {
  for (const listener of listeners) listener();
}

function markUnavailable(broadcast = true) {
  if (persistenceUnavailable) return;
  persistenceUnavailable = true;
  if (broadcast) notify();
}

function getStore(kind: StorageKind, broadcast = true): Storage | null {
  try {
    return kind === "local" ? window.localStorage : window.sessionStorage;
  } catch {
    markUnavailable(broadcast);
    return null;
  }
}

function hasPendingPrefix(kind: StorageKind, key: string): boolean {
  for (const prefix of pendingPrefixes[kind]) {
    if (key.startsWith(prefix)) return true;
  }
  return false;
}

function syncPending(kind: StorageKind): Storage | null {
  const store = getStore(kind);
  if (!store) return null;

  if (pendingPrefixes[kind].size > 0) {
    const prefixes = Array.from(pendingPrefixes[kind]);
    const matched: string[] = [];
    try {
      for (let i = 0; i < store.length; i++) {
        const key = store.key(i);
        if (key && prefixes.some((prefix) => key.startsWith(prefix))) {
          matched.push(key);
        }
      }
      pendingPrefixes[kind].clear();
      for (const key of matched) {
        const id = scoped(kind, key);
        try {
          store.removeItem(key);
          tombstones.delete(id);
        } catch {
          markUnavailable();
          tombstones.add(id);
        }
      }
    } catch {
      markUnavailable();
    }
  }

  const kindPrefix = `${kind}:`;
  for (const id of Array.from(tombstones)) {
    if (!id.startsWith(kindPrefix)) continue;
    const key = id.slice(kindPrefix.length);
    try {
      store.removeItem(key);
      tombstones.delete(id);
    } catch {
      markUnavailable();
    }
  }

  return store;
}

function probeStore(kind: StorageKind) {
  const store = getStore(kind, false);
  if (!store) {
    markUnavailable(false);
    return;
  }
  try {
    const previous = store.getItem(PROBE_KEY);
    store.setItem(PROBE_KEY, "1");
    if (previous === null) store.removeItem(PROBE_KEY);
    else store.setItem(PROBE_KEY, previous);
  } catch {
    markUnavailable(false);
  }
}

export function ensureStorageProbed(): void {
  if (probed) return;
  probed = true;
  probeStore("local");
  probeStore("session");
}

export function isPersistenceUnavailable(): boolean {
  ensureStorageProbed();
  return persistenceUnavailable;
}

export function subscribePersistence(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function usePersistenceUnavailable(): boolean {
  return useSyncExternalStore(
    subscribePersistence,
    isPersistenceUnavailable,
    () => false,
  );
}

export function readStorage(kind: StorageKind, key: string): string | null {
  ensureStorageProbed();
  const store = syncPending(kind);
  const id = scoped(kind, key);
  if (tombstones.has(id)) return null;
  if (memoryFallback.has(id)) return memoryFallback.get(id) ?? null;
  if (hasPendingPrefix(kind, key)) return null;
  if (!store) return sessionValues.get(id) ?? null;
  try {
    return store.getItem(key);
  } catch {
    markUnavailable();
    return memoryFallback.get(id) ?? sessionValues.get(id) ?? null;
  }
}

export function writeStorage(kind: StorageKind, key: string, value: string): boolean {
  ensureStorageProbed();
  const store = syncPending(kind);
  const id = scoped(kind, key);
  tombstones.delete(id);
  sessionValues.set(id, value);
  if (store && !hasPendingPrefix(kind, key)) {
    try {
      store.setItem(key, value);
      memoryFallback.delete(id);
      return true;
    } catch {
      markUnavailable();
    }
  }
  memoryFallback.set(id, value);
  return false;
}

export function removeStorage(kind: StorageKind, key: string): boolean {
  ensureStorageProbed();
  const store = syncPending(kind);
  const id = scoped(kind, key);
  memoryFallback.delete(id);
  sessionValues.delete(id);
  if (store) {
    try {
      store.removeItem(key);
      tombstones.delete(id);
      return true;
    } catch {
      markUnavailable();
    }
  }
  tombstones.add(id);
  return false;
}

export function clearStoragePrefix(kind: StorageKind, prefix: string): void {
  ensureStorageProbed();
  const scopePrefix = `${kind}:${prefix}`;
  for (const id of Array.from(memoryFallback.keys())) {
    if (id.startsWith(scopePrefix)) memoryFallback.delete(id);
  }
  for (const id of Array.from(sessionValues.keys())) {
    if (id.startsWith(scopePrefix)) sessionValues.delete(id);
  }
  const store = syncPending(kind);
  if (!store) {
    pendingPrefixes[kind].add(prefix);
    return;
  }
  const matching: string[] = [];
  try {
    for (let i = 0; i < store.length; i++) {
      const key = store.key(i);
      if (key && key.startsWith(prefix)) matching.push(key);
    }
  } catch {
    markUnavailable();
    pendingPrefixes[kind].add(prefix);
    return;
  }
  for (const key of matching) {
    const id = scoped(kind, key);
    try {
      store.removeItem(key);
      tombstones.delete(id);
    } catch {
      markUnavailable();
      tombstones.add(id);
    }
  }
}

export function readJsonStorage<T>(
  kind: StorageKind,
  key: string,
): { value: T | null; corrupt: boolean } {
  const raw = readStorage(kind, key);
  if (raw === null) return { value: null, corrupt: false };
  try {
    return { value: JSON.parse(raw) as T, corrupt: false };
  } catch {
    return { value: null, corrupt: true };
  }
}

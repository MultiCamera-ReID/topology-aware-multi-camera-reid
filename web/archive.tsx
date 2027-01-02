import { Operators, SignOut } from "./access";
import { IndexFeedProvider, IndexIndicator } from "./indexing-panel";
import { FindPerson, FrameSearch, usePresentation, type FrameDraft } from "./paused-frame";
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type MouseEvent, type ReactNode } from "react";
import {
  Aperture,
  CalendarDays,
  Check,
  ChevronDown,
  Grid2X2,
  History,
  Menu,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings2,
  HardDrive,
  Play,
  X,
  RefreshCw,
} from "lucide-react";
import { formatSiteDateTime, formatSiteDateTimeWithMs, pluralCount } from "./ui-format";
import { Registry, SiteForm } from "./registry";
import { indexState, type ArchiveDay } from "./archive-coverage";
import { CoverageView } from "./coverage-view";
import { CameraWall, type Place } from "./camera-wall";
import { inputLabel } from "./photo-picker";
import { SearchPlan } from "./search-plan";
import { StoragePanel } from "./storage-panel";
import { TopologyMap } from "./topology-map";
import {
  readStorage,
  usePersistenceUnavailable,
  writeStorage,
} from "./browser-storage";
import {
  UnsavedWorkContext,
  WorkspaceActive,
  clearTemporarySiteState,
  useWorkspaceActive,
} from "./workspace-active";
import "./archive.css";

type Entry = { id: string; name: string };
type SiteKind = "standard" | "demo" | "qa";
type Site = Entry & { timezone: string; has_archive: boolean; site_kind?: SiteKind };
type Info = {
  cameras: (Entry & { location_id: string | null })[];
  locations: Place[];
  sources: { id: string; adapter: string }[];
};

const links = [
  ["/", "Cameras", Grid2X2],
  ["/coverage", "Coverage", CalendarDays],
  ["/investigate", "Search", Search],
  ["/history", "History", History],
  ["/topology", "Camera map", Network],
  ["/registry", "Setup", Settings2],
  ["/storage", "Storage", HardDrive],
] as const;
export const archivePage =
  isArchiveUrl(new URL(location.href));

function isArchiveUrl(url: URL) {
  return links.some(([path]) => url.pathname === path) && !url.searchParams.has("run");
}
const millis = (s: string) => Date.parse(s);
const clock = (s: string, zone: string) =>
  new Date(s).toLocaleTimeString("en-GB", { timeZone: zone });
const base = (site: string) => "/v2/sites/" + site;
class RequestError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function read<T>(url: string, method = "GET", body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
    signal,
  });
  const value = await response.json().catch(() => null);
  if (!response.ok || value === null)
    throw new RequestError(
      typeof value?.detail === "string"
        ? value.detail
        : "Unable to load archive data. Check the service and try again.",
      response.status,
    );
  return value;
}
function Load<T>({
  url,
  children,
  loadingLabel,
}: {
  url: string;
  loadingLabel?: string;
  children: (value: T) => ReactNode;
}) {
  const [data, set] = useState<{ url: string; value?: T; error?: string; status?: number }>();
  const [retry, refresh] = useState(0);
  const active = useWorkspaceActive();
  useEffect(() => {
    if (!active) return;
    let live = true;
    const controller = new AbortController();
    const deadline = loadingLabel ? window.setTimeout(() => {
      controller.abort();
      set(previous => ({
        ...(previous?.url === url ? previous : {url}),
        error: "Camera recordings took too long to load. Check the server connection.",
      }));
    }, 15000) : undefined;
    read<T>(url, "GET", undefined, controller.signal)
      .then((value) => live && set({ url, value }))
      .catch((e) => {
        if (!live || controller.signal.aborted) return;
        const status = e instanceof RequestError ? e.status : undefined;
        set(previous => previous?.url === url
          ? { ...previous, error: e.message, status } : { url, error: e.message, status });
      })
      .finally(() => window.clearTimeout(deadline));
    return () => {
      window.clearTimeout(deadline);
      live = false;
      controller.abort();
    };
  }, [url, retry, active, loadingLabel]);
  if (!data || data.url !== url) return <p role="status">{loadingLabel ?? "Loading…"}</p>;
  return <>
    {data.error && (
      <p role="alert">
        {data.error}{" "}
        <button onClick={() => {
          if (loadingLabel && data.value === undefined) set(undefined);
          refresh(retry + 1);
        }}>Try again</button>
        {(data.status === 403 || data.status === 404) && (
          <>{" "}<a className="watch" href="/">Choose an authorized site</a></>
        )}
      </p>
    )}
    {data.value !== undefined && children(data.value)}
  </>;
}
type WorkspaceOrigin = {
  workspace: Workspace;
  label: string;
};
type Workspace = {
  capture?: FrameDraft;
  origin?: WorkspaceOrigin;
  key: string;
  url: URL;
  scroll?: [number, number];
  focus?: HTMLElement;
  media?: HTMLMediaElement[];
};

const isHardReload = (() => {
  try {
    const entry = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined;
    return entry?.type === "reload";
  } catch {
    return false;
  }
})();

function workspaceLabel(pathname: string) {
  return links.find(([path]) => path === pathname)?.[1] ?? "previous view";
}

function siteKindLabel(kind?: SiteKind) {
  return kind === "demo" ? "Demo" : kind === "qa" ? "QA" : "";
}

function workspace(url: URL): Workspace {
  const params = new URLSearchParams(url.search);
  params.delete("site");
  params.sort();
  return { key: url.pathname + "?" + params, url };
}

export function Archive() {
  const [state, setState] = useState<{ sites: Site[]; allowTestSites: boolean; error?: string }>();
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let live = true;
    const controller = new AbortController();
    fetch("/v2/sites", { cache: "no-store", signal: controller.signal })
      .then(async response => {
        const value = await response.json().catch(() => null);
        if (!response.ok || !Array.isArray(value)) {
          throw Error(typeof value?.detail === "string" ? value.detail : "Unable to load sites. Check the service and try again.");
        }
        const allowTestSites = response.headers.get("X-Site-Access-Mode") === "admin";
        if (live) setState({ sites: value, allowTestSites });
      })
      .catch(error => {
        if (!live || controller.signal.aborted) return;
        setState(previous => ({ sites: previous?.sites ?? [], allowTestSites: previous?.allowTestSites ?? false, error: error.message }));
      });
    return () => { live = false; controller.abort(); };
  }, [retry]);
  if (!state) return <p role="status">Loading…</p>;
  if (state.error && !state.sites.length) {
    return <p role="alert">{state.error} <button onClick={() => setRetry(n => n + 1)}>Try again</button></p>;
  }
  const requested = new URLSearchParams(location.search).get("site");
  const requestedMissing = Boolean(requested && !state.sites.some(site => site.id === requested));
  if (requestedMissing) {
    return (
      <main className="arcSiteBlocked" role="alert">
        <h1>Site unavailable or restricted</h1>
        <p>
          This link points to a site that does not exist or is not available in your current view.
          No other site was opened, and the link&apos;s request details were not applied.
        </p>
        {state.sites.length > 0 ? (
          <section aria-label="Authorized sites">
            <h2>Choose an authorized site</h2>
            <ul>
              {state.sites.map(item => (
                <li key={item.id}>
                  <a className="action" href={"/?site=" + encodeURIComponent(item.id)}>
                    {item.name}
                    {siteKindLabel(item.site_kind) ? ` (${siteKindLabel(item.site_kind)})` : ""}
                  </a>
                </li>
              ))}
            </ul>
          </section>
        ) : (
          <p>No authorized sites are currently available. Contact your administrator.</p>
        )}
      </main>
    );
  }
  const current = state.sites.find(site => site.id === requested) ??
    state.sites.find(site => site.id === readStorage("local", "archive.site")) ?? state.sites[0];
  return <ArchiveWorkspaces
    key={current?.id}
    sites={state.sites}
    current={current}
    allowTestSites={state.allowTestSites}
    loadError={state.error}
    onRetrySites={() => setRetry(n => n + 1)}
  />;
}

const SIDEBAR_STORAGE_KEY = "archive.sidebar.collapsed";

function readSidebarCollapsed(): boolean {
  return readStorage("local", SIDEBAR_STORAGE_KEY) === "1";
}

function writeSidebarCollapsed(collapsed: boolean): void {
  writeStorage("local", SIDEBAR_STORAGE_KEY, collapsed ? "1" : "0");
}

function SitePicker({sites, current, onSelect}: {
  sites: Site[];
  current?: Site;
  onSelect: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const term = query.trim().toLowerCase();
  const matches = sites.filter(item =>
    item.name.toLowerCase().includes(term) || siteKindLabel(item.site_kind).toLowerCase().includes(term));
  const highlighted = matches[index] ?? matches[0];

  useEffect(() => {
    if (!open) return;
    input.current?.focus();
    function outside(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  useEffect(() => {
    if (open && highlighted)
      document.getElementById("site-option-" + highlighted.id)?.scrollIntoView({block: "nearest"});
  }, [open, highlighted?.id]);

  function close() {
    setOpen(false);
    trigger.current?.focus();
  }
  function choose(item: Site) {
    close();
    onSelect(item.id);
  }

  const name = current?.name ?? "No sites";
  if (sites.length <= 1) return <strong className="siteOnly">{name}</strong>;
  return <div className="sitePicker" ref={root}
    onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
    }}>
    <button type="button" className="siteTrigger" ref={trigger}
      aria-label={"Active site: " + name} aria-expanded={open} aria-controls="site-options"
      onClick={() => {
        setQuery("");
        setIndex(Math.max(0, sites.findIndex(item => item.id === current?.id)));
        setOpen(!open);
      }}>
      <span>{name}</span><ChevronDown size={17} aria-hidden="true" />
    </button>
    {open && <div className="sitePopup">
      <input ref={input} role="combobox" aria-label="Find site" placeholder="Find site..."
        aria-expanded="true" aria-controls="site-options" aria-autocomplete="list"
        aria-activedescendant={highlighted ? "site-option-" + highlighted.id : undefined}
        autoComplete="off" value={query}
        onChange={event => {setQuery(event.target.value); setIndex(0);}}
        onKeyDown={event => {
          if (event.nativeEvent.isComposing) return;
          if (event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            close();
          } else if (event.key === "Enter") {
            event.preventDefault();
            if (highlighted && !event.repeat) choose(highlighted);
          } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            if (matches.length) setIndex((index + (event.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length);
          }
        }}/>
      <div id="site-options" role="listbox" aria-label="Sites">
        {matches.map(item => <div key={item.id} role="option" id={"site-option-" + item.id}
          aria-selected={item.id === current?.id} data-highlighted={item.id === highlighted?.id}
          onMouseDown={event => event.preventDefault()} onClick={() => choose(item)}>
          <span>{item.name}</span>
          {siteKindLabel(item.site_kind) && <small>{siteKindLabel(item.site_kind)}</small>}
          {item.id === current?.id && <Check size={18} aria-hidden="true" />}
        </div>)}
      </div>
      <small role="status">{matches.length ? matches.length + (matches.length === 1 ? " site" : " sites") : "No sites found"}</small>
    </div>}
  </div>;
}

function ArchiveWorkspaces({
  sites,
  current,
  allowTestSites = false,
  loadError = "",
  onRetrySites,
}: {
  sites: Site[];
  current?: Site;
  allowTestSites?: boolean;
  loadError?: string;
  onRetrySites?: () => void;
}) {
  const site = current?.id ?? "";
  const admin = useRef<HTMLDialogElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(readSidebarCollapsed);
  const [dismissedStorageNotice, setDismissedStorageNotice] = useState(false);
  const storageUnavailable = usePersistenceUnavailable();
  const [navTooltip, setNavTooltip] = useState<{ label: string; top: number; left: number } | null>(null);
  const [createSite,setCreateSite] = useState(false);
  const [initial] = useState(() => workspace(new URL(location.href)));
  const serial = useRef(0);
  const [active, setActive] = useState(initial);
  const [open, setOpen] = useState([initial]);
  const entries = useRef(new Map([[initial.key, initial]]));
  const mounted = useRef(new Map<string, HTMLDivElement>());
  const selected = useRef(initial);
  // History and Coverage deep links have their own return path. They must
  // never replace the operator's choice of Search draft in the sidebar.
  const searchTab = useRef<string | undefined>(undefined);
  const dirtySources = useRef(new Map<string, string>());
  const unsavedRegistry = useRef({
    setDirty: (source: string, label: string | null) => {
      if (label) dirtySources.current.set(source, label);
      else dirtySources.current.delete(source);
    },
    getReasons: () => [...new Set(dirtySources.current.values())],
  });
  const anchor = useRef(initial.url.hash);
  const route = active.url.pathname;
  const activeLabel = workspaceLabel(route);
  const href = (path: string) => path + "?site=" + site;
  function unsavedPrompt(action: string) {
    const reasons = unsavedRegistry.current.getReasons();
    if (!reasons.length) return true;
    return window.confirm(`${action}\n\nUnsaved work: ${reasons.join(", ")}.`);
  }

  function closeMenu(restoreFocus = false) {
    setMenuOpen(false);
    if (restoreFocus) requestAnimationFrame(() => menuButton.current?.focus({ preventScroll: true }));
  }

  function toggleSidebar() {
    setSidebarCollapsed(previous => {
      const next = !previous;
      writeSidebarCollapsed(next);
      return next;
    });
    setNavTooltip(null);
  }

  function showNavTooltip(element: HTMLElement, label: string) {
    if (!sidebarCollapsed || menuOpen) return;
    const rect = element.getBoundingClientRect();
    setNavTooltip({ label, top: rect.top + rect.height / 2, left: rect.right + 10 });
  }

  function hideNavTooltip() {
    setNavTooltip(null);
  }

  useEffect(() => {
    if (!navTooltip) return;
    const clear = () => setNavTooltip(null);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setNavTooltip(null);
    };
    window.addEventListener("resize", clear);
    document.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("resize", clear);
      document.removeEventListener("keydown", onKey);
    };
  }, [navTooltip]);

  useEffect(() => {
    if (!sidebarCollapsed) setNavTooltip(null);
  }, [sidebarCollapsed]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeMenu(true);
        return;
      }
      if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
      const items = Array.from(navRef.current?.querySelectorAll<HTMLAnchorElement>("a[href]") ?? []);
      if (!items.length) return;
      const index = items.indexOf(document.activeElement as HTMLAnchorElement);
      event.preventDefault();
      if (event.key === "Home") items[0].focus();
      else if (event.key === "End") items[items.length - 1].focus();
      else if (event.key === "ArrowDown") items[(index + 1 + items.length) % items.length].focus();
      else items[(index - 1 + items.length) % items.length].focus();
    };
    document.addEventListener("keydown", onKey);
    requestAnimationFrame(() => {
      const currentLink = navRef.current?.querySelector<HTMLAnchorElement>("a[aria-current='page']") ??
        navRef.current?.querySelector<HTMLAnchorElement>("a[href]");
      currentLink?.focus({ preventScroll: true });
    });
    return () => document.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  function show(next: Workspace, hash: string) {
    if (next.url.pathname === "/investigate" && !next.origin) {
      searchTab.current = next.key;
    }
    if (selected.current !== next) {
      const previous = selected.current;
      previous.scroll = [window.scrollX, window.scrollY];
      previous.media = Array.from(mounted.current.get(previous.key)?.querySelectorAll("video:not([data-workspace-clock]), audio") ?? [])
        .filter((media): media is HTMLMediaElement => media instanceof HTMLMediaElement && !media.paused && !media.ended);
      previous.media.forEach(media => media.pause());
      selected.current = next;
      setActive(next);
    }
    anchor.current = hash;
  }

  function lookup(url: URL, key?: string) {
    const next = workspace(url);
    // Back can point at a cancelled capture whose URL matches plain Search.
    // Reuse the mounted draft instead of creating a duplicate React key.
    const found = (key && entries.current.get(key)) || entries.current.get(next.key);
    if (found) return found;
    entries.current.set(next.key, next);
    setOpen(all => [...all, next]);
    return next;
  }

  useEffect(() => {
    const restoration = history.scrollRestoration;
    history.scrollRestoration = "manual";
    history.replaceState({ archiveWorkspace: initial.key }, "");
    const pop = () => {
      const url = new URL(location.href);
      show(lookup(url, history.state?.archiveWorkspace), url.hash);
    };
    window.addEventListener("popstate", pop);
    return () => {
      history.scrollRestoration = restoration;
      window.removeEventListener("popstate", pop);
    };
  }, [initial]);

  useLayoutEffect(() => {
    const frame = requestAnimationFrame(() => {
      const target = Array.from(mounted.current.get(active.key)?.querySelectorAll("[id]") ?? [])
        .find(element => "#" + element.id === anchor.current);
      if (target) target.scrollIntoView();
      else window.scrollTo(...(active.scroll ?? [0, 0]));
      if (!target) active.focus?.focus({ preventScroll: true });
      active.media?.forEach(media => {
        if (media.isConnected && !media.closest("[hidden]")) void media.play().catch(() => {});
      });
      active.media = [];
    });
    return () => cancelAnimationFrame(frame);
  }, [active]);

  function switchSite(id: string) {
    if (!id || id === site) return;
    if (!unsavedPrompt("Switch sites? Unsaved work in this session will be cleared.")) return;
    clearTemporarySiteState(site);
    writeStorage("local", "archive.site", id);
    location.assign(route + "?site=" + id);
  }

  function navigate(event: MouseEvent<HTMLDivElement>) {
    if (event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = (event.target as Element).closest<HTMLAnchorElement>("a[href]");
    if (!link || link.hasAttribute("download") || (link.target && link.target !== "_self")) return;
    const url = new URL(link.href);
    if (url.origin !== location.origin || !isArchiveUrl(url)) return;
    const destination = url.searchParams.get("site");
    if (destination && destination !== site) return;
    event.preventDefault();
    if (site) url.searchParams.set("site", site);
    const isTab = link.hasAttribute("data-workspace-tab");
    const fallback = url.pathname === "/investigate" && isTab
      ? (searchTab.current && entries.current.get(searchTab.current)) ||
        entries.current.get("/investigate?") ||
        [...entries.current.values()].find(entry => entry.url.pathname === "/investigate" && !entry.capture && !entry.origin)
      : undefined;
    const next = link.getAttribute("href")?.startsWith("#") ? selected.current : fallback ?? lookup(url);
    if (!isTab && url.pathname === "/investigate" && next !== selected.current) {
      const fromPath = selected.current.url.pathname;
      const incoming = url.searchParams.has("camera") || url.searchParams.has("start") ||
        url.searchParams.has("request") || url.searchParams.has("journey");
      if (incoming && !next.origin) {
        next.origin = {
          workspace: selected.current,
          label: fromPath === "/investigate" ? "previous Search draft" : workspaceLabel(fromPath),
        };
      }
    }
    const address = new URL(next.url);
    address.hash = url.hash;
    if (address.href !== location.href || next !== selected.current) {
      history.pushState({ archiveWorkspace: next.key }, "", address);
    }
    if (next === selected.current && url.hash) {
      Array.from(mounted.current.get(next.key)?.querySelectorAll("[id]") ?? [])
        .find(element => "#" + element.id === url.hash)?.scrollIntoView();
    }
    if (isTab) closeMenu(false);
    show(next, url.hash);
  }

  function openFrame(file: File, camera: string, observed: string) {
    const previous = selected.current;
    const next = workspace(new URL(href("/investigate"), location.origin));
    // Leave the ordinary Search draft mounted. Browser history gets only navigation state.
    next.key = "paused-frame-" + ++serial.current;
    next.capture = { image: file, camera, observed, cancel() {
      if (selected.current !== next) return;
      show(previous, previous.url.hash);
      entries.current.delete(next.key);
      setOpen(all => all.filter(entry => entry !== next));
      history.replaceState({ archiveWorkspace: previous.key }, "", previous.url);
    }};
    entries.current.set(next.key, next);
    setOpen(all => [...all, next]);
    history.pushState({ archiveWorkspace: next.key }, "", next.url);
    show(next, "");
  }

  const drafts = open.filter(entry => entry.url.pathname === "/investigate" && !entry.origin);

  return (
    <UnsavedWorkContext.Provider value={unsavedRegistry.current}>
    <IndexFeedProvider key={site} site={site}>
    <FrameSearch.Provider value={openFrame}>
    <div className={`arc${sidebarCollapsed ? " sidebar-collapsed" : ""}`} data-sidebar-collapsed={sidebarCollapsed ? "true" : "false"} onClick={navigate}>
      <aside className={menuOpen ? "menu-open" : undefined}>
        <div className="arcBrandRow">
          <a
            className="arcLogo"
            href={href("/")}
            aria-label="PersonReId"
            aria-describedby={navTooltip?.label === "PersonReId" ? "arc-nav-tooltip" : undefined}
            onMouseEnter={event => showNavTooltip(event.currentTarget, "PersonReId")}
            onMouseLeave={hideNavTooltip}
            onFocus={event => showNavTooltip(event.currentTarget, "PersonReId")}
            onBlur={hideNavTooltip}
          >
            <Aperture /> <span>PersonReId</span>
          </a>
          <span className="arcMobileDest" aria-live="polite">{activeLabel}</span>
          <button
            ref={menuButton}
            type="button"
            className="arcMenuButton"
            aria-label="Navigation menu"
            aria-expanded={menuOpen}
            aria-controls="arc-nav-drawer"
            onClick={() => setMenuOpen(open => !open)}
          >
            {menuOpen ? <X size={18} /> : <Menu size={18} />}
            <span>Menu</span>
          </button>
        </div>
        <nav
          id="arc-nav-drawer"
          ref={navRef}
          aria-label="Main navigation"
          onScroll={hideNavTooltip}
        >{links.map(([path, title, Icon]) => (
          <a
            key={path}
            href={href(path)}
            data-workspace-tab
            aria-label={title}
            aria-current={route === path ? "page" : undefined}
            aria-describedby={navTooltip?.label === title ? "arc-nav-tooltip" : undefined}
            onMouseEnter={event => showNavTooltip(event.currentTarget, title)}
            onMouseLeave={hideNavTooltip}
            onFocus={event => showNavTooltip(event.currentTarget, title)}
            onBlur={hideNavTooltip}
          >
            <Icon /><span>{title}</span>
          </a>
        ))}</nav>
        <div className="arcSidebarFooter">
          <button
            type="button"
            className="arcSidebarToggle"
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!sidebarCollapsed}
            aria-controls="arc-nav-drawer"
            aria-describedby={navTooltip?.label === "Expand sidebar" ? "arc-nav-tooltip" : undefined}
            onClick={toggleSidebar}
            onMouseEnter={event => showNavTooltip(event.currentTarget, "Expand sidebar")}
            onMouseLeave={hideNavTooltip}
            onFocus={event => showNavTooltip(event.currentTarget, "Expand sidebar")}
            onBlur={hideNavTooltip}
          >
            {sidebarCollapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
            <span>Collapse sidebar</span>
          </button>
        </div>
        {navTooltip && sidebarCollapsed && !menuOpen && (
          <span
            id="arc-nav-tooltip"
            className="arcNavTooltip"
            role="tooltip"
            style={{ top: navTooltip.top, left: navTooltip.left }}
          >
            {navTooltip.label}
          </span>
        )}
      </aside>
      <div className="desk">
        <div className="bar">
          <div className="sitePickerGroup">
            <SitePicker key={site} sites={sites} current={current} onSelect={switchSite} />
            {current && siteKindLabel(current.site_kind) && (
              <span className="siteKindBadge" data-kind={current.site_kind}>{siteKindLabel(current.site_kind)} site</span>
            )}
          </div>
          {site && <IndexIndicator site={site} />}
          <span>{current?.timezone}</span>
          <Operators />
          <SignOut />
          {current&&<button className="siteAdminButton" aria-label="Site administration" title="Site administration"
            onClick={()=>{setCreateSite(false);admin.current?.showModal();}}><Settings2/></button>}
          <button aria-label="Refresh" onClick={() => {
            if (unsavedPrompt("Reload and clear unsaved work in these tabs?")) location.reload();
          }}><RefreshCw /></button>
        </div>
        {loadError && (
          <p className="notice arcSiteAlert" role="alert">
            {loadError}{" "}
            {onRetrySites && <button type="button" onClick={onRetrySites}>Try again</button>}
          </p>
        )}
        {storageUnavailable && !dismissedStorageNotice && (
          <p className="notice arcSiteAlert" role="status">
            Browser storage is unavailable. Settings and drafts remain active for this session only and will clear if you reload or leave the page.{" "}
            <button type="button" className="watch" onClick={() => setDismissedStorageNotice(true)}>
              Dismiss
            </button>
          </p>
        )}
        {current && <dialog ref={admin} className="siteAdmin" aria-label="Site administration">
          <div className="line"><h2>Site administration</h2>
            <button aria-label="Close administration" onClick={()=>admin.current?.close()}><X/></button>
          </div>
          <div className="adminModes">
            <button aria-pressed={!createSite} onClick={()=>setCreateSite(false)}>Current site</button>
            <button aria-pressed={createSite} onClick={()=>setCreateSite(true)}>New site</button>
          </div>
          <SiteForm key={createSite?"new":current.id} current={createSite?undefined:current}
            allowTestSites={allowTestSites}
            beforeSave={()=>unsavedPrompt("Saving reloads all tabs. Continue and discard unsaved edits?")}/>
        </dialog>}
        <main className="arcWorkspace" style={{ display: "contents" }}>
        {open.map(entry => {
          const path = entry.url.pathname;
          const visible = entry === active;
          return <WorkspaceActive.Provider key={entry.key} value={visible}>
            <div hidden={!visible} inert={!visible} ref={element => {
              if (element) mounted.current.set(entry.key, element);
              else mounted.current.delete(entry.key);
            }} onFocusCapture={event => { entry.focus = event.target as HTMLElement; }}>
              {current && visible && drafts.includes(entry) && drafts.length > 1 && drafts.some(draft => draft.capture) &&
                <div className="draft-switcher" role="group" aria-label="Other searches">
                  {drafts.filter(draft => draft !== entry).map(draft =>
                    <button key={draft.key} type="button" className="watch" onClick={() => {
                      history.pushState({ archiveWorkspace: draft.key }, "", draft.url);
                      show(draft, draft.url.hash);
                    }}>
                      {draft.capture
                        ? `Resume paused frame · ${draft.capture.camera} · ${formatSiteDateTimeWithMs(draft.capture.observed, current.timezone)}`
                        : "Resume previous search"}
                    </button>)}
                </div>}
              {path === "/registry" ? <Registry current={current} /> :
                !current ? <div className="sheet"><h1>Connect your first archive</h1>
                  <a href="/registry">Set up a site and cameras →</a></div> :
                path === "/investigate" ? <SearchPlan initial={site} capture={entry.capture}
                  reloaded={isHardReload && entry === initial}
                  origin={entry.origin && {
                    label: entry.origin.label,
                    returnTo: () => {
                      const back = entry.origin!.workspace;
                      history.replaceState({ archiveWorkspace: back.key }, "", back.url);
                      show(back, back.url.hash);
                    },
                  }}
                  resume={entry.url.searchParams.get("request") || ""}
                  savedJourney={entry.url.searchParams.get("journey") || ""}
                  interval={{
                    camera: entry.url.searchParams.get("camera") || "",
                    start: entry.url.searchParams.get("start") || "",
                    end: entry.url.searchParams.get("end") || "",
                    zone: current.timezone,
                  }}
                  setRequestUrl={request => {
                    entry.url.hash = "";
                    entry.url.searchParams.set("site", site);
                    entry.url.searchParams.delete("journey");
                    if (request) entry.url.searchParams.set("request", request);
                    else entry.url.searchParams.delete("request");
                    if (selected.current === entry)
                      history.replaceState({ archiveWorkspace: entry.key }, "", entry.url);
                  }} /> :
                <div className="sheet">{path === "/storage" ?
                  <StoragePanel site={site} zone={current.timezone}
                    initialCamera={entry.url.searchParams.get("camera") || ""} /> :
                  path === "/history" ? <Past site={current} /> :
                  path === "/topology" ? <TopologyMap site={site} zone={current.timezone} /> :
                  <Load<Info> url={base(site)}>{info => path === "/coverage"
                    ? <Coverage site={current} info={info} initialDay={entry.url.searchParams.get("day") || ""} />
                    : <Cameras info={info} site={current}
                    initialDay={entry.url.searchParams.get("day") || ""}
                    />}</Load>}
                </div>}
            </div>
          </WorkspaceActive.Provider>;
        })}
        </main>
      </div>
    </div>
    </FrameSearch.Provider>
    </IndexFeedProvider>
    </UnsavedWorkContext.Provider>
  );
}

const media = (site: string, id: string) =>
  base(site) + "/archive/" + id + "/playback";
export function Watch({
  site,
  id,
  start,
  end,
  at,
  label,
  zone,
  native,
}: {
  site: string;
  id: string;
  start: string;
  end: string;
  at: string;
  label: string;
  zone: string;
  native?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const workspaceActive = useWorkspaceActive();
  const suspended = useRef(false);
  const [offset, set] = useState(0);
  const [useStream, setUseStream] = useState(native !== false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [playRejected, setPlayRejected] = useState(false);
  const [open, show] = useState(false);
  const [eventTime, setEventTime] = useState(at);
  const presentation = usePresentation();
  const [paused, setPaused] = useState(false);
  const playAttempted = useRef(false);
  const pendingSeek = useRef<number | null>(null);
  const correctedPending = useRef(false);
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!workspaceActive && dialog?.open) {
      suspended.current = true;
      dialog.close();
      window.dispatchEvent(new Event("archive-viewer-change"));
    } else if (workspaceActive && open && dialog && !dialog.open) {
      dialog.showModal();
      window.dispatchEvent(new Event("archive-viewer-change"));
    }
  }, [open, workspaceActive]);
  const point = Math.max(0, (millis(open ? eventTime : at) - millis(start)) / 1000);
  const duration = Math.max(0, (millis(end) - millis(start)) / 1000);
  const [jump, move] = useState(0);
  const seek = (n: number) => {
    const video = presentation.video.current;
    const upper =
      useStream && video && Number.isFinite(video.duration) && video.duration > 0.1
        ? video.duration - 0.1
        : duration > 0.1
          ? duration - 0.1
          : 0;
    const target = Math.max(0, Math.min(n, upper));
    setError("");
    setPlayRejected(false);
    move(Math.floor(target));
    set(target);
    if (useStream) {
      pendingSeek.current = target;
      correctedPending.current = false;
      if (video && video.readyState >= 1) {
        if (Math.abs(video.currentTime - target) <= 0.05) {
          pendingSeek.current = null;
          syncStreamReady(video);
          return;
        }
        setLoading(true);
        video.currentTime = target;
        return;
      }
      setLoading(true);
      return;
    }
    pendingSeek.current = null;
    playAttempted.current = false;
    setLoading(true);
  };
  function syncStreamReady(video: HTMLVideoElement) {
    if (video.seeking || video.readyState < 2 || video.videoWidth <= 0) return;
    if (useStream && pendingSeek.current !== null && Number.isFinite(video.duration)) {
      const desired = video.duration > 0.05
        ? Math.max(0, Math.min(pendingSeek.current, video.duration - 0.05))
        : Math.max(0, pendingSeek.current);
      if (Math.abs(video.currentTime - desired) > 0.75 && !correctedPending.current) {
        correctedPending.current = true;
        video.currentTime = desired;
        return;
      }
      pendingSeek.current = null;
      correctedPending.current = false;
    } else if (useStream) {
      pendingSeek.current = null;
      correctedPending.current = false;
    }
    setLoading(false);
    if (useStream) {
      const actual = Math.max(0, video.currentTime);
      set(actual);
      move(Math.floor(actual));
    }
    if (useStream && workspaceActive && !paused && video.paused && !playAttempted.current) {
      playAttempted.current = true;
      void video.play().then(
        () => {
          setPlayRejected(false);
        },
        () => {
          setPlayRejected(true);
          setPaused(true);
        },
      );
    }
  }
  function retryPlayback() {
    setError("");
    setPlayRejected(false);
    playAttempted.current = false;
    pendingSeek.current = offset;
    correctedPending.current = false;
    setPaused(false);
    setUseStream(native !== false);
    setLoading(true);
    setAttempt(n => n + 1);
  }
  const streamUrl = base(site) + "/archive/" + id + "/stream";
  return (
    <>
      <button
        type="button"
        className="watch"
        onClick={() => {
          const initialOffset = Math.max(0, duration > 0.1 ? Math.min(Math.max(0, (millis(at) - millis(start)) / 1000 - 5), duration - 0.1) : 0);
          setPaused(false);
          setPlayRejected(false);
          playAttempted.current = false;
          pendingSeek.current = initialOffset;
          correctedPending.current = false;
          setError("");
          setUseStream(native !== false);
          setEventTime(at);
          move(Math.floor(initialOffset));
          set(initialOffset);
          setLoading(true);
          setAttempt(n => n + 1);
          show(true);
          ref.current?.showModal();
          window.dispatchEvent(new Event("archive-viewer-change"));
        }}
      >
        <Play /> Play footage
      </button>
      <dialog ref={ref} onClose={() => {
        if (suspended.current) suspended.current = false;
        else {
          pendingSeek.current = null;
          correctedPending.current = false;
          setLoading(false);
          show(false);
        }
        window.dispatchEvent(new Event("archive-viewer-change"));
      }} className="viewer">
        <div className="line">
          <strong>
            {label} · {formatSiteDateTime(eventTime, zone)} · {zone}
          </strong>
          <button
            type="button"
            aria-label="Close playback"
            onClick={() => ref.current?.close()}
          >
            <X />
          </button>
        </div>
        {open && !error && (
          <video
            controls
            ref={presentation.connect}
            preload="metadata"
            onLoadStart={() => setLoading(true)}
            onLoadedMetadata={(event) => {
              if (!useStream) return;
              const video = event.currentTarget;
              const target = pendingSeek.current;
              if (target !== null) {
                const desired = Number.isFinite(video.duration) && video.duration > 0.05
                  ? Math.max(0, Math.min(target, video.duration - 0.05))
                  : Math.max(0, target);
                if (desired > 0.05 && Math.abs(video.currentTime - desired) > 0.05) {
                  video.currentTime = desired;
                  return;
                }
              }
              syncStreamReady(video);
            }}
            onSeeking={() => setLoading(true)}
            onSeeked={(event) => syncStreamReady(event.currentTarget)}
            onLoadedData={(event) => syncStreamReady(event.currentTarget)}
            onCanPlay={(event) => syncStreamReady(event.currentTarget)}
            onPlaying={() => {
              setLoading(false);
              setPaused(false);
              setPlayRejected(false);
            }}
            onPause={(event) => {
              setPaused(true);
              if (useStream) {
                const actual = Math.max(0, event.currentTarget.currentTime);
                set(actual);
                move(Math.floor(actual));
              }
            }}
            onPlay={() => {
              setPaused(false);
              setPlayRejected(false);
            }}
            onEnded={(event) => {
              setLoading(false);
              setPaused(true);
              if (useStream) {
                const actual = Math.max(0, event.currentTarget.currentTime);
                set(actual);
                move(Math.floor(actual));
              }
            }}
            autoPlay={!useStream && workspaceActive && !paused}
            muted
            playsInline
            key={attempt + ":" + (useStream ? "stream" : "clip:" + offset)}
            src={useStream ? streamUrl : media(site, id) + "?offset=" + offset}
            onError={() => {
              if (useStream && native !== false) {
                setUseStream(false);
                setLoading(true);
                setAttempt(n => n + 1);
                return;
              }
              setLoading(false);
              setError("No playable footage at this point. Check the recording bounds and source connection.");
            }}
          />
        )}
        {error && (
          <div className="line" role="alert">
            <span>{error}</span>
            <button type="button" className="watch" onClick={retryPlayback}>Retry playback</button>
          </div>
        )}
        {playRejected && !error && (
          <div className="line" role="status">
            <span>Browser paused automatic playback.</span>
            <button type="button" className="watch" onClick={() => {
              const video = presentation.video.current;
              if (video) {
                void video.play().then(() => setPlayRejected(false), () => setPlayRejected(true));
              }
            }}>Resume playback</button>
          </div>
        )}
        <div className="line">
          {open && !error && loading && <small role="status">Loading clip…</small>}
          {open && !error && !loading && !paused && <small>Pause to select a person.</small>}
          {open && !error && paused && <FindPerson presentation={presentation}
            camera={label} start={start} end={end} offset={offset} seconds={15} native={useStream}
            base={media(site, id).replace(/\/playback$/, "")} />}
          <button type="button" disabled={!offset} onClick={() => seek(offset - 15)}>
            ← Earlier
          </button>
          <button type="button" onClick={() => seek(point - 5)}>Return to event</button>
          <span>
            Clip position{" "}
            {clock(new Date(millis(start) + offset * 1000).toISOString(), zone)}
          </span>
          <button type="button" disabled={offset + 15 >= duration} onClick={() => seek(offset + 15)}>Later →</button>
        </div>
        {duration > 15 && <div className="line">
          <input type="range" aria-label="Recording position" min={0}
            max={Math.max(0, Math.ceil(duration)-1)} value={jump}
            onChange={e=>move(Number(e.target.value))}/>
          <button type="button" onClick={()=>seek(jump)}>Jump to {clock(new Date(millis(start)+jump*1000).toISOString(),zone)}</button>
        </div>}
      </dialog>
    </>
  );
}

function Coverage({ site, info, initialDay }: { site: Site; info: Info; initialDay: string }) {
  const [date, setDate] = useState(initialDay);
  return <section className="coverage-page" aria-label="Archive coverage">
    <div className="coverage-heading">
      <h1>Archive coverage</h1>
      <p>Check what you can watch and which times are ready for a person search.</p>
    </div>
    <Load<ArchiveDay> url={base(site.id) + "/archive" + (date ? "?day=" + encodeURIComponent(date) : "")}>
      {day => <CoverageView day={day} site={site.id} zone={site.timezone}
        cameras={info.cameras} locations={info.locations} setDate={setDate} />}
    </Load>
  </section>;
}

function Cameras({ site, info, initialDay }: { site: Site; info: Info; initialDay: string }) {
  const [date, set] = useState(initialDay);
  const [filter, search] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [minute, choose] = useState("");
  const [locations, setLocations] = useState(info.locations);
  const [assignments, setAssignments] = useState<Record<string, string | null>>({});
  useEffect(() => {
    setLocations(info.locations);
    setAssignments({});
  }, [info]);
  const cameras = info.cameras.map(camera => ({
    ...camera, location_id: camera.id in assignments ? assignments[camera.id] : camera.location_id,
  })).filter(camera =>
    camera.name.toLowerCase().includes(filter.trim().toLowerCase()) &&
    (!locationFilter || (camera.location_id ?? "unassigned") === locationFilter)
  );
  return (
    <>
      <div className="line">
        <div>
          <small>RECORDED FOOTAGE</small>
          <h1>Cameras</h1>
        </div>
        <a className="action" href={"/investigate?site=" + site.id}>
          <Search /> Search archive
        </a>
      </div>
      <Load<ArchiveDay>
        loadingLabel="Loading camera recordings..."
        url={
          base(site.id) +
          "/archive" +
          (date ? "?day=" + encodeURIComponent(date) : "")
        }
      >
        {(data) => {
          const target = minute ? data.day + "T" + minute : null;
          const clips = data.recordings.filter((c) => {
            if (!target) return true;
            const local = (value: string) =>
              new Date(value).toLocaleDateString("sv-SE", {
                timeZone: site.timezone,
              }) +
              "T" +
              clock(value, site.timezone).slice(0, 5);
            return (
              local(c.start) <= target &&
              local(new Date(millis(c.end) - 1).toISOString()) >= target
            );
          });
          const available = new Set(
            clips.filter((c) => !c.issue).map((c) => c.camera),
          );
          return (
            <>
              <div className="line filters">
                <input
                  type="date"
                  aria-label="Archive day"
                  value={data.day}
                  onChange={(e) => set(e.target.value)}
                />
                <input
                  type="time"
                  aria-label="Start playback at minute"
                  title="Start the shared clock at this minute"
                  value={minute}
                  onChange={(e) => choose(e.target.value)}
                />
                <button
                  onClick={() => {
                    set("");
                    choose("");
                  }}
                >
                  Latest
                </button>
                <span>
                  {available.size} of {info.cameras.length} cameras with footage{minute ? " in this minute" : ""}
                </span>
                <input
                  type="search"
                  placeholder="Filter cameras"
                  aria-label="Filter cameras"
                  value={filter}
                  onChange={(e) => search(e.target.value)}
                />
                <select aria-label="Filter by location" value={locationFilter}
                  onChange={event => setLocationFilter(event.target.value)}>
                  <option value="">All locations</option>
                  <option value="unassigned">Unassigned</option>
                  {locations.map(place => <option key={place.id} value={place.id}>{place.name}</option>)}
                </select>
              </div>
              {!data.recordings.length && (
                <p className="notice">
                  No recordings catalogued for this selection.{" "}
                  <a href={"/registry?site=" + site.id}>
                    Check folders and scan recordings →
                  </a>
                </p>
              )}
              {!cameras.length && (
                <p>
                  {info.cameras.length
                    ? "No cameras match this filter."
                    : "Add cameras in Setup."}
                </p>
              )}
              {info.sources.some(source => source.adapter === "local-folder") && <details className="source-health"><summary>Recording folder status</summary>
              {info.sources
                .filter((s) => s.adapter === "local-folder")
                .map((s, i) => (
                  <Load<{
                    root_available: boolean;
                    configured_channels: number;
                  }>
                    key={s.id}
                    url={
                      base(site.id) +
                      "/sources/" +
                      s.id +
                      "/discovery/capabilities"
                    }
                  >
                    {(value) => (
                      <p>
                        Source {i + 1} /{" "}
                        {value.root_available
                          ? value.configured_channels +
                            " channel folders connected"
                          : "Check the root folder or channel mapping"}{" "}
                        <a href={"/registry?site=" + site.id}>Manage</a>
                      </p>
                    )}
                  </Load>
                ))}
              </details>}
              <CameraWall key={data.day + ":" + minute}
                site={site.id} zone={site.timezone} day={data} minute={minute}
                cameras={cameras} locations={locations}
                saveLocation={(camera, place, assignment) => {
                  if (place) setLocations(old => old.some(item => item.id === place.id)
                    ? old.map(item => item.id === place.id ? place : item)
                    : [...old, place]);
                  if (assignment !== undefined) setAssignments(old => ({ ...old, [camera]: assignment }));
                }}
                details={(camera, time) => {
                  const list = data.recordings.filter(item => item.camera === camera.id);
                  const current = list.find(item => !item.issue && millis(item.start) <= time && time < millis(item.end));
                  const sample = current || list.find(item => !item.issue);
                  return <>
                    {sample && <Watch site={site.id} id={sample.id} start={sample.start}
                      end={sample.end} at={current ? new Date(time).toISOString() : sample.start}
                      label={camera.name} zone={site.timezone} native={sample.native}/>}
                    {list.length > 0 && <details>
                      <summary>{list.length} {list.length === 1 ? "recording" : "recordings"} · View intervals</summary>
                      {list.map(item => <div className="interval" key={item.id}>
                        <b>{clock(item.start, site.timezone)} – {clock(item.end, site.timezone)}</b>
                        {item.issue ? <p>{item.issue}</p> : <Watch site={site.id} id={item.id}
                          start={item.start} end={item.end} at={item.start} label={camera.name} zone={site.timezone} native={item.native}/>}
                        {item.segments.map(segment => <p key={segment.starts_at}>
                          {clock(segment.starts_at, site.timezone)} – {clock(segment.ends_at, site.timezone)}
                          {" · "}{indexState(segment)}
                        </p>)}
                      </div>)}
                    </details>}
                  </>;
                }}/>
            </>
          );
        }}
      </Load>
    </>
  );
}

const historyStatuses = {
  finished: "Search finished",
  partial: "Partial results",
  in_progress: "In progress",
  expired: "Expired",
  paused: "Paused",
  cancelled: "Cancelled",
  failed: "Failed",
};

type HistoryMetadata = { name: string | null; pinned: boolean; version: number };
type Job = HistoryMetadata & {
  id: string;
  prompt: string | null;
  input_mode: string;
  outcome: keyof typeof historyStatuses;
  saved_journey_id?: string | null;
  start: string;
  end: string;
  camera_count: number | null;
  match_count: number | null;
  total: number;
  done: number;
  failed: number;
  created_at: string;
};

const emptyHistoryFilters = {
  keyword: "", submitted_from: "", submitted_to: "", camera: "", mode: "", status: "",
  journeys: false, pinned: false,
};
const historyPageSize = 25;

function Past({ site }: { site: Site }) {
  const workspaceActive = useWorkspaceActive();
  const [filters, setFilters] = useState(emptyHistoryFilters);
  const [applied, apply] = useState(emptyHistoryFilters);
  const [offset, page] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [issue, setIssue] = useState("");
  const [notice, setNotice] = useState("");
  const [editing, edit] = useState<string>();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState<string>();
  const requestInFlight = useRef(false);
  const when = (value: string) => formatSiteDateTime(value, site.timezone);
  const dayKey = (value: string | number) =>
    new Date(value).toLocaleDateString("sv-SE", { timeZone: site.timezone });
  const today = dayKey(Date.now());
  const yesterday = new Date(Date.parse(today) - 86400000).toISOString().slice(0, 10);
  const dayLabel = (day: string) => day === today ? "Today" : day === yesterday ? "Yesterday" :
    new Date(day + "T00:00Z").toLocaleDateString("en-GB", {
      day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
    });
  const endpoint = base(site.id) + "/investigations";
  const params = new URLSearchParams({
    offset: String(offset), limit: String(historyPageSize + 1), refresh: String(refresh),
  });
  Object.entries(applied).forEach(([key, value]) => {
    if (value) params.set(key, String(value));
  });

  function updateFilters(next: typeof filters) {
    setFilters(next);
    apply(next);
    page(0);
    setIssue("");
    setNotice("");
    edit(undefined);
  }

  function submitFilters(event: FormEvent) {
    event.preventDefault();
    if (filters.submitted_from && filters.submitted_to && filters.submitted_to < filters.submitted_from) {
      setIssue("Choose a submission end date on or after the start date.");
      return;
    }
    updateFilters({ ...filters, keyword: filters.keyword.trim() });
  }

  async function save(job: Job, changes: Partial<HistoryMetadata>) {
    if (requestInFlight.current) return;
    requestInFlight.current = true;
    setBusy(job.id);
    setIssue("");
    setNotice("");
    try {
      await read<HistoryMetadata>(endpoint + "/" + job.id + "/metadata", "PUT", {
        name: job.name, pinned: job.pinned, ...changes, version: job.version,
      });
      if (applied.keyword || (applied.pinned && changes.pinned === false)) page(0);
      setRefresh(value => value + 1);
      edit(undefined);
      setNotice("Shared History details updated.");
    } catch (error) {
      edit(undefined);
      setIssue(error instanceof Error ? error.message : "Could not update History.");
      setRefresh(value => value + 1);
    } finally {
      requestInFlight.current = false;
      setBusy(undefined);
    }
  }

  return <div className="history-page" aria-labelledby="history-heading">
    <header className="history-header">
      <div><h1 id="history-heading">Search history</h1>
      <p>Find an earlier search or reopen a saved journey.</p></div>
      <a className="watch" href={"/investigate?site=" + site.id}>Start a search</a>
    </header>
    <div className="history-shortcuts" role="group" aria-label="Quick filters">
      <button type="button" className="watch" aria-pressed={applied.journeys}
        onClick={() => updateFilters({ ...applied, journeys: !applied.journeys })}>Saved journeys</button>
      <button type="button" className="watch" aria-pressed={applied.pinned}
        onClick={() => updateFilters({ ...applied, pinned: !applied.pinned })}>Pinned searches</button>
    </div>
    <form className="history-filters" onSubmit={submitFilters}>
      <label>Search History
        <input type="search" maxLength={200} placeholder="Name or description" value={filters.keyword}
          onChange={e => setFilters({ ...filters, keyword: e.target.value })} />
      </label>
      <details>
        <summary>More filters</summary>
        <div className="history-filter-grid">
          <label>Submitted from <input type="date" value={filters.submitted_from}
            onChange={e => setFilters({ ...filters, submitted_from: e.target.value })} /></label>
          <label>Submitted through <input type="date" value={filters.submitted_to}
            onChange={e => setFilters({ ...filters, submitted_to: e.target.value })} /></label>
          <label>Camera
            <Load<Info> url={base(site.id)}>{info =>
              <select aria-label="Camera" value={filters.camera} onChange={e => setFilters({ ...filters, camera: e.target.value })}>
                <option value="">All cameras</option>
                {info.cameras.map(camera => <option key={camera.id} value={camera.id}>{camera.name}</option>)}
              </select>}
            </Load>
          </label>
          <label>Search type
            <select value={filters.mode} onChange={e => setFilters({ ...filters, mode: e.target.value })}>
              <option value="">Any type</option><option value="text">Text</option>
              <option value="image">Photo</option><option value="combined">Photo + text</option>
            </select>
          </label>
          <label>Status
            <select value={filters.status} onChange={e => setFilters({ ...filters, status: e.target.value })}>
              <option value="">Any status</option>
              {Object.entries(historyStatuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
        </div>
      </details>
      <div className="history-actions">
        <button className="action">Apply filters</button>
        <button className="watch" type="button" onClick={() => updateFilters(emptyHistoryFilters)}>Clear filters</button>
      </div>
      <small>Submission dates use {site.timezone}. Names and pins are shared for this site.</small>
    </form>
    {issue && <p role="alert">{issue}</p>}
    {notice && <p role="status">{notice}</p>}
    <Load<Job[]> url={endpoint + "?" + params}>
      {jobs => {
        const groups = new Map<string, Job[]>();
        for (const job of jobs.slice(0, historyPageSize)) {
          const key = dayKey(job.created_at);
          if (!groups.has(key)) groups.set(key, []);
          groups.get(key)!.push(job);
        }
        return <>
          {!jobs.length && <p>{offset ? "No searches on this page." : "No searches match these filters."}</p>}
          {[...groups].map(([day, group]) => <section key={day} className="history-day">
            <h2>{dayLabel(day)}</h2>
            {group.map(job => {
              const title = job.name || job.prompt || "Search by photo";
              const href = "/investigate?" + new URLSearchParams({ site: site.id, request: job.id });
              return <article className="panel history-card" key={job.id} aria-label={title}>
                <div className="history-card-title">
                  <div><h3>{title}</h3><span>{inputLabel(job.input_mode)} / {historyStatuses[job.outcome]}</span></div>
                  <button type="button" className="watch" disabled={!!busy}
                    aria-pressed={job.pinned} onClick={() => void save(job, { pinned: !job.pinned })}>
                    {job.pinned ? "Unpin search" : "Pin search"}
                  </button>
                </div>
                <dl className="history-card-times">
                  <div><dt>Recorded footage</dt><dd>{when(job.start)} to {when(job.end)}</dd></div>
                  <div><dt>Search submitted</dt><dd>{when(job.created_at)}</dd></div>
                </dl>
                <p>{job.camera_count == null ? "Camera count unavailable" : pluralCount(job.camera_count, "camera")}
                  {" / "}{job.match_count == null ? "Match count unavailable" : pluralCount(job.match_count, "possible match", "possible matches")}</p>
                <div className="history-actions">
                  <a className="watch" href={href}>View results</a>
                  {job.saved_journey_id && <a className="watch" href={href + "&journey=" + job.saved_journey_id}>Open saved journey</a>}
                  <button type="button" className="watch" disabled={!!busy} onClick={() => {
                    edit(job.id);
                    setName(job.name ?? "");
                  }}>Rename</button>
                </div>
                {editing === job.id && <form className="history-name" onSubmit={e => {
                  e.preventDefault();
                  void save(job, { name: name.trim() || null });
                }}>
                  <label>Investigation name <input maxLength={100} value={name}
                    placeholder="Leave blank to use the original description" onChange={e => setName(e.target.value)} /></label>
                  <button className="watch" disabled={!!busy}>Save name</button>
                  <button type="button" className="watch" disabled={!!busy} onClick={() => edit(undefined)}>Cancel</button>
                </form>}
                <details><summary>Details</summary>
                  {job.name && <p>Original description: {job.prompt || "Photo search"}</p>}
                  <p>{job.done} of {job.total} processing jobs complete. {job.failed} with issues.</p>
                </details>
              </article>;
            })}
          </section>)}
          <nav className="history-actions history-pages" aria-label="History pages">
            <button disabled={!offset} onClick={() => page(offset - historyPageSize)}>Previous</button>
            <span>Page {offset / historyPageSize + 1}</span>
            <button disabled={jobs.length <= historyPageSize} onClick={() => page(offset + historyPageSize)}>Next</button>
          </nav>
        </>;
      }}
    </Load>
  </div>;
}

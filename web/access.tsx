import { createContext, useContext, useRef, useEffect, useState, type FormEvent, type ReactNode } from "react";
import "./access.css";
import { SearchPlan } from "./search-plan";

type Session = {mode: "setup" | "login" | "signed-in" | "development"; can_search?: boolean; role?: "admin" | "operator"; username?: string};
const Account = createContext<string | undefined>(undefined);

async function request<T = Session>(action: string, data?: object): Promise<T> {
  const response = await fetch("/v2/access/" + action, {
    method: data ? "POST" : "GET", cache: "no-store",
    headers: data ? {"Content-Type":"application/json"} : {},
    body: data ? JSON.stringify(data) : undefined,
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Check the account details.");
  return result;
}

export function SignOut() {
  const username = useContext(Account);
  if (!username) return null;
  return <button type="button" title={username} onClick={async () => {
    try {
      await request("logout", {});
      new BroadcastChannel("personreid-access").postMessage("logout");
      location.replace("/");
    } catch {
      location.reload();
    }
  }}>Sign out</button>;
}

export function AccessGate({children}: {children: ReactNode}) {
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (import.meta.env.VITE_LOCAL_INSTALL !== "1") return;
    let active = true;
    const check = () => request("session").then(value => {
      if (!active) return;
      if (session?.username && value.username !== session.username) location.replace("/");
      else setSession(value);
    }).catch(() => {
      if (active) {
        setSession(undefined);
        setError("Unable to check access. Check the local service and reload.");
      }
    });
    const refresh = () => { if (document.visibilityState === "visible") void check(); };
    const channel = new BroadcastChannel("personreid-access");
    channel.onmessage = () => location.replace("/");
    if (!session) void check();
    const timer = session?.username ? window.setInterval(check, 30000) : undefined;
    window.addEventListener("pageshow", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      active = false;
      clearInterval(timer);
      channel.close();
      window.removeEventListener("pageshow", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [session?.username, session?.mode]);

  if (import.meta.env.VITE_LOCAL_INSTALL !== "1") return children;
  if (session?.mode === "signed-in") return <Account.Provider value={session.username}>{session.role === "operator" ? <OperatorView canSearch={!!session.can_search} /> : children}</Account.Provider>;
  const setup = session?.mode === "setup";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await request("login", Object.fromEntries(new FormData(event.currentTarget)));
      setSession(await request("session"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sign-in failed. Try again.");
    } finally { setBusy(false); }
  }
  return <main className="access-page">
    <form onSubmit={submit}>
      <strong>PersonReId</strong>
      <h1>{!session ? "Checking access" : setup ? "Create your administrator account" : "Sign in"}</h1>
      {session && <>
        {setup && <label>Installation code<input required name="setup_code" autoComplete="off" type="password" /></label>}
        <label>Username<input required name="username" autoComplete="username" maxLength={48} pattern="[A-Za-z0-9_.\-]+" /></label>
        <label>Password<input required name="password" autoComplete={setup ? "new-password" : "current-password"} type="password" minLength={setup ? 12 : 1} maxLength={256} /></label>
        {setup && <small>Use at least 12 characters for your password.</small>}
        <button disabled={busy}>{setup ? "Create account" : "Sign in"}</button>
      </>}
      {error && <p role="alert">{error}</p>}
      {!session && error && <button type="button" onClick={() => location.reload()}>Reload</button>}
    </form>
  </main>;
}

type Directory = {
  accounts: {username:string; enabled:boolean; can_search:boolean; cameras:string[]}[];
  cameras: {id:string; name:string; site:string}[];
};

export function Operators() {
  const admin = useContext(Account);
  const dialog = useRef<HTMLDialogElement>(null);
  const [directory, setDirectory] = useState<Directory>();
  const [name, setName] = useState("");
  const [permit, setPermit] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  if (!admin) return null;

  async function open() {
    setName(""); setPermit(false); setSelected([]); setMessage(""); setDirectory(undefined);
    dialog.current?.showModal();
    try { setDirectory(await request<Directory>("operators")); }
    catch { setMessage("Unable to load accounts. Close and try again."); }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected.length && !confirm("Disable " + name + " and sign them out?")) return;
    const account = name ? {username:name} : Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    try {
      await request("operators", {...account, cameras:selected, can_search:permit});
      dialog.current?.close();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Unable to save access.");
    } finally { setBusy(false); }
  }
  return <>
    <button type="button" onClick={open}>Operators</button>
    <AuditLog />
    <dialog ref={dialog} className="operator-dialog" aria-label="Operator access"
      onCancel={e => {if (busy) e.preventDefault();}}
      onClose={() => setDirectory(undefined)}>
      <form onSubmit={save}>
        <h2>Operator access</h2>
        {directory && <>
          <label>Account
            <select value={name} onChange={e => {
              setName(e.target.value); setMessage("");
              setPermit(!!directory.accounts.find(a => a.username === e.target.value)?.can_search);
              setSelected(directory.accounts.find(a => a.username === e.target.value)?.cameras ?? []);
            }}>
              <option value="">Create an operator</option>
              {directory.accounts.map(a => <option key={a.username} value={a.username}>{a.username}{a.enabled ? "" : " (disabled)"}</option>)}
            </select>
          </label>
          {!name && <>
            <label>Username<input required name="username" autoComplete="off" maxLength={48} pattern="[A-Za-z0-9_.\-]+" /></label>
            <label>Password (12 characters minimum)<input required type="password" name="password" autoComplete="new-password" minLength={12} maxLength={256}/></label>
          </>}
          <fieldset>
            <legend>Allow playback on these cameras</legend>
            {!directory.cameras.length && <p>Add cameras in Setup first.</p>}
            {directory.cameras.map(c => <label key={c.id}>
              <input type="checkbox" checked={selected.includes(c.id)} onChange={e =>
                setSelected(e.target.checked ? [...selected,c.id] : selected.filter(id => id !== c.id))}/>
              {c.site} / {c.name}
            </label>)}
          </fieldset>
          <label className="permission-check">
            <input type="checkbox" checked={permit} onChange={e => setPermit(e.target.checked)}/>
            Allow photo and text search on selected cameras
          </label>
          {name && <small>Saving signs this operator out. Clear all cameras to disable access.</small>}
        </>}
        {message && <p role="alert">{message}</p>}
        <footer>
          <button type="button" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
          {directory && <button type="submit" disabled={busy || (!name && !selected.length)}>
            {name ? (selected.length ? "Save access" : "Disable operator") : "Create operator"}
          </button>}
        </footer>
      </form>
    </dialog>
  </>;
}

type Recording = {id:string;site_id:string;site:string;camera:string;timezone:string;starts_at:string;ends_at:string};

type Assigned = {id:string; name:string; site_id:string; site:string; timezone:string; location_id:string|null; location:string|null};
type Coverage = {camera_id:string; name:string; searchable_seconds:number; eligible_seconds:number};

function OperatorView({canSearch}: {canSearch:boolean}) {
  const [assigned,setAssigned] = useState<Assigned[]>([]);
  const [site,setSite] = useState("");
  const [coverage,setCoverage] = useState<Coverage[]>();
  const [problem,setProblem] = useState(false);
  useEffect(() => {
    let active = true;
    request<Assigned[]>("assigned").then(rows => {
      if (active) {setAssigned(rows); setSite(rows[0]?.site_id ?? "");}
    }).catch(() => {if (active) setProblem(true);});
    return () => {active=false;};
  },[]);
  useEffect(() => {
    if (!site) return;
    let active = true;
    const check = async () => {
      try {
        const response = await fetch("/v2/sites/"+site+"/indexing-schedules/coverage",{cache:"no-store"});
        if (!response.ok) throw Error();
        const data = await response.json();
        if (active) {setCoverage(data.cameras); setProblem(false);}
      } catch {if (active) {setCoverage(undefined); setProblem(true);}}
    };
    void check();
    const timer=window.setInterval(check,30000);
    return () => {active=false;clearInterval(timer);};
  },[site]);
  const sites = Array.from(new Map(assigned.map(row => [row.site_id,row])).values());
  const rows = assigned.filter(row => row.site_id===site);
  const places = rows.flatMap(row => row.location_id && row.location ?
    [{id:row.location_id,name:row.location,parent_id:null}] : []);
  return <main className="operator-view">
    <div className="operator-heading"><h1>My cameras</h1><SignOut /></div>
    {problem && <p role="alert">Unable to check access or coverage. <button onClick={() => location.reload()}>Reload</button></p>}
    {sites.length > 0 && <label>Site <select value={site} onChange={e => {setCoverage(undefined);setSite(e.target.value);}}>
      {sites.map(row => <option key={row.site_id} value={row.site_id}>{row.site} ({row.timezone})</option>)}
    </select></label>}
    <section className="assigned-coverage" id="assigned-coverage">
      <h2>{canSearch ? "Searchable footage" : "Index coverage"}</h2>
      <p>{canSearch ? "You can search indexed footage and play all assigned recordings." : "You have playback access. Ask your administrator to enable person search."}</p>
      <div className="coverage-cards">{coverage?.map(c => {
        const percent = c.eligible_seconds ? Math.min(100,100*c.searchable_seconds/c.eligible_seconds) : 0;
        return <div key={c.camera_id}>
          <strong>{c.name}</strong>
          <progress max={100} value={percent} aria-label={c.name+" indexed footage"} />
          <small>{c.eligible_seconds ? Math.floor(percent)+"% indexed of "+(c.eligible_seconds/60).toFixed(1)+" min" : "No eligible footage"}</small>
        </div>;
      })}</div>
    </section>
    {canSearch && rows.length>0 && <SearchPlan key={site} initial={site} resume="" setRequestUrl={()=>{}}
      assigned={{site:{id:site,name:rows[0].site,timezone:rows[0].timezone}, cameras:rows,
      locations:Array.from(new Map(places.map(place => [place.id,place])).values())}}/>}
    <Playback key={site} site={site}/>
  </main>;
}

function Playback({site}:{site:string}) {
  const [offset,setOffset] = useState(0);
  const [items,setItems] = useState<Recording[]>();
  const [failed,setFailed] = useState(false);
  const [current,setCurrent] = useState<Recording>();
  const [videoError,setVideoError] = useState(false);
  useEffect(() => {
    let live = true;
    setItems(undefined); setFailed(false); setCurrent(undefined);
    if (!site) return;
    request<Recording[]>("recordings?site="+site+"&offset="+offset)
      .then(rows => { if (live) setItems(rows); })
      .catch(() => { if (live) setFailed(true); });
    return () => { live=false; };
  },[offset,site]);
  return <section id="my-recordings" className="operator-recordings">
    <h2>My recordings</h2>
    {failed ? <button onClick={() => location.reload()}>Retry loading recordings</button> :
      !items ? <p>Loading recordings...</p> : !items.length && <p>No recordings available here.</p>}
    {current && <section>
      <h2>{current.site} / {current.camera}</h2>
      <video key={current.id} controls autoPlay muted playsInline onError={() => setVideoError(true)}
        src={"/v2/sites/"+current.site_id+"/archive/"+current.id+"/stream"}/>
      {videoError && <p role="alert">Unable to play this recording. Check access and browser format support.</p>}
    </section>}
    {items?.map(row => <button type="button" key={row.id} aria-pressed={current?.id===row.id}
      onClick={() => { setCurrent(row); setVideoError(false); document.getElementById("my-recordings")?.scrollIntoView(); }}>
      <strong>{row.site} / {row.camera}</strong>{" "}
      {new Date(row.starts_at).toLocaleString("en-GB",{timeZone:row.timezone})} {row.timezone}
    </button>)}
    <footer>
      {offset>0 && <button onClick={() => setOffset(offset-100)}>Previous</button>}
      {items?.length===100 && <button onClick={() => setOffset(offset+100)}>Next</button>}
    </footer>
  </section>;
}

type LogEntry = {id:number; occurred_at:string; actor:string; action:string; outcome:string};
function AuditLog() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [entries, setEntries] = useState<LogEntry[]>();
  const [error, setError] = useState(false);
  async function show() {
    setEntries(undefined); setError(false);
    dialog.current?.showModal();
    try { setEntries(await request<LogEntry[]>("events")); }
    catch { setError(true); }
  }
  return <>
    <button type="button" onClick={show}>Access log</button>
    <dialog className="operator-dialog" ref={dialog} aria-label="Access log">
      <button type="button" onClick={() => dialog.current?.close()}>Close</button>
      <h2>Recent access</h2>
      <p>Last 100 entries. Allowed means permission was granted. The operation may still have failed.</p>
      {error ? <p role="alert">Cannot load the log.</p> : !entries ? <p>Loading...</p> :
        entries.map(item => <p key={item.id}><strong>{item.actor} / {item.outcome}</strong><br/>
          {new Date(item.occurred_at).toLocaleString()}<br/>{item.action}</p>)}
    </dialog>
  </>;
}

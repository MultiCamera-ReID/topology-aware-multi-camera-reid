import {useEffect,useState,type FormEvent} from "react";
import { Camera, Plus } from "lucide-react";
import { ArchiveSetup } from "./archive-setup";
import { writeStorage } from "./browser-storage";
import { IndexingPanel } from "./indexing-panel";
import "./registry.css";

type Entry={id:string; name:string};
type Snapshot={
  locations:(Entry & {parent_id:string|null})[];
  cameras:(Entry & {location_id:string|null})[];
  sources:{id:string;adapter:string;secret_configured:boolean;settings:Record<string,unknown>}[];
  bindings:{id:string;camera_id:string;source_id:string;channel:string;starts_at:string;ends_at:string|null}[];
};
type DiscoveryResult={
  candidate_count:number;truncated:boolean;
  next_cursor:{channel:string;path:string}|null;
  candidates:{channel:string;relative_path:string;bytes:number;starts_at:string|null;
    modified_ns:string;time_issue:string|null;channel_mapped:boolean;registered:boolean;
    changed_since_registration:boolean;needs_review:boolean}[];
  issues:{channel:string;file:string;reason:string}[];
};
type ReconcileResult={checked_count:number;missing:{relative_path:string;revision_id:string}[];
  changed:{relative_path:string;revision_id:string}[];
  needs_review:{relative_path:string;revision_id:string}[];has_more:boolean;next_cursor:string|null};
type Preview={codec:string;width:number;height:number;duration_us:number|null;jpeg_base64:string};
type Candidate={channel:string;relative_path:string;bytes:number;starts_at:string|null;
  modified_ns:string;time_issue:string|null;channel_mapped:boolean;registered:boolean;
  changed_since_registration:boolean;needs_review:boolean};
const root="/v2/sites";

async function request<T>(path:string,method="GET",body?:object):Promise<T>{
  const response=await fetch(root+path,{method,headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  if(!response.ok){
    const error=await response.json().catch(()=>null);
    throw new Error(typeof error?.detail==="string"?error.detail:"Check registry fields and database availability.");
  }
  return response.json();
}

type SiteKind = "standard" | "demo" | "qa";
type Site = Entry & {timezone:string; site_kind?: SiteKind};

export function SiteForm({current, beforeSave, allowTestSites = false}:{current?:Site; beforeSave?:()=>boolean; allowTestSites?:boolean}) {
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [zone,setZone]=useState(current?.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone);
  const [siteKind,setSiteKind]=useState<SiteKind>(current?.site_kind ?? "standard");
  const [confirmed,confirmZone]=useState(false);
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if (!confirmed || busy || (beforeSave && !beforeSave())) return;
    const fields={...Object.fromEntries(new FormData(event.currentTarget)), ...(allowTestSites ? {site_kind: siteKind} : {})};
    setBusy(true);
    try {
      const site=await request<Site>(current?"/"+current.id:"",current?"PUT":"POST",fields);
      writeStorage("local","archive.site",site.id);
      location.assign("/registry?site="+site.id);
    }catch(reason){setError(String(reason));setBusy(false);}
  }
  return <form className="siteForm" onSubmit={save}>
    <label>Site name<input name="name" required maxLength={100} placeholder="Main campus" defaultValue={current?.name}/></label>
    <label>Time zone<input name="timezone" required list="site-zones" value={zone}
      onChange={e=>{setZone(e.target.value);confirmZone(false);}}/></label>
    <datalist id="site-zones">{Intl.supportedValuesOf?.("timeZone").map(z=><option key={z} value={z}/>)}</datalist>
    {allowTestSites && <label>Site classification
      <select name="site_kind" value={siteKind} onChange={e=>setSiteKind(e.target.value as SiteKind)}>
        <option value="standard">Standard (visible to operators)</option>
        <option value="demo">Demo (hidden from operator mode)</option>
        <option value="qa">QA / test (hidden from operator mode)</option>
      </select>
    </label>}
    <label className="zoneConfirm"><input type="checkbox" required checked={confirmed} onChange={e=>confirmZone(e.target.checked)}/>
      My recordings use {zone || "this time zone"}</label>
    {error && <p role="alert">{error}</p>}
    <button disabled={!confirmed||busy}>{current?"Save site":"Create site"}</button>
  </form>;
}

export function Registry({current}:{current?:Site}){
  const site=current?.id || "";
  const [data,setData]=useState<Snapshot>();
  const [edit,setEdit]=useState("");
  const [manage, setManage] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const [sourceEdit,setSourceEdit]=useState("");
  const [discovery,setDiscovery]=useState<DiscoveryResult>();
  const [reconciliation,setReconciliation]=useState<ReconcileResult>();
  const [manualTimes,setManualTimes]=useState<Record<string,string>>({});
  const [reviewedCandidates,setReviewedCandidates]=useState<Record<string,boolean>>({});
  const [selectedPaths,setSelectedPaths]=useState<string[]>([]);
  const [importProgress,setImportProgress]=useState("");
  const [previews,setPreviews]=useState<Record<string,Preview>>({});
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);

  const camera=data?.cameras.find(row=>row.id===edit);
  const [cameraFilter,setCameraFilter]=useState("");
  const [unassigned,setUnassigned]=useState(false);
  const [selectedCameras,setSelectedCameras]=useState<string[]>([]);
  const [bulkStatus,setBulkStatus]=useState("");
  const [cameraPreview,setCameraPreview]=useState<{camera:string; clip?:string}>();
  const filteredCameras=data?.cameras.filter(c=>{
    const location=data.locations.find(place=>place.id===c.location_id)?.name ?? "";
    const channels=data.bindings.filter(binding=>binding.camera_id===c.id&&!binding.ends_at);
    return (!unassigned||!c.location_id) &&
      [c.name,location,...channels.map(binding=>binding.channel)].some(value=>
        value.toLowerCase().includes(cameraFilter.trim().toLowerCase()));
  }) ?? [];

  async function assignLocations(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=event.currentTarget;
    const fields=new FormData(form);
    const choice=String(fields.get("location") ?? "");
    const name=String(fields.get("new_location") ?? "").trim();
    if(!selectedCameras.length)return;
    if(!choice&&!name){
      setError("Choose an existing location, create one, or remove the current assignment.");
      return;
    }
    setBusy(true);setError("");setBulkStatus("");
    try{
      const updated=await request<{updated:number}>("/"+site+"/cameras/bulk/location","PUT",{
        camera_ids:selectedCameras,
        location_id:name||choice==="unassigned"?null:choice,
        new_location_name:name||null
      });
      setData(await request<Snapshot>("/"+site));
      setSelectedCameras([]);
      setBulkStatus(`Updated location for ${updated.updated} ${updated.updated===1?"camera":"cameras"}.`);
    }catch(reason){setError(String(reason))}
    finally{setBusy(false)}
  }

  async function previewCamera(id:string){
    setError("");setBusy(true);
    try{
      const day=await request<{recordings:{camera:string;id:string;issue:string|null;native:boolean}[]}>("/"+site+"/archive");
      setCameraPreview({camera:id,clip:day.recordings.find(item=>item.camera===id&&!item.issue)?.id});
    }catch(reason){setError(String(reason))}
    finally{setBusy(false)}
  }

  useEffect(()=>{
    if(!site)return;
    let active=true;
    request<Snapshot>("/"+site).then(snapshot=>{if(active)setData(snapshot);})
      .catch(e=>{if(active)setError(String(e));});
    return ()=>{active=false;};
  },[site]);

  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=event.currentTarget;
    const fields=Object.fromEntries(new FormData(form));
    const kind=form.dataset.kind;
    setBusy(true);
    setError("");
    try{
      let id=site;
      if(kind==="source-edit"){
        const channel_paths=Object.fromEntries(String(fields.channel_paths||"").split("\n")
          .map(line=>line.trim()).filter(Boolean).map(line=>{
            const split=line.indexOf("=");return [line.slice(0,split).trim(),line.slice(split+1).trim()];
          }).filter(([channel,path])=>channel&&path));
        const changes:Record<string,unknown>={
          adapter:fields.adapter,
          settings:{root:fields.root,channel_paths,filename_time_format:fields.filename_time_format,
            clock_revision:fields.clock_revision}
        };
        if(fields.secret_ref)changes.secret_ref=fields.secret_ref;
        await request("/"+site+"/sources/"+sourceEdit,"PUT",changes);
        setSourceEdit("");
      }else if(kind==="source-create"){
        const channel_paths=Object.fromEntries(String(fields.channel_paths||"").split("\n")
          .map(line=>line.trim()).filter(Boolean).map(line=>{
            const split=line.indexOf("=");return [line.slice(0,split).trim(),line.slice(split+1).trim()];
          }).filter(([channel,path])=>channel&&path));
        await request("/"+site+"/sources","POST",{
          adapter:fields.adapter,settings:fields.adapter==="local-folder"?{
            root:fields.root,channel_paths,filename_time_format:fields.filename_time_format,
            clock_revision:fields.clock_revision
          }:{}
        });
      }else if(kind==="end"){
        await request("/"+site+"/bindings/"+form.dataset.binding+"/end","PUT",fields);
      }else if(kind==="bindings"){
        await request("/"+site+"/cameras/"+edit+"/bindings","POST",{
          ...fields,ends_at:fields.ends_at||null
        });
      }else if(kind==="recordings"){
        await request("/"+site+"/recordings","POST",{
          ...fields,binding_id:form.dataset.binding
        });
      }else if(kind==="locations"){
        await request("/"+site+"/locations","POST",{...fields,parent_id:fields.parent_id||null});
      }else{
        await request("/"+site+"/cameras"+(edit?"/"+edit:""),edit?"PUT":"POST",
          {...fields,location_id:fields.location_id||null});
      }
      if(kind!=="cameras"||!edit)form.reset();
      setData(await request<Snapshot>("/"+id));
    }catch(e){setError(String(e))}
    finally{setBusy(false)}
  }

  const options=data?.locations.map(place=><option key={place.id} value={place.id}>
    {data.locations.find(p=>p.id===place.parent_id)?.name} {place.name}
  </option>);
  const configuredSource=data?.sources.find(source=>source.id===sourceEdit);
  const sourceSettings=configuredSource?.settings||{};
  const channelPaths=sourceSettings.channel_paths&&typeof sourceSettings.channel_paths==="object"
    ?Object.entries(sourceSettings.channel_paths as Record<string,string>).map(([channel,path])=>`${channel}=${path}`).join("\n"):"";
  async function registerSelected(){
    if(!discovery||!sourceEdit)return;
    const chosen=discovery.candidates.filter(item=>selectedPaths.includes(item.relative_path));
    if(!chosen.length)return;
    setBusy(true);setError("");
    const completed:string[]=[];
    try{
      for(let index=0;index<chosen.length;index++){
        const item=chosen[index];
        setImportProgress(`Registering ${index+1} of ${chosen.length}: ${item.relative_path}`);
        try{
          await request("/"+site+"/sources/"+sourceEdit+"/discovery/import","POST",{
            channel:item.channel,relative_path:item.relative_path,
            starts_at:manualTimes[item.relative_path]||undefined,
            observed_bytes:item.bytes,observed_modified_ns:item.modified_ns
          });
          completed.push(item.relative_path);
        }catch(error){
          setError(`${item.relative_path}: ${String(error)}`);
          break;
        }
      }
      setSelectedPaths(old=>old.filter(path=>!completed.includes(path)));
      setImportProgress(`Registered ${completed.length} of ${chosen.length}.`);
      setDiscovery(await request<DiscoveryResult>("/"+site+"/sources/"+sourceEdit+"/discovery","POST",{limit:1000}));
      setReconciliation(undefined);
      setSelectedPaths([]);
    }catch(error){setError(String(error))}
    finally{setBusy(false)}
  }
  return <main className="registryPage">
    <h1>{current?"Archive setup":"Set up your first site"}</h1>
    {!current && <section className="firstSite"><p>Give this building or campus a name. Confirm the local time used by its cameras.</p><SiteForm/></section>}
    {current&&!data&&!error&&<p role="status">Loading cameras...</p>}
    {error&&<p role="alert">{error}</p>}
    <fieldset disabled={busy}>
      {data&&current&&<ArchiveSetup key={"archive-"+site} site={site} zone={current.timezone} bindings={data.bindings} locations={data.locations} cameras={data.cameras} refresh={async()=>{
        setData(await request<Snapshot>("/"+site));
      }}/>}
      {data&&current&&<IndexingPanel key={site+current.timezone} site={site} zone={current.timezone}
        assignLocations={ids=>{
          setManage(true);
          setSelectedCameras(ids);
          requestAnimationFrame(()=>document.querySelector<HTMLSelectElement>(".setupBulk select")?.focus());
        }}
        editCamera={id=>{
          setManage(true);
          if(id){setShowEditor(true);setEdit(id);}
          requestAnimationFrame(()=>document.getElementById(id?"camera-editor":"setup-cameras")?.focus());
        }}
        cameras={data.cameras.filter(camera=>data.bindings.some(binding=>binding.camera_id===camera.id &&
          data.sources.some(source=>source.id===binding.source_id && source.adapter==="local-folder")))}/>}
      {data&&current&&<details className="setup-management" open={manage}
        onToggle={event=>setManage(event.currentTarget.open)}>
        <summary>Camera names and locations <small>{data.cameras.length} registered &middot; {data.cameras.filter(c=>!c.location_id).length} unassigned</small></summary>
        <div className="registryGrid">
        <section>
          <h2 id="setup-cameras" tabIndex={-1}>Camera names and locations</h2>
          <button onClick={()=>{setEdit("");setShowEditor(true);requestAnimationFrame(()=>document.getElementById("camera-editor")?.focus());}}><Plus size={16}/> Add camera</button>
          <label>Filter cameras<input type="search" value={cameraFilter} onChange={event=>setCameraFilter(event.target.value)}/></label>
          <label className="guidedCheck"><input type="checkbox" checked={unassigned}
            onChange={event=>setUnassigned(event.target.checked)}/> Unassigned only</label>
          {!!filteredCameras.length&&<div className="setupActions">
            <button type="button" className="setupSecondary" onClick={()=>setSelectedCameras(previous=>
              [...new Set([...previous,...filteredCameras.map(c=>c.id)])])}>Select matching cameras</button>
            {!!selectedCameras.length&&<button type="button" className="setupSecondary"
              onClick={()=>setSelectedCameras([])}>Clear camera selection</button>}
          </div>}
          {filteredCameras.map(c=><div className="setupCameraRow" key={c.id}>
            <input type="checkbox" aria-label={"Select "+c.name} checked={selectedCameras.includes(c.id)}
              onChange={event=>setSelectedCameras(previous=>event.target.checked
                ? [...previous,c.id] : previous.filter(id=>id!==c.id))}/>
            <button className="registryRow" aria-pressed={edit===c.id} onClick={()=>{setEdit(c.id);setShowEditor(true);requestAnimationFrame(()=>document.getElementById("camera-editor")?.focus());}}>
              <Camera size={17}/><strong>{c.name}</strong>
              <small>{data.bindings.filter(b=>b.camera_id===c.id&&!b.ends_at).map(b=>b.channel).join(" · ") || "No active source"}</small>
              <span>{data.locations.find(l=>l.id===c.location_id)?.name||"Unassigned"}</span>
            </button>
          </div>)}
          {bulkStatus&&<p role="status">{bulkStatus}</p>}
          {!!selectedCameras.length&&<form className="setupBulk" onSubmit={assignLocations}>
            <h3>Assign location to {selectedCameras.length} {selectedCameras.length===1?"camera":"cameras"}</h3>
            <p>{data.cameras.filter(c=>selectedCameras.includes(c.id)).map(c=>c.name).join(", ")}</p>
            <label>Location for selected cameras<select name="location" defaultValue="">
              <option value="">Choose an option</option>
              <option value="unassigned">Remove location assignment</option>
              {options}
            </select></label>
            <label>Or create a location<input name="new_location" maxLength={100}/></label>
            <button>Apply location to selected cameras</button>
          </form>}
        </section>
        <section>
          {showEditor ? <>
          <h2 id="camera-editor" tabIndex={-1}>{camera?camera.name:"Register a camera manually"}</h2>
          {camera&&<p>Change the display name or choose a location for this camera.</p>}
          {camera&&<button type="button" className="setupSecondary"
            onClick={()=>void previewCamera(camera.id)}>Preview registered footage</button>}
          {cameraPreview?.camera===camera?.id&&cameraPreview&&(
            cameraPreview.clip ? <video className="setupCameraPreview" controls playsInline preload="metadata"
              key={cameraPreview.clip} src={`${root}/${site}/archive/${cameraPreview.clip}/playback`}
              aria-label={"Footage from "+camera?.name}/> :
              <p role="status">No playable recording for this camera on the latest archive day.</p>
          )}
          <form data-kind="cameras" key={edit} onSubmit={submit}>
            <label>Camera name<input name="name" required maxLength={100} defaultValue={camera?.name}/></label>
            <label>Location<select name="location_id" defaultValue={camera?.location_id||""}>
              <option value="">Unassigned</option>{options}
            </select></label>
            <button>{camera?"Save camera":"Register camera"}</button>
          </form>
          {camera&&<details key={camera.id}><summary>Advanced channel assignments</summary>
            <h2>Channel assignments</h2>
            {data.bindings.filter(b=>b.camera_id===edit).map(b=>
              <div key={b.id}>
                <p>Channel {b.channel} · {b.source_id.slice(0,8)} · {b.starts_at} – {b.ends_at||"ongoing"}</p>
                {!b.ends_at&&<details><summary>End assignment</summary>
                  <form data-kind="end" data-binding={b.id} onSubmit={submit}>
                    <label>End with offset<input name="ends_at" required/></label>
                    <button>End assignment</button>
                  </form>
                </details>}
                <details><summary>Register recording</summary>
                  <form data-kind="recordings" data-binding={b.id} onSubmit={submit}>
                    <label>Recording key<input name="external_key" required maxLength={100}
                      placeholder="Export filename or recorder ID"/></label>
                    <label>SHA-256 fingerprint<input name="fingerprint" required minLength={64}
                      maxLength={64} pattern="[a-f0-9]{64}"/></label>
                    <label>Start with offset<input name="starts_at" type="text"
                      required placeholder="2026-01-02T10:12:00+05:30"/></label>
                    <label>End with offset<input name="ends_at" type="text"
                      required placeholder="2026-01-02T10:37:00+05:30"/></label>
                    <label>Clock revision<input name="clock_revision" required
                      defaultValue="manual-v1"/></label>
                    <button>Register reference</button>
                  </form>
                </details>
              </div>)}
            <h3>Recorder sources</h3>
            {data.sources.map(s=><button type="button" className="registryRow" key={s.id}
              aria-pressed={sourceEdit===s.id} onClick={()=>setSourceEdit(sourceEdit===s.id?"":s.id)}>
              {s.adapter} · {s.id.slice(0,8)}{s.secret_configured?" · credential reference set":""}
            </button>)}
            {sourceEdit&&configuredSource&&<div>
              {configuredSource.settings.guided_setup===true
                ? <p>Manage the folder and saved camera mappings in Connect an archive folder above.</p>
                :
              <form data-kind="source-edit" key={sourceEdit} onSubmit={submit}>
              <label>Adapter name<input name="adapter" required maxLength={100}
                defaultValue={configuredSource.adapter}/></label>
              {configuredSource.adapter==="local-folder"&&<>
                <label>Mounted archive root<input name="root" required maxLength={500}
                  defaultValue={String(sourceSettings.root||"/archive")}/></label>
                <label>Channel folder mapping<textarea name="channel_paths" required rows={3}
                  defaultValue={channelPaths} placeholder={"1=Camera 1\n2=Camera 2"}/></label>
                <label>Filename time format<input name="filename_time_format"
                  defaultValue={String(sourceSettings.filename_time_format||"%Y%m%d_%H%M%S")}/></label>
                <label>Clock revision<input name="clock_revision"
                  defaultValue={String(sourceSettings.clock_revision||"filename-time-v1")}/></label>
              </>}
              <label>Credential reference (optional)<input name="secret_ref" type="password"
                autoComplete="new-password" placeholder="Leave blank to keep current"/></label>
              <button>Save source</button>
              </form>}
              {configuredSource.adapter==="local-folder"&&<>
                <button type="button" onClick={async()=>{
                  setBusy(true);setError("");setSelectedPaths([]);setManualTimes({});
                  setReviewedCandidates({});setPreviews({});setImportProgress("");setReconciliation(undefined);
                  try{setDiscovery(await request<DiscoveryResult>("/"+site+"/sources/"+sourceEdit+"/discovery","POST",{limit:1000}))}
                  catch(e){setError(String(e))}finally{setBusy(false)}
                }}>Scan archive folder</button>
                {discovery&&<div className="discoveryResults">
                  <p>{discovery.candidates.length} candidates loaded{discovery.truncated?" · more available":""}</p>
                  {discovery.candidates.map((item:Candidate)=>{
                    const path=item.relative_path;
                    const start=manualTimes[path]??item.starts_at??"";
                    const eligible=!item.registered&&item.channel_mapped&&(!item.time_issue||Boolean(start))&&(!item.needs_review||reviewedCandidates[path]);
                    return <div className="candidateItem" key={item.channel+path}>
                      <strong>{item.channel} · {path}</strong>
                      <span>{(item.bytes/1048576).toFixed(1)} MiB · {item.time_issue||item.starts_at}</span>
                      {item.registered&&<span>Already in the archive catalogue</span>}
                      {item.changed_since_registration&&<span>File changed since its last registration · review before importing</span>}
                      {item.needs_review&&<span>Archive clock or revision changed · confirm the current time mapping before re-importing</span>}
                      <button type="button" onClick={async()=>{
                        setBusy(true);setError("");
                        try{
                          const image=await request<Preview>("/"+site+"/sources/"+sourceEdit+"/discovery/preview","POST",{
                            channel:item.channel,relative_path:path,observed_bytes:item.bytes,
                            observed_modified_ns:item.modified_ns
                          });setPreviews(old=>({...old,[path]:image}));
                        }catch(e){setError(String(e))}finally{setBusy(false)}
                      }}>Preview first frame</button>
                      {previews[path]&&<div className="candidatePreview">
                        <img alt={`First frame from ${path}`} src={`data:image/jpeg;base64,${previews[path].jpeg_base64}`}/>
                        <span>{previews[path].codec} · {previews[path].width}×{previews[path].height}
                          {previews[path].duration_us===null?" · duration unavailable":` · ${(previews[path].duration_us/1000000).toFixed(2)} seconds`}</span>
                      </div>}
                      {!item.channel_mapped&&<span role="alert">Assign this channel to a camera before importing.</span>}
                      {item.needs_review&&<label><input type="checkbox"
                        checked={reviewedCandidates[path]||false}
                        onChange={event=>setReviewedCandidates(old=>({...old,[path]:event.target.checked}))}/>
                        I reviewed the current clock and time mapping
                      </label>}
                      {(item.time_issue||item.needs_review)&&<label>Recording start with offset<input
                        value={start} onChange={event=>setManualTimes(old=>({...old,[path]:event.target.value}))}
                        placeholder="2026-01-02T10:12:00+05:30"/></label>}
                      <label className="candidateSelect"><input type="checkbox"
                        checked={selectedPaths.includes(path)} disabled={!eligible}
                        onChange={event=>setSelectedPaths(old=>event.target.checked
                          ?[...old,path]:old.filter(selected=>selected!==path))}/>
                        Select for catalogue registration
                      </label>
                    </div>;
                  })}
                  {discovery.issues.map((issue,index)=><p key={index}>{issue.channel}: {issue.file} · {issue.reason}</p>)}
                  {discovery.truncated&&discovery.next_cursor&&<button type="button" onClick={async()=>{
                    const cursor=discovery.next_cursor;
                    if(!cursor)return;
                    setBusy(true);setError("");
                    try{
                      const page=await request<DiscoveryResult>("/"+site+"/sources/"+sourceEdit+"/discovery","POST",{
                        limit:1000,after_channel:cursor.channel,after_path:cursor.path
                      });
                      setDiscovery(old=>old?{...page,candidates:[...old.candidates,...page.candidates],
                        candidate_count:old.candidate_count+page.candidate_count}:page);
                    }catch(e){setError(String(e))}finally{setBusy(false)}
                  }}>Load next 1,000 candidates</button>}
                  <button type="button" onClick={()=>setSelectedPaths(old=>[
                    ...new Set([...old,...discovery.candidates.filter(item=>
                      !item.registered&&item.channel_mapped&&(!item.time_issue||Boolean(manualTimes[item.relative_path]||item.starts_at))&&
                      (!item.needs_review||reviewedCandidates[item.relative_path])
                    ).map(item=>item.relative_path)])
                  ])}>Select import-ready candidates on this page</button>
                  <button type="button" disabled={!selectedPaths.length} onClick={()=>void registerSelected()}>
                    Register {selectedPaths.length} selected recordings
                  </button>
                  {importProgress&&<p aria-live="polite">{importProgress}</p>}
                </div>}
                <button type="button" onClick={async()=>{
                  const after_path=reconciliation?.has_more?reconciliation.next_cursor:null;
                  setBusy(true);setError("");
                  try{
                    const page=await request<ReconcileResult>("/"+site+"/sources/"+sourceEdit+"/discovery/reconcile","POST",{
                      limit:1000,...(after_path?{after_path}:{})
                    });
                    setReconciliation(old=>after_path&&old?{
                      ...page,checked_count:old.checked_count+page.checked_count,
                      missing:[...old.missing,...page.missing],changed:[...old.changed,...page.changed],
                      needs_review:[...old.needs_review,...page.needs_review]
                    }:page);
                  }catch(e){setError(String(e))}finally{setBusy(false)}
                }}>{reconciliation?.has_more?"Check next 1,000 registered files":"Check registered files"}</button>
                {reconciliation&&<div className="discoveryResults">
                  <p>Checked {reconciliation.checked_count} registered files.</p>
                  {reconciliation.missing.length>0&&<p role="alert">{reconciliation.missing.length} files are missing. Their catalogue records were kept.</p>}
                  {reconciliation.changed.length>0&&<p>{reconciliation.changed.length} files changed since registration.</p>}
                  {reconciliation.needs_review.length>0&&<p>{reconciliation.needs_review.length} registrations need clock or revision review.</p>}
                  {reconciliation.missing.map(item=><p key={item.relative_path}>{item.relative_path}</p>)}
                </div>}
              </>}
            </div>}
            <form data-kind="source-create" onSubmit={submit}>
              <label>Adapter<select name="adapter" defaultValue="local-folder">
                <option value="local-folder">Local folder or mounted share</option>
                <option value="manual">Manual source</option>
              </select></label>
              <label>Mounted archive root<input name="root" defaultValue="/archive" maxLength={500}/></label>
              <label>Channel folder mapping<textarea name="channel_paths" rows={3}
                placeholder={"1=Camera 1\n2=Camera 2"}/></label>
              <label>Filename time format<input name="filename_time_format" defaultValue="%Y%m%d_%H%M%S"/></label>
              <label>Clock revision<input name="clock_revision" defaultValue="filename-time-v1"/></label>
              <button>Create source</button>
            </form>
            {data.sources.length>0&&<form data-kind="bindings" onSubmit={submit}>
              <label>Source<select name="source_id">{data.sources.map(s=><option key={s.id} value={s.id}>{s.adapter} · {s.id.slice(0,8)}</option>)}</select></label>
              <label>Channel<input name="channel" required maxLength={100}/></label>
              <label>Start with offset<input name="starts_at" placeholder="2026-01-01T00:00:00+05:30" required/></label>
              <label>End with offset (optional)<input name="ends_at"/></label>
              <button>Assign channel</button>
            </form>}
          </details>}
          </> : <p>Choose a camera to preview footage, change its name or assign a location.</p>}
          <h2>Add location</h2>
          <form data-kind="locations" onSubmit={submit}>
            <label>Location name<input name="name" required maxLength={100}/></label>
            <label>Parent<select name="parent_id"><option value="">Site level</option>{options}</select></label>
            <button>Add location</button>
          </form>
          {data.locations.length>0&&<details>
            <summary>Rename or move a location</summary>
            {data.locations.map(place=><form key={place.id} onSubmit={async event=>{
              event.preventDefault();setBusy(true);setError("");
              const fields=Object.fromEntries(new FormData(event.currentTarget));
              try{await request("/"+site+"/locations/"+place.id,"PUT",{
                name:fields.name,parent_id:fields.parent_id||null
              });setData(await request<Snapshot>("/"+site))}catch(e){setError(String(e))}finally{setBusy(false)}
            }}>
              <label>Location<input name="name" required defaultValue={place.name}/></label>
              <label>Parent<select name="parent_id" defaultValue={place.parent_id||""}>
                <option value="">Site level</option>{data.locations.filter(parent=>parent.id!==place.id).map(parent=><option key={parent.id} value={parent.id}>{parent.name}</option>)}
              </select></label>
              <button>Save location</button>
            </form>)}
          </details>}
        </section>
      </div></details>}
    </fieldset>
  </main>
}

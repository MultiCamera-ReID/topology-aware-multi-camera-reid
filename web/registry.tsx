import {useEffect,useState,type FormEvent} from "react";
import { ArrowLeft, Camera, Plus } from "lucide-react";
import { ArchiveSetup } from "./archive-setup";
import "./registry.css";

type Entry={id:string; name:string};
type Snapshot={
  locations:(Entry & {parent_id:string|null})[];
  cameras:(Entry & {location_id:string|null})[];
  sources:{id:string;adapter:string;secret_configured:boolean;settings:Record<string,unknown>}[];
  bindings:{id:string;camera_id:string;source_id:string;channel:string;starts_at:string;ends_at:string|null}[];
};
type TopologyEdge={source_camera_id:string;target_camera_id:string;relationship:"transition"|"overlap";
  travel_seconds:[number,number,number]|null;distance_m:number|null;uncertainty:"low"|"medium"|"high";
  provenance:string;effective_from:string|null;effective_to:string|null};
type Topology={revision:number;created_at:string|null;cameras:Entry[];edges:TopologyEdge[];
  validation:{valid:boolean;unconnected_camera_ids:string[];warnings:{code:string;message:string}[]}};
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

type Schedule = {
  id:string; camera:string; camera_id:string; mode:string; state:string;
  start_after:string; end_before:string; jobs:number; done:number;
  backlog:number; oldest_pending:string|null; last_error:string|null;
};

function Indexing({site,data}:{site:string; data:Snapshot}){
  const path="/"+site+"/indexing-schedules";
  const [rows,setRows]=useState<Schedule[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [version,setVersion]=useState(0);
  useEffect(()=>{
    let live=true;
    let timer:number;
    async function refresh(){
      try {
        const items=await request<Schedule[]>(path);
        if(live) setRows(items);
      } catch(e){ if(live) setError(String(e)); }
      if(live) timer=window.setTimeout(refresh,10000);
    }
    void refresh();
    return ()=>{live=false;window.clearTimeout(timer)};
  },[path,version]);
  async function change(suffix:string,body?:object){
    setBusy(true); setError("");
    try {
      await request(path+suffix,"POST",body);
      setVersion(v=>v+1);
    } catch(e){setError(String(e))}
    finally {setBusy(false)}
  }
  function create(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=new FormData(event.currentTarget);
    const iso=(name:string)=>new Date(String(form.get(name))).toISOString();
    void change("",{camera_id:form.get("camera"),mode:form.get("mode"),
      start_after:iso("start"),end_before:form.get("end")?iso("end"):null});
  }
  const cameras=data.cameras.filter(c=>data.bindings.some(b=>b.camera_id===c.id &&
    data.sources.some(src=>src.id===b.source_id && src.adapter==="local-folder")));
  return <section id="indexing">
    <h2>Background indexing</h2>
    <p>By default, PersonReId processes recordings when you search. Add a schedule to prepare registered recordings in advance. User searches have priority.</p>
    {error&&<p role="alert">{error}</p>}
    <fieldset disabled={busy}>
      {rows.map(row=><article key={row.id} className="topologyEdge">
        <strong>{row.camera} · {row.mode} · {row.state}</strong>
        <span>{new Date(row.start_after).toLocaleString()} – {row.end_before.startsWith("9999")?"Ongoing":new Date(row.end_before).toLocaleString()}</span>
        <span>{row.done} of {row.jobs} jobs complete · {row.backlog} segments outstanding</span>
        {row.oldest_pending&&<small>Oldest pending footage from {new Date(row.oldest_pending).toLocaleString()}. Check recorder retention before it expires.</small>}
        {row.last_error&&<span role="alert">{row.last_error}</span>}
        <div className="registryBar">
          {row.state==="active"&&<button onClick={()=>void change("/"+row.id+"/pause")}>Pause</button>}
          {["failed","paused"].includes(row.state)&&<button onClick={()=>void change("/"+row.id+"/resume")}>Resume</button>}
          <button onClick={()=>void change("/"+row.id+"/stop")}>Remove schedule</button>
        </div>
      </article>)}
      {cameras.length?<details><summary>Add a camera schedule</summary>
        <form onSubmit={create}>
          <label>Camera<select name="camera">{cameras.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label>Processing<select name="mode">
            <option value="continuous">Continuous — queue each available segment</option>
            <option value="hybrid">Hybrid — queue when user searches are idle</option>
          </select></label>
          <small>Times use {Intl.DateTimeFormat().resolvedOptions().timeZone}. Choose an earlier start to include archived recordings.</small>
          <label>Start<input required name="start" type="datetime-local"/></label>
          <label>End (leave blank to keep indexing)<input name="end" type="datetime-local"/></label>
          <button>Start background indexing</button>
        </form>
      </details>:<p>Map a camera to a local archive folder to enable indexing.</p>}
      <small>Pausing or removing a schedule lets running jobs finish. Cached results remain available.</small>
    </fieldset>
  </section>;
}

export function Registry({initial}:{initial:string}){
  const [sites,setSites]=useState<(Entry & {timezone:string})[]>([]);
  const [site,setSite]=useState("");
  const [data,setData]=useState<Snapshot>();
  const [topology,setTopology]=useState<Topology>();
  const [edit,setEdit]=useState("");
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
  const current=sites.find(row=>row.id===site);
  const camera=data?.cameras.find(row=>row.id===edit);
  const [cameraFilter,setCameraFilter]=useState("");
  const [unassigned,setUnassigned]=useState(false);

  async function select(id:string,selectedCamera=""){
    setBusy(true);
    setData(undefined);
    setTopology(undefined);
    setEdit(selectedCamera);
    setSourceEdit("");
    setDiscovery(undefined);
    setReconciliation(undefined);
    setManualTimes({});
    setReviewedCandidates({});
    setSelectedPaths([]);
    setImportProgress("");
    setPreviews({});
    setSite(id);
    setError("");
    try{if(id){
      const [snapshot,graph]=await Promise.all([
        request<Snapshot>("/"+id),request<Topology>("/"+id+"/topology")
      ]);
      setData(snapshot);setTopology(graph);
    }}
    catch(e){setError(String(e))}
    finally{setBusy(false)}
  }
  useEffect(()=>{
    request<typeof sites>("").then(rows=>{
      setSites(rows);
      if(rows.length)void select(initial||rows[0].id);
    }).catch(e=>setError(String(e)));
  },[]);

  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=event.currentTarget;
    const fields=Object.fromEntries(new FormData(form));
    const kind=form.dataset.kind;
    setBusy(true);
    setError("");
    try{
      let id=site;
      if(kind==="sites"){
        const added=await request<Entry & {timezone:string}>("","POST",fields);
        setSites(old=>[...old,added]);
        location.assign("/registry?site="+added.id);
        return;
      }else if(kind==="site-edit"){
        const updated=await request<Entry & {timezone:string}>("/"+site,"PUT",fields);
        setSites(old=>old.map(row=>row.id===site?updated:row));
      }else if(kind==="source-edit"){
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
      }else if(kind==="topology-edge"){
        if(!topology)throw new Error("Topology has not loaded yet");
        const relationship=String(fields.relationship) as TopologyEdge["relationship"];
        const first=String(fields.source_camera_id),second=String(fields.target_camera_id);
        if(first===second)throw new Error("Choose two different cameras");
        const edge:TopologyEdge={source_camera_id:relationship==="overlap"&&first>second?second:first,
          target_camera_id:relationship==="overlap"&&first>second?first:second,relationship,
          travel_seconds:relationship==="transition"?[Number(fields.low),Number(fields.typical),Number(fields.high)]:null,
          distance_m:fields.distance_m?Number(fields.distance_m):null,
          uncertainty:String(fields.uncertainty) as TopologyEdge["uncertainty"],
          provenance:String(fields.provenance||"manual"),
          effective_from:fields.effective_from?String(fields.effective_from):null,
          effective_to:fields.effective_to?String(fields.effective_to):null};
        setTopology({...topology,edges:[...topology.edges,edge]});
      }else{
        await request("/"+site+"/cameras"+(edit?"/"+edit:""),edit?"PUT":"POST",
          {...fields,location_id:fields.location_id||null});
      }
      form.reset();
      if(kind!=="topology-edge")await select(id,kind==="sites"?"":edit);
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
  async function saveTopology(){
    if(!topology)return;
    setBusy(true);setError("");
    try{
      await request<Topology>("/"+site+"/topology","POST",{
        expected_revision:topology.revision,edges:topology.edges
      });
      setTopology(await request<Topology>("/"+site+"/topology"));
    }catch(e){setError(String(e))}finally{setBusy(false)}
  }
  return <main className="registryPage">
    <a href="/"><ArrowLeft size={16}/> Cameras</a>
    <h1>Archive setup</h1>
    <p>Choose a site, connect a recording folder and review its cameras. Manage camera names, locations and existing recorder sources here.</p>
    {error&&<p role="alert">{error}</p>}
    <fieldset disabled={busy}>
      <div className="registryBar">
        <label>Site<select value={site} onChange={e=>e.target.value?location.assign("/registry?site="+e.target.value):void select("")}>
          <option value="">Create a site</option>
          {sites.map(s=><option key={s.id} value={s.id}>{s.name} · {s.timezone}</option>)}
        </select></label>
        {site&&<button onClick={()=>void select(site)}>Refresh</button>}
      </div>
      {!site&&<form data-kind="sites" onSubmit={submit}>
        <label>Site name<input name="name" required maxLength={100}/></label>
        <label>Time zone<input name="timezone" required defaultValue={Intl.DateTimeFormat().resolvedOptions().timeZone}/></label>
        <button>Create site</button>
      </form>}
      {data&&current&&<ArchiveSetup key={"archive-"+site} site={site} locations={data.locations} cameras={data.cameras} refresh={async()=>{
        const [snapshot,graph]=await Promise.all([
          request<Snapshot>("/"+site),request<Topology>("/"+site+"/topology")
        ]);
        setData(snapshot);setTopology(graph);
      }}/>}
      {data&&current&&<Indexing key={"indexing-"+site} site={site} data={data}/>}
      {data&&current&&<div className="registryGrid">
        <section>
          <h2>{current.name} · {data.cameras.length} cameras</h2>
          <details><summary>Edit site</summary>
            <form data-kind="site-edit" key={current.id+current.name+current.timezone} onSubmit={submit}>
              <label>Site name<input name="name" required maxLength={100} defaultValue={current.name}/></label>
              <label>Time zone<input name="timezone" required defaultValue={current.timezone}/></label>
              <button>Save site</button>
            </form>
          </details>
          <button onClick={()=>setEdit("")}><Plus size={16}/> Add camera</button>
          <label>Filter cameras<input type="search" value={cameraFilter} onChange={event=>setCameraFilter(event.target.value)}/></label>
          <label className="guidedCheck"><input type="checkbox" checked={unassigned}
            onChange={event=>setUnassigned(event.target.checked)}/> Unassigned only</label>
          {data.cameras.filter(c=>c.name.toLowerCase().includes(cameraFilter.trim().toLowerCase())&&
            (!unassigned||!c.location_id)).map(c=><button className="registryRow" aria-pressed={edit===c.id} key={c.id} onClick={()=>setEdit(c.id)}>
            <Camera size={17}/><strong>{c.name}</strong>
            <small>{data.bindings.filter(b=>b.camera_id===c.id&&!b.ends_at).map(b=>b.channel).join(" · ") || "No active source"}</small>
            <span>{data.locations.find(l=>l.id===c.location_id)?.name||"Unassigned"}</span>
          </button>)}
        </section>
        <section>
          <h2 id="routes">Camera topology</h2>
          {topology&&<>
            <p>Revision {topology.revision} · published changes are immutable revisions.</p>
            <p>Transitions are directional. Overlapping views are a symmetric pair. Travel bounds
              are fastest, typical and slowest seconds from the first camera to the second.</p>
            {topology.edges.map((edge,index)=><div className="topologyEdge" key={`${edge.source_camera_id}-${edge.target_camera_id}-${index}`}>
              <span>{topology.cameras.find(c=>c.id===edge.source_camera_id)?.name||edge.source_camera_id.slice(0,8)}
                {edge.relationship==="overlap"?" ↔ ":" → "}
                {topology.cameras.find(c=>c.id===edge.target_camera_id)?.name||edge.target_camera_id.slice(0,8)}</span>
              <span>{edge.relationship==="overlap"?"Overlapping views":`${edge.travel_seconds?.join(" / ")} sec (fastest / typical / slowest)`}
                {` · ${edge.uncertainty} uncertainty · ${edge.provenance}`}</span>
              <button type="button" onClick={()=>setTopology({...topology,edges:topology.edges.filter((_,i)=>i!==index)})}>Remove</button>
            </div>)}
            {topology.validation.warnings.map((warning,index)=><p key={index}>{warning.message}</p>)}
            <form data-kind="topology-edge" onSubmit={submit}>
              <label>Relationship<select name="relationship"><option value="transition">Directed camera transition</option>
                <option value="overlap">Overlapping camera views</option></select></label>
              <label>From / first camera<select name="source_camera_id" required>{topology.cameras.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
              <label>To / second camera<select name="target_camera_id" required>{topology.cameras.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
              <div className="topologyBounds">
                <label>Fastest seconds<input name="low" type="number" min="0" step="0.1" defaultValue="10"/></label>
                <label>Typical seconds<input name="typical" type="number" min="0" step="0.1" defaultValue="30"/></label>
                <label>Slowest seconds<input name="high" type="number" min="0" step="0.1" defaultValue="60"/></label>
              </div>
              <label>Distance in metres (optional)<input name="distance_m" type="number" min="0.1" step="0.1"/></label>
              <label>Uncertainty<select name="uncertainty"><option value="high">High · unverified</option>
                <option value="medium">Medium</option><option value="low">Low · verified</option></select></label>
              <label>Evidence / provenance<input name="provenance" defaultValue="manual" maxLength={120}/></label>
              <label>Effective from (optional, ISO timestamp with offset)<input name="effective_from" placeholder="2026-01-01T00:00:00+05:30"/></label>
              <label>Effective to (optional, ISO timestamp with offset)<input name="effective_to" placeholder="2027-01-01T00:00:00+05:30"/></label>
              <button>Add relationship</button>
            </form>
            <button type="button" disabled={busy} onClick={()=>void saveTopology()}>Publish topology revision</button>
          </>}
        </section>
        <section>
          <h2>{camera?"Edit camera":"Register camera"}</h2>
          <form data-kind="cameras" key={edit} onSubmit={submit}>
            <label>Camera name<input name="name" required maxLength={100} defaultValue={camera?.name}/></label>
            <label>Location<select name="location_id" defaultValue={camera?.location_id||""}>
              <option value="">Unassigned</option>{options}
            </select></label>
            <button>{camera?"Save camera":"Register camera"}</button>
          </form>
          {camera&&<div key={camera.id}>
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
          </div>}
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
              });await select(site,edit)}catch(e){setError(String(e))}finally{setBusy(false)}
            }}>
              <label>Location<input name="name" required defaultValue={place.name}/></label>
              <label>Parent<select name="parent_id" defaultValue={place.parent_id||""}>
                <option value="">Site level</option>{data.locations.filter(parent=>parent.id!==place.id).map(parent=><option key={parent.id} value={parent.id}>{parent.name}</option>)}
              </select></label>
              <button>Save location</button>
            </form>)}
          </details>}
        </section>
      </div>}
    </fieldset>
  </main>
}

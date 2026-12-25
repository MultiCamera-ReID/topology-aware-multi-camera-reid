import {useEffect,useState,type FormEvent} from "react";
import { ArrowLeft, Camera, Plus } from "lucide-react";
import "./registry.css";

type Entry={id:string; name:string};
type Snapshot={
  locations:(Entry & {parent_id:string|null})[];
  cameras:(Entry & {location_id:string|null})[];
  sources:{id:string;adapter:string}[];
  bindings:{id:string;camera_id:string;source_id:string;channel:string;starts_at:string;ends_at:string|null}[];
};
const root="/v2/sites";

async function request<T>(path:string,method="GET",body?:object):Promise<T>{
  const response=await fetch(root+path,{method,headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  if(!response.ok){
    const error=await response.json().catch(()=>null);
    throw new Error(typeof error?.detail==="string"?error.detail:"Check registry fields and database availability.");
  }
  return response.json();
}

export function Registry(){
  const [sites,setSites]=useState<(Entry & {timezone:string})[]>([]);
  const [site,setSite]=useState("");
  const [data,setData]=useState<Snapshot>();
  const [edit,setEdit]=useState("");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const current=sites.find(row=>row.id===site);
  const camera=data?.cameras.find(row=>row.id===edit);

  async function select(id:string,selectedCamera=""){
    setBusy(true);
    setData(undefined);
    setEdit(selectedCamera);
    setSite(id);
    setError("");
    try{if(id)setData(await request<Snapshot>("/"+id))}
    catch(e){setError(String(e))}
    finally{setBusy(false)}
  }
  useEffect(()=>{
    request<typeof sites>("").then(rows=>{
      setSites(rows);
      if(rows.length)void select(rows[0].id);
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
        id=added.id;
      }else if(kind==="end"){
        await request("/"+site+"/bindings/"+form.dataset.binding+"/end","PUT",fields);
      }else if(kind==="bindings"){
        await request("/"+site+"/cameras/"+edit+"/bindings","POST",{
          ...fields,ends_at:fields.ends_at||null
        });
      }else if(kind==="sources"){
        await request("/"+site+"/sources","POST");
      }else if(kind==="locations"){
        await request("/"+site+"/locations","POST",{...fields,parent_id:fields.parent_id||null});
      }else{
        await request("/"+site+"/cameras"+(edit?"/"+edit:""),edit?"PUT":"POST",
          {...fields,location_id:fields.location_id||null});
      }
      form.reset();
      await select(id,kind==="sites"?"":edit);
    }catch(e){setError(String(e))}
    finally{setBusy(false)}
  }

  const options=data?.locations.map(place=><option key={place.id} value={place.id}>
    {data.locations.find(p=>p.id===place.parent_id)?.name} {place.name}
  </option>);
  return <main className="registryPage">
    <a href="/"><ArrowLeft size={16}/> Cameras</a>
    <h1>Camera registry</h1>
    {error&&<p role="alert">{error}</p>}
    <fieldset disabled={busy}>
      <div className="registryBar">
        <label>Site<select value={site} onChange={e=>void select(e.target.value)}>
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
      {data&&current&&<div className="registryGrid">
        <section>
          <h2>{current.name} · {data.cameras.length} cameras</h2>
          <button onClick={()=>setEdit("")}><Plus size={16}/> Add camera</button>
          {data.cameras.map(c=><button className="registryRow" aria-pressed={edit===c.id} key={c.id} onClick={()=>setEdit(c.id)}>
            <Camera size={17}/><strong>{c.name}</strong>
            <span>{data.locations.find(l=>l.id===c.location_id)?.name||"Unassigned"}</span>
          </button>)}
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
              </div>)}
            <form data-kind="sources" onSubmit={submit}><button>Create manual source</button></form>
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
        </section>
      </div>}
    </fieldset>
  </main>
}

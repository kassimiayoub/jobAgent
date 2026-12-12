import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Card } from "@/components/ui/card"
import { profileRequest } from "@/lib/profile"

type Policy = {
  mode:"manual"|"assisted"|"autonomous"; timezone:string; presets:number[]; cross_location_fallback?:boolean
  minimum_score:number; max_age:number; analysis_limit:number; daily_packages:number
  language:string; template:string; intervals:Record<string,number>; enabled_tasks:string[]
}
type AgentData = {
  state:string; policy:Policy; presets:{id:number;name:string}[]
  schedules:{task:string;due:number|null;success:number|null;retries:number}[]
  history:{id:number;task:string;status:string;step:string;detail:string;dry:boolean;started:number;counts:Record<string,number>}[]
  review:{mail:number;calendar:number}; suggestions:{id:number;title:string;score:number}[]
  totals:Record<string,number>; pending:number; integrations:Record<string,string>
}
export async function agentStatus(): Promise<AgentData> {
  return (await profileRequest("/agent")).json()
}
const labels:Record<string,string> = {
  workflow:"Complete workflow", discovery:"Internship discovery", analysis:"Opportunity analysis",
  preparation:"Package preparation", gmail:"Gmail synchronization", calendar:"Calendar synchronization",
  reminders:"Interview and deadline reminders", notifications:"Telegram notifications",
}

function date(value:number|null, timezone:string){
  return value ? new Date(value*1000).toLocaleString(undefined,{timeZone:timezone}) : "—"
}


export function AgentControl(){
  const query=useQuery({queryKey:["automation"],queryFn:agentStatus,refetchInterval:5000,retry:false,gcTime:0})
  const [draft,setDraft]=useState<Policy|null>(null)
  const [task,setTask]=useState("workflow")
  const [pending,setPending]=useState(false)
  const [message,setMessage]=useState("")
  const data=query.data
  if(!data) return <Card className="panel"><h2>Agent controls</h2>{query.isError?<Link to="/profile">Unlock My profile to access automation</Link>:<p>Loading agent controls…</p>}</Card>
  const policy=draft??data.policy
  const active=data.history.find(r=>r.status==="running"||r.status==="queued")
  function set<K extends keyof Policy>(key:K,value:Policy[K]){setDraft({...policy,[key]:value})}
  async function post(path:string,body:unknown={}){
    setPending(true)
    try{
      await profileRequest("/agent/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})
      if(path==="policy")setDraft(null)
      setMessage(path==="policy"?"Settings saved.":"Request recorded.")
      await query.refetch()
    }catch(e){setMessage(e instanceof Error?e.message:"Request failed.")}
    finally{setPending(false)}
  }
  const toggle=(items:string[],key:string)=>items.includes(key)?items.filter(x=>x!==key):[...items,key]
  return <div className="profile">
    <Card className="panel"><h2>Agent controls</h2><p>{data.state} · {data.policy.mode} · {active?.step??"Idle"}</p>
      <div className="actions">
        {data.state==="disabled"&&<button disabled={pending} onClick={()=>post("control/start")}>Start agent</button>}
        {data.state==="enabled"&&<button disabled={pending} onClick={()=>post("control/pause")}>Pause</button>}
        {data.state==="paused"&&<button disabled={pending} onClick={()=>post("control/resume")}>Resume</button>}
        {data.state!=="disabled"&&<button disabled={pending} onClick={()=>post("control/disable")}>Disable</button>}
        {active&&<button disabled={pending} onClick={()=>post("control/cancel")}>Cancel current run</button>}
      </div>
      <label>Task to run<select value={task} onChange={e=>setTask(e.target.value)}>{Object.entries(labels).filter(([key])=>key==="workflow"||(data.policy.enabled_tasks.includes(key)&&!(key==="preparation"&&data.policy.mode==="assisted"))).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
      <div className="actions"><button disabled={pending||!!active||data.state!=="enabled"||!!draft} onClick={()=>post("run",{task})}>Run now</button>
      <button disabled={pending||!!active||data.state==="paused"||!!draft} onClick={()=>post("run",{task,dry:true})}>Preview dry run</button></div>
      <p role="status">{message}</p>
      <p>{data.totals.discovered} discovered · {data.totals.analyzed} analyzed · {data.totals.prepared} prepared · <Link to="/applications">{data.pending} packages for review</Link></p>
      <p>JobAgent prepares materials. You apply and send every recruitment email.</p>
      <p><Link to="/inbox">{data.review.mail} messages for review</Link> · <Link to="/interviews">{data.review.calendar} local calendar changes</Link></p>
      {data.suggestions.length>0&&<><h3>Suggested for preparation</h3><ul>{data.suggestions.map(j=><li key={j.id}><Link to={"/jobs/"+j.id}>{j.title} · {j.score}/100</Link></li>)}</ul></>}
      <p>{Object.entries(data.integrations).map(([k,v])=>k+" · "+v).join(" | ")}</p>
      <Link to="/settings">Integration permissions and notification preferences</Link>
    </Card>
    <Card className="panel"><h2>Automation settings</h2>
      <form onSubmit={e=>{e.preventDefault();void post("policy",policy)}}>
      <label>Execution mode<select value={policy.mode} onChange={e=>set("mode",e.target.value as Policy["mode"])}><option value="manual">Manual</option><option value="assisted">Assisted</option><option value="autonomous">Autonomous preparation</option></select></label>
      <label>Timezone<input required value={policy.timezone} onChange={e=>set("timezone",e.target.value)}/></label>
      {([["minimum_score","Minimum match score",0,100],["max_age","Maximum publication age (days)",1,365],["analysis_limit","Opportunities per analysis run",1,30],["daily_packages","Package limit per day",0,10]] as const).map(([k,v,min,max])=>
        <label key={k}>{v}<input required type="number" min={min} max={max} value={policy[k]} onChange={e=>set(k,Number(e.target.value))}/></label>)}
      <label>Document language<select value={policy.language} onChange={e=>set("language",e.target.value)}><option value="en">English</option><option value="fr">French</option></select></label>
      <label>CV template<select value={policy.template} onChange={e=>set("template",e.target.value)}><option value="engineeringresumes">Engineering Resumes</option><option value="engineeringresumes-compact">Engineering Resumes Compact</option></select></label>
      <h3>Saved searches</h3><Link to="/discovery">Manage search locations and sources</Link>
      <label><input type="checkbox" checked={!!policy.cross_location_fallback}
        onChange={event=>set("cross_location_fallback",event.target.checked)}/>Allow preparation outside selected locations</label>
      {data.presets.length===0&&<p>Save a search in Internship Discovery to enable scheduled discovery.</p>}
      {data.presets.map(p=><label key={p.id}><input type="checkbox" checked={policy.presets.includes(p.id)} onChange={()=>set("presets",policy.presets.includes(p.id)?policy.presets.filter(i=>i!==p.id):[...policy.presets,p.id])}/>{p.name}</label>)}
      <h3>Schedules</h3><p>Times use {data.policy.timezone}. Manual mode runs on request.</p>
      {data.schedules.map(s=><div key={s.task}><label><input type="checkbox" checked={policy.enabled_tasks.includes(s.task)} onChange={()=>set("enabled_tasks",toggle(policy.enabled_tasks,s.task))}/>{labels[s.task]}</label>
        <label>Interval in minutes · {labels[s.task]}<input type="number" min={5} max={10080} required value={policy.intervals[s.task]} onChange={e=>set("intervals",{...policy.intervals,[s.task]:Number(e.target.value)})}/></label>
        <small>Next {date(s.due,data.policy.timezone)} · Last success {date(s.success,data.policy.timezone)} · Retry {s.retries}</small></div>)}
      <button type="submit" disabled={!draft||pending||!!active}>Save automation settings</button></form>
    </Card>
    <Card className="panel"><h2>Execution history</h2>{data.history.length===0?<p>No workflow runs recorded.</p>:<ul>{data.history.map(r=><li key={r.id}><strong>{labels[r.task]}{r.dry?" · Dry run":""}</strong> · {r.status} · {date(r.started,data.policy.timezone)}
      <p>{r.step} {r.detail}</p><small>{Object.entries(r.counts).map(([k,v])=>k.replaceAll("_"," ")+" "+v).join(" · ")}</small></li>)}</ul>}</Card>
  </div>
}

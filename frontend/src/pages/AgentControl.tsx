import { useState, type ReactNode } from "react"
import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Card } from "@/components/ui/card"
import { Activity, CalendarClock, Zap } from "lucide-react"
import { Badge, DisclosureLabel, SectionHeader, Skeleton, Toast } from "@/components/ui/workspace"
import { discover, type Run } from "@/lib/discovery"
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
  workflow:"Discovery workflow", discovery:"Internship discovery", analysis:"Opportunity analysis",
  preparation:"Package preparation", gmail:"Gmail synchronization", calendar:"Calendar synchronization",
  reminders:"Interview and deadline reminders", notifications:"Telegram notifications",
}

export function date(value:number|null, timezone:string){
  return value ? new Date(value*1000).toLocaleString(undefined,{timeZone:timezone}) : "—"
}


export function AgentControl({ inference }: { inference?: ReactNode } = {}){
  const query=useQuery({queryKey:["automation"],queryFn:agentStatus,refetchInterval:5000,retry:false,gcTime:0})
  const [draft,setDraft]=useState<Policy|null>(null)
  const [task,setTask]=useState("workflow")
  const [pending,setPending]=useState(false)
  const [message,setMessage]=useState("")
  const [requestError,setRequestError]=useState(false)
  const data=query.data
  const active=data?.history.find(r=>r.status==="running"||r.status==="queued")
  const search=useQuery({queryKey:["discovery","runs",1],queryFn:()=>discover<Run[]>("/searches?page=1"),
    enabled:!!active && /discovery|workflow/.test(active.task),refetchInterval:2500,retry:false})
  const runningSearch=search.data?.find(run=>run.status==="running")
  if(!data) return <Card className="panel"><SectionHeader title="Agent controls" action={query.isError ? <Badge tone="warning" dot>Unavailable</Badge> : undefined}/>
    {query.isError?<Link to="/profile">Unlock My profile to access automation</Link>:<Skeleton label="Loading agent controls" />}</Card>
  const policy=draft??data.policy
  const next = data.schedules.filter(item => item.due != null).sort((a,b) => (a.due ?? 0) - (b.due ?? 0))[0]
  const last = data.schedules.filter(item => item.success != null).sort((a,b) => (b.success ?? 0) - (a.success ?? 0))[0]
  const agentState = query.isError ? "Offline" : active ? "Active" : data.state === "paused" ? "Paused" : data.state === "enabled" ? "Idle" : "Disabled"
  function set<K extends keyof Policy>(key:K,value:Policy[K]){setDraft({...policy,[key]:value})}
  async function post(path:string,body:unknown={}){
    setPending(true)
    setRequestError(false)
    try{
      await profileRequest("/agent/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})
      if(path==="policy")setDraft(null)
      setMessage(path==="policy"?"Settings saved.":"Request recorded.")
      await query.refetch()
    }catch(e){setRequestError(true);setMessage(e instanceof Error?e.message:"Request failed.")}
    finally{setPending(false)}
  }
  const toggle=(items:string[],key:string)=>items.includes(key)?items.filter(x=>x!==key):[...items,key]
  return <div className="profile agent-control">
    <Card className="panel agent-hero">
      <SectionHeader title="Agent controls" description={active?.step || "Discover, analyze, and review internships"} action={
        <Badge dot tone={agentState === "Active" || agentState === "Idle" ? "success" : agentState === "Paused" || agentState === "Offline" ? "warning" : "neutral"}>{agentState}</Badge>
      } />
      <div className="agent-summary">
        <div><span className="icon-tile"><Activity size={17} aria-hidden="true" /></span><small>Execution mode</small><strong>{data.policy.mode}</strong></div>
        <div><span className="icon-tile"><CalendarClock size={17} aria-hidden="true" /></span><small>Next scheduled task</small><strong>{next ? labels[next.task] : "None scheduled"}</strong>{next && <p>{date(next.due,policy.timezone)}</p>}</div>
        <div><span className="icon-tile"><Zap size={17} aria-hidden="true" /></span><small>Last successful execution</small><strong>{last ? labels[last.task] : "No scheduled runs completed"}</strong>{last && <p>{date(last.success,policy.timezone)}</p>}</div>
      </div>
      {runningSearch && <div className="search-progress"><p>{runningSearch.current ?? "Preparing search"}</p>
        <progress aria-label="Search queries processed" max={runningSearch.config.sources.length * (runningSearch.config.keywords?.length ?? 1) * (runningSearch.config.locations?.length ?? 1)}
          value={runningSearch.reports.filter(report => report.next_offset == null).length} />
        <p>{runningSearch.reports.filter(report => report.next_offset == null).length} queries processed</p>
      </div>}
      <div className="toolbar">
        {data.state==="disabled"&&<button disabled={pending} onClick={()=>post("control/start")}>Start agent</button>}
        {data.state==="enabled"&&<button disabled={pending} onClick={()=>post("control/pause")}>Pause</button>}
        {data.state==="paused"&&<button disabled={pending} onClick={()=>post("control/resume")}>Resume</button>}
        {data.state!=="disabled"&&<button disabled={pending} onClick={()=>{if(window.confirm("Disable agent schedules? You can start the agent again later.")) void post("control/disable")}}>Disable</button>}
        {active&&<button disabled={pending} onClick={()=>post("control/cancel")}>Cancel current run</button>}
      </div>
      <label>Task to run<select value={task} onChange={e=>setTask(e.target.value)}>{Object.entries(labels).filter(([key])=>key==="workflow"||(data.policy.enabled_tasks.includes(key))).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
      <div className="toolbar"><button disabled={pending||!!active||data.state!=="enabled"||!!draft} onClick={()=>post("run",{task})}>Run now</button>
      <button disabled={pending||!!active||data.state==="paused"||!!draft} onClick={()=>post("run",{task,dry:true})}>Preview dry run</button></div>
      {message && (requestError ? <p role="alert">{message}</p> : <Toast dismiss={() => setMessage("")}>{message}</Toast>)}
      <p>{data.totals.discovered} discovered · {data.totals.analyzed} analyzed · {data.totals.prepared} prepared · <Link to="/applications">{data.pending} packages for review</Link></p>
      <p><Link to="/inbox">{data.review.mail} messages for review</Link> · <Link to="/interviews">{data.review.calendar} local calendar changes</Link></p>
      {data.suggestions.length>0&&<><h3>Strong opportunities</h3><ul>{data.suggestions.map(j=><li key={j.id}><Link to={"/jobs/"+j.id}>{j.title} · {j.score}/100</Link></li>)}</ul></>}
      <div className="toolbar">{Object.entries(data.integrations).map(([k,v])=><Badge key={k} dot tone={v==="Authorized"||v==="Connected"?"success":v==="Configuration error"?"warning":"neutral"}>{k} · {v}</Badge>)}</div>
      <Link to="/settings">Integration permissions and notification preferences</Link>
    </Card>
    {inference}
    <Card className="panel"><SectionHeader title="Automation settings" />
      <form onSubmit={e=>{e.preventDefault();void post("policy",policy)}}>
      <div className="discovery-fields"><label>Execution mode<select value={policy.mode} onChange={e=>set("mode",e.target.value as Policy["mode"])}><option value="manual">Manual</option><option value="assisted">Assisted</option><option value="autonomous">Autonomous discovery</option></select></label>
      <label>Timezone<input required value={policy.timezone} onChange={e=>set("timezone",e.target.value)}/></label>
      {([["minimum_score","Minimum match score",0,100],["max_age","Maximum publication age (days)",1,365],["analysis_limit","Opportunities per analysis run",1,30]] as const).map(([k,v,min,max])=>
        <label key={k}>{v}<input required type="number" min={min} max={max} value={policy[k]} onChange={e=>set(k,Number(e.target.value))}/></label>)}</div>
      <h3>Saved searches</h3><Link to="/discovery">Manage search locations and sources</Link>
      <label><input type="checkbox" checked={!!policy.cross_location_fallback}
        onChange={event=>set("cross_location_fallback",event.target.checked)}/>Allow analysis outside selected locations</label>
      {data.presets.length===0&&<p>Save a search in Internship Discovery to enable scheduled discovery.</p>}
      {data.presets.map(p=><label key={p.id}><input type="checkbox" checked={policy.presets.includes(p.id)} onChange={()=>set("presets",policy.presets.includes(p.id)?policy.presets.filter(i=>i!==p.id):[...policy.presets,p.id])}/>{p.name}</label>)}
      <h3>Schedules</h3><p>Times use {data.policy.timezone}. Manual mode runs on request.</p>
      <div className="schedule-grid">{data.schedules.map(s=><div className="schedule-card" key={s.task}><label><input type="checkbox" checked={policy.enabled_tasks.includes(s.task)} onChange={()=>set("enabled_tasks",toggle(policy.enabled_tasks,s.task))}/>{labels[s.task]}</label>
        <label>Interval in minutes · {labels[s.task]}<input type="number" min={5} max={10080} required value={policy.intervals[s.task]} onChange={e=>set("intervals",{...policy.intervals,[s.task]:Number(e.target.value)})}/></label>
        <small>Next {date(s.due,data.policy.timezone)} · Last success {date(s.success,data.policy.timezone)} · Retries {s.retries}</small></div>)}</div>
      <button type="submit" disabled={!draft||pending||!!active}>Save automation settings</button></form>
    </Card>
    <Card className="panel"><SectionHeader title="Execution history" />{data.history.length===0?<p>No workflow runs recorded.</p>:
      data.history.map(r=><details className="run-disclosure" key={r.id}>
        <summary><DisclosureLabel><strong>{labels[r.task]}{r.dry?" · Dry run":""}</strong><Badge tone={r.status === "completed" ? "success" : r.status === "failed" ? "danger" : "neutral"}>{r.status}</Badge><small>{date(r.started,data.policy.timezone)}</small></DisclosureLabel></summary>
        <div className="run-details"><p>{r.step} {r.detail}</p><small>{Object.entries(r.counts).map(([k,v])=>k.replaceAll("_"," ")+" "+v).join(" · ")}</small></div>
      </details>)}</Card>
  </div>
}

import { agentStatus } from "./AgentControl"
import { calendar, interviewTime, type Interview } from "@/pages/Interviews"
import { profileRequest } from "@/lib/profile"
import { application, type ApplicationStats } from "@/lib/applications"
import { useQuery } from "@tanstack/react-query"
import { discover, type Stats } from "@/lib/discovery"
import { Link } from "react-router-dom"
import { ArrowUpRight, CalendarDays, Compass, Layers3, Sparkles, CircleCheck, Inbox, ListChecks, Percent } from "lucide-react"
import { Card } from "@/components/ui/card"
import type { Entry } from "@/lib/workspace"

const metrics = [
  {name:"Discovered internships", icon:Compass, path:"/discovery"},
  {name:"Recent relevant opportunities", icon:Sparkles, path:"/discovery"},
  {name:"Applications submitted", icon:Layers3, path:"/applications"},
  {name:"Scheduled interviews", icon:CalendarDays, path:"/interviews"}
]

export function EventList({entries}: {entries: Entry[]}) {
  return <ul className="events">{entries.map(entry => <li key={entry.id}>
    <CircleCheck size={17}/><span>{entry.message}</span><time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString(undefined,{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"})}</time>
  </li>)}</ul>
}

export function Dashboard({entries, loading, error}: {entries:Entry[], loading:boolean, error:boolean}) {
  const stats=useQuery({queryKey:["discovery","stats"],queryFn:()=>discover<Stats>("/stats"),retry:false,gcTime:0})
  const tracking=useQuery({queryKey:["applications","stats"],queryFn:()=>application<ApplicationStats>("/stats"),retry:false,gcTime:0})
  const mailbox=useQuery({queryKey:["gmail","stats"],queryFn:async ():Promise<{confirmed:number|null}>=>(await profileRequest("/gmail/stats")).json(),retry:false,gcTime:0})
  const interviews = useQuery({queryKey:["calendar","upcoming"],queryFn:()=>calendar<Interview[]>("/interviews?upcoming=true"),retry:false,gcTime:0})
  const agent=useQuery({queryKey:["automation"],queryFn:agentStatus,retry:false,gcTime:0,refetchInterval:15000})
  const counts=tracking.data
  const current=stats.isSuccess ? stats.data : undefined
  return <>
    <div className="metrics">{metrics.map(({name,icon:Icon,path},i) => <Link to={path} key={name}><Card className="metric">
      <div><span className="tile-icon"><Icon size={19}/></span><ArrowUpRight size={15}/></div>
      <strong>{[current?.total,current?.relevant,counts?.applied,counts?.interviews][i] ?? "—"}</strong><span>{name}</span>
    </Card></Link>)}</div>
    <div className="columns"><Card className="panel"><header><div><h2>Recent opportunities</h2><p>Your latest internship discoveries</p></div><Link aria-label="Open discovery" to="/discovery"><ArrowUpRight/></Link></header>
      {current?.recent?.length ? <ul className="events">{current.recent.map(job=><li key={job.id}><Link to={"/jobs/"+job.id}>{job.title} · {job.company}</Link></li>)}</ul> :
      <div className="empty"><div className="radar"><Compass size={30}/></div><h3>{stats.isPending ? "Loading opportunities…" : current ? "No recent opportunities" : "Discovery statistics unavailable"}</h3><Link to={current?"/discovery":"/profile"}>{current?"Open internship discovery":"Open My profile to unlock discovery"}</Link></div>}
      {current && <small>{current.searches} searches recorded · {current.unanalyzed} unanalyzed · {current.irrelevant} irrelevant · {current.stale} potentially stale</small>}
    </Card><Card className="panel"><header><div><h2>Application pipeline</h2><p>Application and response metrics</p></div><Layers3 size={19}/></header>
      <ul className="pipeline">{[{name:"Awaiting approval",icon:ListChecks},{name:"Recruiter responses",icon:Inbox},{name:"Response rate",icon:Percent}].map(({name,icon:Icon},i) => <li key={name}><Icon size={17}/>{name}<b>{[counts?.awaiting,counts?.responded,counts?.response_rate == null ? null : counts.response_rate+"%"][i] ?? "—"}</b></li>)}</ul>
      <p>Confirmed recruiter emails · {mailbox.data?.confirmed ?? "—"}</p><Link to="/applications">Open application tracker ↗</Link>
    </Card></div>
    <div className="columns"><Card className="panel"><header><div><h2>Workspace activity</h2><p>Live service events</p></div><Link to="/activity">View logs ↗</Link></header>
      {agent.data && <p><Link to="/agent">Agent {agent.data.state}</Link> · {agent.data.totals.analyzed} analyzed · {agent.data.totals.prepared} packages prepared</p>}
      {error ? <p role="alert">Activity could not be loaded.</p> : loading ? <p>Loading activity…</p> : entries.length ? <EventList entries={entries}/> : <p>No activity recorded.</p>}
    </Card><Card className="panel"><header><h2>Upcoming interviews</h2><CalendarDays size={19}/></header>{interviews.data?.length ? <ul className="events">{interviews.data.map((row) => (
      <li key={row.id}><Link to="/interviews">{[row.company, row.position].filter(Boolean).join(" · ")} · {interviewTime(row)}{row.state === "draft" && " · Local plan"}</Link></li>
    ))}</ul> : <p>{interviews.isError ? "Interview agenda unavailable" : "No upcoming interviews or test deadlines."}</p>}</Card></div>
  </>
}

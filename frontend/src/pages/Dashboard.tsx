import { Link } from "react-router-dom"
import { ArrowUpRight, CalendarDays, Compass, Layers3, Sparkles, CircleCheck, Inbox, ListChecks, Percent, Radio } from "lucide-react"
import { Card } from "@/components/ui/card"
import type { Entry } from "@/lib/workspace"

const metrics = [
  {name:"Discovered internships", icon:Compass, path:"/discovery"},
  {name:"Relevant opportunities", icon:Sparkles, path:"/discovery"},
  {name:"Applications submitted", icon:Layers3, path:"/applications"},
  {name:"Scheduled interviews", icon:CalendarDays, path:"/interviews"}
]

export function EventList({entries}: {entries: Entry[]}) {
  return <ul className="events">{entries.map(entry => <li key={entry.id}>
    <CircleCheck size={17}/><span>{entry.message}</span><time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString(undefined,{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"})}</time>
  </li>)}</ul>
}

export function Dashboard({entries, loading, error}: {entries:Entry[], loading:boolean, error:boolean}) {
  return <>
    <div className="metrics">{metrics.map(({name,icon:Icon,path}) => <Link to={path} key={name}><Card className="metric">
      <div><span className="tile-icon"><Icon size={19}/></span><ArrowUpRight size={15}/></div>
      <strong aria-label="Data unavailable">—</strong><span>{name}</span>
    </Card></Link>)}</div>
    <div className="columns"><Card className="panel"><header><div><h2>Recent opportunities</h2><p>Your latest internship discoveries</p></div><Link aria-label="Open discovery" to="/discovery"><ArrowUpRight/></Link></header>
      <div className="empty"><div className="radar"><Compass size={30}/></div><h3>No opportunities yet</h3><p>Discovered internships will appear here in Phase 3.</p></div>
    </Card><Card className="panel"><header><div><h2>Application pipeline</h2><p>Application and response metrics</p></div><Layers3 size={19}/></header>
      <ul className="pipeline">{[{name:"Awaiting approval",icon:ListChecks},{name:"Recruiter responses",icon:Inbox},{name:"Response rate",icon:Percent}].map(({name,icon:Icon}) => <li key={name}><Icon size={17}/>{name}<b aria-label="Data unavailable">—</b></li>)}</ul>
      <small>Available with application tracking</small>
    </Card></div>
    <div className="columns"><Card className="panel"><header><div><h2>Workspace activity</h2><p>Live service events</p></div><Link to="/activity">View logs ↗</Link></header>
      {error ? <p role="alert">Activity could not be loaded.</p> : loading ? <p>Loading activity…</p> : entries.length ? <EventList entries={entries}/> : <p>No activity recorded.</p>}
    </Card><Card className="panel"><header><h2>Upcoming interviews</h2><CalendarDays size={19}/></header><div className="quiet"><Radio size={19}/><div><h3>No interviews scheduled</h3><p>Calendar integration arrives in Phase 8.</p></div></div></Card></div>
  </>
}

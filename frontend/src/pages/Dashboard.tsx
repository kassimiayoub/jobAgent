import { agentStatus } from "./AgentControl"
import { calendar, interviewTime, type Interview } from "@/pages/Interviews"
import { application, type ApplicationStats } from "@/lib/applications"
import { useQuery } from "@tanstack/react-query"
import { discover, type Listing, type Stats } from "@/lib/discovery"
import { Link } from "react-router-dom"
import {
  Activity, ArrowRight, ArrowUpRight, CalendarDays, ChartNoAxesColumnIncreasing, CircleCheck,
  CircleAlert, Clock3, Compass, Database, Layers3, Radar, ScanSearch, Sparkles,
} from "lucide-react"
import { Card } from "@/components/ui/card"
import { Badge, CompanyMark, EmptyState, SectionHeader, Skeleton } from "@/components/ui/workspace"
import type { Entry } from "@/lib/workspace"

const format = new Intl.NumberFormat()
const dateOnly = (value: string) => new Date(value + "T12:00:00").toLocaleDateString(undefined, { weekday: "short" })

export function EventList({ entries }: { entries: Entry[] }) {
  return <ul className="events">
    {entries.map(entry => {
      const warning = /error|failed|failure|unavailable|interrupted/i.test(entry.message)
      const Icon = warning ? CircleAlert : CircleCheck
      return <li key={entry.id}>
        <span className={`event-icon ${warning ? "event-warning" : ""}`}><Icon size={16} aria-hidden="true" /></span>
        <span>{entry.message}</span>
        <time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString(undefined, {
          month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
        })}</time>
      </li>
    })}
  </ul>
}

function DiscoveryActivity({ days = [], loading }: { days: NonNullable<Stats["activity"]> | undefined; loading: boolean }) {
  const hasRuns = days.some(day => day.searches > 0)
  const peak = Math.max(1, ...days.map(day => day.added))
  return <Card className="panel">
    <SectionHeader title="Discovery activity" description="New listings from search runs started each day" action={<Badge>Last 7 days</Badge>} />
    {loading ? <Skeleton label="Loading discovery activity" /> : hasRuns ? <>
      <div className="chart-total"><strong>{format.format(days.reduce((sum, day) => sum + day.added, 0))}</strong><span>new internships</span></div>
      <ul className="activity-chart" aria-label="New internship listings by day">
        {days.map(day => <li key={day.date} aria-label={`${day.date}: ${day.added} listings from ${day.searches} searches`}>
          <div className="chart-track" aria-hidden="true">
            <span className="chart-bar" title={`${day.added} new listings · ${day.searches} searches`}
              style={{ height: `${100 * day.added / peak}%` }} data-today={day === days.at(-1) || undefined} />
          </div>
          <small>{dateOnly(day.date)}</small>
        </li>)}
      </ul>
    </> : <EmptyState icon={ChartNoAxesColumnIncreasing} title="No searches recorded this week"
      description="Run a discovery search to start tracking results here." />}
  </Card>
}

function SourceDistribution({ sources = [], loading }: { sources: Stats["sources"]; loading: boolean }) {
  const all = sources.reduce((sum, source) => sum + source.count, 0)
  const visible = sources.slice(0, 5)
  const rest = sources.slice(5).reduce((sum, source) => sum + source.count, 0)
  return <Card className="panel">
    <SectionHeader title="Internships by source" description="Share of saved listings" action={<Database size={18} className="muted-icon" aria-hidden="true" />} />
    {loading ? <Skeleton label="Loading source distribution" /> : all ? <ul className="source-bars">
      {[...visible, ...(rest ? [{label:"Other sources", count:rest }] : [])].map(source => <li key={source.label}>
        <div><strong>{source.label}</strong><span>{format.format(source.count)}</span></div>
        <meter min={0} max={all} value={source.count} aria-label={`${source.label}: ${source.count} of ${all} listings`} />
      </li>)}
    </ul> : <EmptyState icon={Database} title="No source data yet" description="Saved listings will appear by source." />}
  </Card>
}

function RecentOpportunity({ job }: { job: Listing }) {
  return <li><Link to={"/jobs/" + job.id} className="opportunity-row">
    <CompanyMark name={job.company} />
    <div><strong>{job.title}</strong><small>{[job.company, job.location].filter(Boolean).join(" · ")}</small></div>
    {job.match_score != null ? <Badge tone="success">{job.match_score}/100</Badge> :
      <Badge tone={job.freshness === "stale" ? "warning" : "neutral"}>
        {job.freshness === "stale" ? "Stale" : job.analysis_state === "current" ? "Insufficient evidence" : "Needs analysis"}
      </Badge>}
    <ArrowUpRight className="row-arrow" size={15} aria-hidden="true" />
  </Link></li>
}

export function Dashboard({ entries, loading, error, connected }: {entries:Entry[]; loading:boolean; error:boolean; connected:boolean}) {
  const stats = useQuery({ queryKey: ["discovery","stats"], queryFn: () => discover<Stats>("/stats"), retry:false, gcTime:0 })
  const tracking = useQuery({ queryKey: ["applications","stats"], queryFn: () => application<ApplicationStats>("/stats"), retry:false, gcTime:0 })
  const interviews = useQuery({ queryKey: ["calendar","upcoming"], queryFn: () => calendar<Interview[]>("/interviews?upcoming=true"), retry:false, gcTime:0 })
  const agent = useQuery({ queryKey: ["automation"], queryFn: agentStatus, retry:false, gcTime:0, refetchInterval:15000 })
  const summary = stats.data
  const run = agent.data?.history?.find(item => item.status === "running" || item.status === "queued")
  const next = agent.data?.schedules?.find(item => item.task === "discovery")?.due
  const agentLabel = !connected ? "Service offline" : run ? "Agent running" :
    agent.data?.state === "paused" ? "Agent paused" : agent.data?.state === "enabled" ? "Agent idle" :
    agent.data?.state === "disabled" ? "Agent disabled" : "Agent status unavailable"
  const metrics = [
    { label: "Discovered internships", icon: Compass, value: summary?.total, href:"/discovery", context: "All stored opportunities" },
    { label: "New today", icon: Sparkles, value: summary?.today, href:"/discovery", context: "From searches started today" },
    { label: "Strong matches", icon: ScanSearch, value: summary?.strong, href:"/discovery?sort=match_score", context: "Based on verified evidence" },
    { label: "Opportunities to review", icon: Radar, value: summary?.review, href:"/discovery", context: "Relevance or evidence needs review" },
    { label: "Applications submitted", icon: Layers3, value: tracking.data?.applied, href:"/applications", context: "Confirmed by you" },
  ]
  return <div className="dashboard">
    <section className="welcome" aria-labelledby="welcome-title">
      <div className="welcome-content">
        <Badge tone={run ? "success" : "neutral"} dot>{agentLabel}</Badge>
        <h1 id="welcome-title">{summary?.first_name ? `Welcome back, ${summary.first_name}` : "Your search, in focus"}</h1>
        <p>{run?.step || "Review internship discoveries, evaluate your fit, and track applications."}</p>
        <div className="toolbar">
          <Link className="button primary" to="/discovery">Explore internships <ArrowRight size={16} aria-hidden="true" /></Link>
          <Link className="button welcome-secondary" to={stats.isError ? "/profile" : "/agent"}>{stats.isError ? "Unlock workspace" : "View AI agent"}</Link>
        </div>
      </div>
      <div className="welcome-schedule"><span className="welcome-clock"><Clock3 size={19} aria-hidden="true" /></span>
        <div><strong>Next discovery</strong><p>{next ? new Date(next * 1000).toLocaleString(undefined, {
          month:"short", day:"numeric", hour:"numeric", minute:"2-digit", timeZone: agent.data?.policy?.timezone,
        }) : agent.data ? "No discovery scheduled" : "Schedule unavailable"}</p></div>
      </div>
    </section>

    <div className="overview-metrics">{metrics.map(({label,icon:Icon,value,href,context}) => <Link to={href} key={label} className="overview-metric">
      <div><span className="icon-tile"><Icon size={18} aria-hidden="true" /></span><ArrowUpRight size={15} aria-hidden="true" /></div>
      <strong>{value == null ? "—" : format.format(value)}</strong><span>{label}</span><small>{context}</small>
    </Link>)}</div>

    <div className="dashboard-grid">
      <DiscoveryActivity days={summary?.activity} loading={stats.isPending} />
      <SourceDistribution sources={summary?.sources} loading={stats.isPending} />
      <Card className="panel"><SectionHeader title="Recent opportunities" description={summary ? `${summary.relevant} recent relevant opportunities` : undefined}
        action={<Link to="/discovery">View all <ArrowUpRight size={14} aria-hidden="true" /></Link>} />
        {stats.isPending ? <Skeleton label="Loading opportunities" /> : summary?.recent?.length ? <ul className="opportunity-list">
          {summary.recent.map(job => <RecentOpportunity key={job.id} job={job} />)}
        </ul> : <EmptyState icon={Compass} title={stats.isError ? "Discovery unavailable" : "No opportunities to review"}
          description={stats.isError ? "Unlock your profile to view local discoveries." : "Run a search or import a public job link."} />}
      </Card>
      <div className="dashboard-stack">
        <Card className="panel"><SectionHeader title="Interviews and deadlines" action={<Link to="/interviews">Agenda <ArrowUpRight size={14} aria-hidden="true" /></Link>} />
          {interviews.isPending ? <Skeleton label="Loading agenda" /> : interviews.data?.length ? <ul className="events">
            {interviews.data.slice(0, 4).map(row => <li key={row.id}><CalendarDays size={17} aria-hidden="true" />
              <div><Link to="/interviews">{[row.company, row.position].filter(Boolean).join(" · ") || "Interview plan"}</Link>
                <p>{interviewTime(row)}{row.state === "draft" && " · Local plan"}</p></div></li>)}
          </ul> : <p className="quiet">{interviews.isError ? "Local agenda unavailable" : "No upcoming interviews or deadlines."}</p>}
        </Card>
        <Card className="panel"><SectionHeader title="Integration health" action={<Link to="/settings">Settings <ArrowUpRight size={14} aria-hidden="true" /></Link>} />
          <ul className="integration-list">{["gmail", "calendar", "telegram"].map(key => {
            const status = agent.data?.integrations?.[key]
            return <li key={key}><span>{{gmail:"Gmail", calendar:"Google Calendar", telegram:"Telegram"}[key]}</span>
              <Badge dot tone={status === "Connected" || status === "Authorized" ? "success" : status === "Configuration error" ? "warning" : "neutral"}>
                {status || "Unavailable"}</Badge></li>
          })}</ul>
        </Card>
      </div>
      <Card className="panel dashboard-wide"><SectionHeader title="Latest activity" action={<Link to="/activity">View activity logs <ArrowUpRight size={14} aria-hidden="true" /></Link>} />
        {loading ? <Skeleton label="Loading activity" /> : error ? <p role="alert">Activity could not be loaded.</p> :
          entries.length ? <EventList entries={entries} /> : <EmptyState icon={Activity} title="No activity recorded" />}
      </Card>
    </div>
  </div>
}

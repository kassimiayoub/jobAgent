import { useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { profileRequest, ProfileError } from "@/lib/profile"
import { application, type ApplicationRow } from "@/lib/applications"

type Status = { configured: boolean; account: string | null; calendar_id: string | null; timezone: string; pending: boolean; error: string | null }
type Calendar = { id: string; summary: string }
type Details = {
  company: string; position: string; kind: "interview" | "technical_test"; timezone: string
  start: string; end: string | null; location: string; meeting_url: string; notes: string
  application_id: number | null; message_id: number | null
}
export type Interview = Details & { account?: string; calendar_id?: string; id: number; revision: number; state: string; all_day?: boolean; calendar_change?: string }
type Invitation = {
  id: number; category: Details["kind"]; subject: string; company: string; position: string
  application_id: number | null; indication: string; warnings: string[]; dates: string[]
  times: string[]; timezones: string[]; links: string[]
}
type Edit = { details: Details; row?: Interview; invitation?: Invitation }
const defaultZone = "Africa/Casablanca"

export async function calendar<T>(path: string, body?: unknown): Promise<T> {
  const response = await profileRequest("/calendar" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  })
  return response.json()
}

function Failure({ error }: { error: Error }) {
  return <p role="alert">{error instanceof ProfileError && error.status === 401
    ? <Link to="/profile">Unlock My profile</Link> : error.message}</p>
}

function useStatus() {
  return useQuery({
    queryKey: ["calendar", "status"], queryFn: () => calendar<Status>("/status"), retry: false,
    refetchInterval: (query) => query.state.data?.pending ? 2000 : false,
  })
}

function Selection({ status }: { status: Status }) {
  const [id, setId] = useState(status.calendar_id ?? "")
  const [timezone, setTimezone] = useState(status.timezone)
  const choices = useQuery({ queryKey: ["calendar", "choices", status.account],
    queryFn: () => calendar<Calendar[]>("/calendars"), enabled: !!status.account, retry: false })
  const cache = useQueryClient()
  const save = useMutation({
    mutationFn: () => calendar("/settings", { calendar_id: id || null, timezone }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["calendar", "status"] }),
  })
  return <form onSubmit={(event) => {event.preventDefault(); save.mutate()}}>
    <div className="discovery-fields">
      {status.account && <label>Owned calendar<select value={id} onChange={(e) => setId(e.target.value)}>
        <option value="">Select a calendar</option>
        {choices.data?.map((choice) => <option key={choice.id} value={choice.id}>{choice.summary || choice.id}</option>)}
      </select></label>}
      <label>Default interview timezone<input maxLength={75} required value={timezone} onChange={(e) => setTimezone(e.target.value)} /></label>
    </div>
    <button disabled={save.isPending}>Save Calendar settings</button>
    {save.isSuccess && <p>Calendar settings saved.</p>}
    {choices.error && <Failure error={choices.error} />}
    {save.error && <Failure error={save.error} />}
  </form>
}

export function CalendarSettingsCard() {
  const status = useStatus()
  const cache = useQueryClient()
  const action = useMutation({
    mutationFn: (path: string) => calendar<{ url?: string }>(path, {}),
    onSettled: () => cache.invalidateQueries({ queryKey: ["calendar"] }),
  })
  const info = status.data
  return <Card className="panel profile">
    <h2>Google Calendar</h2>
    {status.error && <Failure error={status.error} />}
    {info && <>
      <p>{info.account || "Disconnected"}</p>
      {!info.configured && <p>Place the Desktop OAuth client JSON in the private workspace file <code>calendar/client.json</code> with permissions 0600.</p>}
      {info.pending && action.data?.url && <a href={action.data.url} target="_blank" rel="noreferrer">Continue to Google authorization ↗</a>}
      <div className="profile-actions">
        <button disabled={!info.configured || action.isPending} onClick={() => action.mutate("/connect")}>Connect Calendar</button>
        <button disabled={!(info.account || info.pending) || action.isPending} onClick={() => action.mutate("/disconnect")}>Disconnect Calendar locally</button>
      </div>
      {info.error && <p role="alert">{info.error}</p>}
      <Selection key={info.account || "local"} status={info} />
    </>}
    {action.error && <Failure error={action.error} />}
  </Card>
}

export function interviewTime(row: Interview) {
  if (row.all_day) return row.start.slice(0, 10) + " · All day"
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", timeStyle: "short", timeZone: row.timezone,
  }).format(new Date(row.start)) + " · " + row.timezone
}

function blank(timezone: string): Details {
  return { company: "", position: "", kind: "interview", timezone, start: "", end: null, location: "", meeting_url: "", notes: "", application_id: null, message_id: null }
}

function editDetails(row: Interview): Details {
  const { company, position, kind, timezone, start, end, location, meeting_url, notes, application_id, message_id } = row
  return { company, position, kind, timezone, start, end, location, meeting_url, notes, application_id, message_id }
}

function InterviewEditor({ edit, close }: { edit: Edit; close: () => void }) {
  const [details, update] = useState(edit.details)
  const [search, setSearch] = useState("")
  const apps = useQuery({ queryKey: ["calendar", "applications", search],
    queryFn: () => application<{ items: ApplicationRow[] }>("?q=" + encodeURIComponent(search)), retry: false })
  const cache = useQueryClient()
  const save = useMutation({
    mutationFn: () => edit.row
      ? calendar("/interviews/" + edit.row.id + "/edit", { revision: edit.row.revision, details })
      : calendar("/interviews", details),
    onSuccess: async () => { await cache.invalidateQueries({ queryKey: ["calendar"] }); close() },
  })
  return <Card className="panel">
    <h2>{edit.row ? "Edit interview plan" : "New interview or test deadline"}</h2>
    {edit.invitation && <p>Verify timing, timezone and details against the recruiter message before saving.</p>}
    <form onSubmit={(event) => {event.preventDefault(); save.mutate()}}>
      <fieldset disabled={save.isPending}>
        <div className="discovery-fields">
          {([
            ["company", "Company", 160], ["position", "Position", 180], ["timezone", "IANA timezone", 75],
            ["location", "Location", 300], ["meeting_url", "HTTPS meeting link", 1280],
          ] as const).map(([key, label, length]) => <label key={key}>{label}<input value={details[key]} maxLength={length}
            required={key === "company" || key === "position" || key === "timezone"}
            onChange={(e) => update({...details, [key]: e.target.value})} /></label>)}
          <label>Type<select value={details.kind} onChange={(e) => update({...details, kind: e.target.value as Details["kind"]})}>
            <option value="interview">Interview</option><option value="technical_test">Technical test deadline</option>
          </select></label>
          <label>{details.kind === "interview" ? "Start" : "Deadline"}<input required maxLength={35} placeholder="2027-01-15T10:30"
            value={details.start} onChange={(e) => update({...details, start:e.target.value})} /></label>
          <label>End<input required={details.kind === "interview"} maxLength={35} placeholder="2027-01-15T11:00"
            value={details.end ?? ""} onChange={(e) => update({...details, end:e.target.value || null})} /></label>
          <label>Find application<input maxLength={120} value={search} onChange={(e) => setSearch(e.target.value)} /></label>
          <label>Application<select value={details.application_id ?? ""} onChange={(e) => update({...details, application_id: Number(e.target.value) || null})}>
            <option value="">Unassigned</option>
            {details.application_id && !apps.data?.items.some((row)=>row.id===details.application_id) && <option value={details.application_id}>Application #{details.application_id}</option>}
            {apps.data?.items.map((row) => <option key={row.id} value={row.id}>{row.company} · {row.title}</option>)}
          </select></label>
        </div>
        <p>Use YYYY-MM-DDTHH:MM in the selected timezone. Include an offset for an ambiguous clock time.</p>
        <label>Private preparation notes<textarea rows={4} maxLength={5000} value={details.notes} onChange={(e) => update({...details, notes: e.target.value})} /></label>
        <div className="profile-actions"><button>Save local plan</button><button type="button" onClick={close}>Close</button></div>
      </fieldset>
    </form>
    {apps.error && <Failure error={apps.error} />}
    {save.error && <Failure error={save.error} />}
  </Card>
}

export function Interviews() {
  const status = useStatus()
  const cache = useQueryClient()
  const [editing, setEditing] = useState<Edit>()
  const [conflicts, acceptConflicts] = useState<string | null>(null)
  const [after, page] = useState(0)
  const [expanded, setExpanded] = useState<Invitation>()
  const list = useQuery({ queryKey: ["calendar", "interviews", after], queryFn: () => calendar<Interview[]>("/interviews?after=" + after), retry: false })
  const incoming = useQuery({ queryKey: ["calendar", "invitations"], queryFn: () => calendar<Invitation[]>("/invitations"), retry: false })
  const action = useMutation({
    mutationFn: ({ path, body }: { path: string; body: object }) => calendar<{ updated?: number; partial?: boolean }>(path, body),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["calendar"] }),
  })
  const more = useMutation({ mutationFn: (id: number) => calendar<Invitation>("/invitations/" + id + "/content", {}),
    onSuccess: setExpanded })
  const timezone = status.data?.timezone ?? defaultZone
  const rows = [...(list.data ?? [])].sort((a,b) => Date.parse(a.start) - Date.parse(b.start))

  function confirm(row: Interview, actionName: "publish" | "cancel") {
    const prompt = actionName === "publish" ? "Confirm these exact details in Google Calendar?" :
      row.state === "draft" ? "Cancel this interview plan?" : "Confirm cancellation in Google Calendar?"
    const account = row.account ?? status.data?.account
    const calendar_id = row.calendar_id ?? status.data?.calendar_id
    const target = calendar_id && (row.calendar_id || actionName === "publish") ? " " + account + " · " + calendar_id : ""
    const path = "/interviews/" + row.id + "/confirm"
    if (!window.confirm(prompt + target)) return
    const override = conflicts === path + "/" + row.revision
    acceptConflicts(null)
    action.mutate({ path,
      body: { revision: row.revision, confirmed: true, action: actionName, account, calendar_id, accept_conflicts: override } })
  }
  return <div className="profile discovery">
    <Card className="panel">
      <h2>Interview agenda</h2>
      <p>{status.data?.account && status.data.calendar_id ? "Calendar selected" : "Local workspace · Calendar unavailable"} · <Link to="/settings">Integration settings</Link></p>
      <div className="profile-actions">
        <button onClick={() => setEditing({ details: blank(timezone) })}>New interview</button>
        <button disabled={!status.data?.calendar_id || action.isPending} onClick={() => action.mutate({ path: "/sync", body: {} })}>Synchronize Calendar</button>
      </div>
      {action.error && <Failure error={action.error} />}
      {action.data?.updated != null && <p>{action.data.updated} Calendar records updated.{action.data.partial && " The synchronization window exceeded the scan limit."}</p>}
      {list.error && <Failure error={list.error} />}
      {list.data?.length === 0 && <p>No interviews or test deadlines saved.</p>}
      {rows.map((row) => <article key={row.id}>
        <h3>{[row.company, row.position].filter(Boolean).join(" · ")}</h3>
        <p>{interviewTime(row)} · {row.kind === "technical_test" ? "Technical test" : "Interview"} · {row.state === "pending" ? "Unpublished changes" : row.state}</p>
        {row.location && <p>{row.location}</p>}
        {row.notes && <p>{row.notes}</p>}
        {row.calendar_change && <p role="alert">{row.calendar_change}</p>}
        <div className="profile-actions">
          {row.application_id && <Link to={"/applications/" + row.application_id}>Application</Link>}
          {row.meeting_url && <a href={row.meeting_url} target="_blank" rel="noreferrer">Open meeting link ↗</a>}
          {!["cancelled", "external"].includes(row.state) && <>
            <button onClick={() => setEditing({ row, details: editDetails(row) })}>Edit plan</button>
            <button disabled={!status.data?.account || action.isPending} onClick={() => confirm(row, "publish")}>Confirm Calendar event</button>
            <button disabled={action.isPending} onClick={() => confirm(row, "cancel")}>Cancel event</button>
          </>}
        </div>
      </article>)}
      {action.error?.message.includes("overlapping") && <label><input type="checkbox" checked={conflicts !== null} onChange={(e) => {
        const last = action.variables
        if (last && "revision" in last.body) acceptConflicts(e.target.checked ? last.path + "/" + last.body.revision : null)
      }} /> Confirm despite the calendar conflict on the next attempt</label>}
      {after > 0 && <button onClick={() => page(0)}>First page</button>}
      {rows.length === 100 && <button onClick={() => page(list.data?.at(-1)?.id ?? 0)}>More records</button>}
    </Card>
    {editing && <InterviewEditor key={editing.row?.id ?? editing.invitation?.id ?? "new"} edit={editing} close={() => setEditing(undefined)} />}
    <Card className="panel">
      <h2>Recruiter scheduling messages</h2>
      {incoming.error && <Failure error={incoming.error} />}
      {more.error && <Failure error={more.error} />}
      {incoming.data?.length === 0 && <p>Synchronize Gmail to find interview invitations and test deadlines.</p>}
      {incoming.data?.map((item) => {
        const proposal = expanded?.id === item.id ? expanded : item
        return <article key={item.id}>
          <h3>{item.subject}</h3>
          <p>{proposal.indication} · {[...proposal.dates, ...proposal.times, ...proposal.timezones].join(" · ") || "Timing unavailable"}</p>
          {proposal.warnings.map((warning) => <p key={warning}>{warning}</p>)}
          <div className="profile-actions">
            <button disabled={more.isPending} onClick={() => more.mutate(item.id)}>Extract more from Gmail</button>
            <button onClick={() => setEditing({ invitation: proposal, details: {
              ...blank(timezone), company: proposal.company, position: proposal.position, kind: item.category,
              application_id: item.application_id, message_id: item.id,
              meeting_url: proposal.links.length === 1 ? proposal.links[0] : "",
            } })}>Review as local plan</button>
          </div>
        </article>
      })}
    </Card>
  </div>
}

import { TrackApplication } from "@/pages/Applications"
import { useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import {
  discover,
  type Filters,
  type Settings,
  type Listing,
  type Run,
  type Preset,
  type SourceStatus,
} from "@/lib/discovery"
import { ProfileError } from "@/lib/profile"

function Failure({ error }: { error: Error }) {
  return (
    <p role="alert">
      {error instanceof ProfileError && error.status === 401 ? (
        <Link to="/profile">Unlock My profile to use discovery →</Link>
      ) : (
        error.message
      )}
    </p>
  )
}
function useAction() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body: unknown }) => discover(path, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["discovery"] }),
  })
}

const availabilityLabels = {
  unavailable: "Marked unavailable", stale: "Potentially stale", incomplete: "Incomplete listing",
  provider_seen: "Seen in the provider feed", unverified: "Availability unverified",
}

export function JobDetails({ id }: { id: string }) {
  const query = useQuery({
    queryKey: ["discovery", "detail", id],
    queryFn: () => discover<Listing>("/jobs/" + id),
    retry: false,
    refetchInterval: (query) => query.state.data?.analysis ? 30000 : 15000,
  })
  const action = useAction()
  if (query.error) return <Failure error={query.error} />
  if (!query.data) return <p>Loading opportunity…</p>
  const job = query.data
  return (
    <Card className="panel profile">
      <Link to="/discovery">← Discovery</Link>
      <h2>{job.title}</h2>
      <p>
        {job.company} · {job.location} · {job.source} · {job.published ?? "Date unavailable"}
      </p>
      <p>Verified skills mentioned · {job.skills.join(", ") || "None found"}</p>
      <p>Status · {job.state} · {availabilityLabels[job.availability ?? "unverified"]}
        {job.last_verified && ` · Last seen ${new Date(job.last_verified).toLocaleDateString()}`}
      </p>
      <div className="profile-actions">
        {["shortlisted", "dismissed", "discovered"].map((s, i) => (
          <button
            key={s}
            disabled={action.isPending || job.state === s}
            onClick={() => action.mutate({ path: "/jobs/" + id + "/state", body: { state: s } })}
          >
            {["Shortlist", "Dismiss", "Restore"][i]}
          </button>
        ))}
        <button disabled={action.isPending}
          onClick={() => action.mutate({ path: "/jobs/" + id + "/availability", body: { unavailable: job.availability !== "unavailable" } })}>
          {job.availability === "unavailable" ? "Clear unavailable status" : "Mark unavailable"}
        </button>
        <a href={job.url} target="_blank" rel="noopener noreferrer">
          Original application link ↗
        </a>
      </div>
      <Link to={"/cv-studio?job="+id}>Open optional CV Studio</Link>
      <TrackApplication job={id}/>
      {action.error && <Failure error={action.error} />}
      <button
        disabled={action.isPending}
        onClick={() =>
          action.mutate({
            path:
              "/jobs/" + id + "/analyze" + (job.analysis?.status === "Fallback" ? "?retry=true" : ""),
            body: {},
          })
        }
      >
        {action.isPending
          ? "Working…"
          : job.analysis?.status === "Fallback"
            ? "Retry analysis"
            : "Analyze job"}
      </button>
      {!job.analysis && <p>{job.analysis_state === "stale" ? "Analysis needs a refresh after a matching update." : "Analysis is pending. Analyze this job or wait for the scheduled analysis."}</p>}
      {job.analysis && (
        <section>
          <h3>{job.analysis.score == null ? "Match not scored" : `Match · ${job.analysis.score}/100`}</h3>
          <p>
            {job.analysis.basis}{job.analysis.assessment_scope ? ` · ${job.analysis.assessment_scope}` : ""} · {job.analysis.status} · {job.analysis.eligibility}
            {job.analysis.technical_score != null && ` · Technical compatibility ${job.analysis.technical_score}/100`}
            {job.analysis.workplace && ` · Workplace ${job.analysis.workplace.toLowerCase()}`}
            {job.analysis.evidence_coverage != null && ` · Evidence coverage ${job.analysis.evidence_coverage}%`}
          </p>
          {job.analysis.recommendation && <p>{job.analysis.recommendation}</p>}
          {job.analysis.role_score != null && <p>Role evidence · {job.analysis.role_score}/100</p>}
          {job.analysis.conditions && Object.keys(job.analysis.conditions).length > 0 &&
            <ul>{Object.entries(job.analysis.conditions).map(([label, state]) =>
              <li key={label}>{label} · {state === "unknown" ? "needs confirmation" : state}</li>)}</ul>}
          {job.analysis.technical_groups?.length ? <details>
            <summary>Technical comparisons</summary>
            <ul>{job.analysis.technical_groups.map((item) => <li key={item.category + item.label}>
              <strong>{item.label}</strong> · {item.category.toLowerCase()} · {item.status}
              <p>{item.excerpt}</p>
            </li>)}</ul>
          </details> : null}
          {job.analysis.role_evidence?.length ? <details>
            <summary>How verified evidence relates to the role</summary>
            <ul>{job.analysis.role_evidence.map((item) => <li key={item.topic}>
              <strong>{item.topic}</strong> · {item.scope.replaceAll("_", " ")}
              {item.candidate && <p>{item.candidate} · {item.candidate_excerpt}</p>}
              <p>{item.job_excerpt}</p>{item.note && <p>{item.note}</p>}
            </li>)}</ul>
          </details> : null}
          {(
            [
              ["Posting summary", "summary"],
              ["Responsibilities", "responsibilities"],
              ["Required technical skills", "required_skills"],
              ["Preferred technical skills", "preferred_skills"],
              ["Mandatory skills to verify", "required_gaps"],
              ["Skills without verified evidence", "missing"],
              ["Preferred skills without verified evidence", "preferred_gaps"],
              ["Matching skills", "matching"],
              ["Transferable skills", "transferable"],
              ["Review before an interview", "learning_points"],
              ["Requirements", "requirements"],
              ["Relevant projects", "projects"],
              ["Relevant experience", "experience"],
              ["Verified evidence", "evidence"],
              ["Unknown requirements", "unknown"],
              ["Reasons to apply", "apply"],
              ["Concerns to review", "skip"],
              ["CV adjustments", "adjustments"],
              ["Motivation letter talking points", "talking_points"],
              ["AI-selected requirements", "highlights"],
            ] as const
          ).filter(([, key]) => key === "missing"
            ? job.analysis?.required_gaps === undefined && !!job.analysis?.missing.length
            : !!job.analysis?.[key]?.length).map(([label, key]) => (
            <div key={key}>
              <b>{label}</b>
              {key === "requirements" && job.analysis?.supporting ? (
                <ul className="events">
                  {job.analysis.requirements.map((label) => (
                    <li key={label}><div><strong>{label}</strong><p>{job.analysis?.supporting?.[label]}</p></div></li>
                  ))}
                </ul>
              ) : <p>{job.analysis?.[key]?.join(" · ") || "None identified"}</p>}
            </div>
          ))}
        </section>
      )}
      <h3>Job description</h3>
      <p style={{ whiteSpace: "pre-wrap" }}>
        {job.description || "Incomplete listing. Open the original posting and paste its description using Import a job URL."}
      </p>
    </Card>
  )
}

function SearchForm({
  settings,
  running,
  onStart,
}: {
  settings: Settings
  running: boolean
  onStart: () => void
}) {
  const [form, set] = useState<Filters>(settings.defaults)
  const action = useAction()
  const [keywords, setKeywords] = useState((form.keywords ?? [form.keyword]).join("\n"))
  const [locations, setLocations] = useState((form.locations ?? [form.location]).join("\n"))
  const [name, setName] = useState("")
  const [selected, selectPreset] = useState("")
  const presets = useQuery({
    queryKey: ["discovery", "presets"],
    queryFn: () => discover<Preset[]>("/presets"),
  })
  const states = useQuery({
    queryKey: ["discovery", "sources"],
    queryFn: () => discover<Record<string, SourceStatus>>("/sources"),
    refetchInterval: running ? 2000 : 15000,
  })
  const [now, setNow] = useState(Date.now() / 1000)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const terms = keywords
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean)
  const places = locations
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean)
  const body = { ...form, keyword: terms[0], location: places[0], keywords: terms, locations: places }
  const valid =
    terms.length > 0 &&
    terms.length <= 10 &&
    places.length > 0 &&
    places.length <= 8 &&
    [...terms, ...places].every((s) => s.length <= 150) &&
    form.sources.length > 0
  function load(config: Filters) {
    set({ ...config, sources: config.sources.filter((k) => k in settings.sources) })
    setKeywords((config.keywords ?? [config.keyword]).join("\n"))
    setLocations((config.locations ?? [config.location]).join("\n"))
  }
  function update<K extends keyof Filters>(k: K, v: Filters[K]) {
    set({ ...form, [k]: v })
  }
  return (
    <Card className="panel">
      <header>
        <h2>Search configuration</h2>
        {settings.previous && <button onClick={() => load(settings.previous!)}>Use last search</button>}
      </header>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          action.mutate({ path: "/searches", body }, { onSuccess: onStart })
        }}
      >
        <div className="discovery-fields">
          <label>
            Keywords · one per line (up to 10)
            <textarea rows={3} value={keywords} onChange={(e) => setKeywords(e.target.value)} />
          </label>
          <label>
            Locations · one per line (up to 8)
            <textarea rows={3} value={locations} onChange={(e) => setLocations(e.target.value)} />
          </label>
          <label>
            Required skill
            <input
              maxLength={150}
              list="discovery-skills"
              value={form.skill}
              onChange={(e) => update("skill", e.target.value)}
            />
            <datalist id="discovery-skills">
              {settings.skills.map((skill) => (
                <option key={skill}>{skill}</option>
              ))}
            </datalist>
          </label>
          <label>
            Contract
            <select value={form.kind} onChange={(e) => update("kind", e.target.value)}>
              <option value="internship">Internship</option>
              <option value="pfe">Stage PFE</option>
              <option value="apprenticeship">Apprenticeship</option>
            </select>
          </label>
          {(["days", "months", "limit"] as const).map((k, i) => (
            <label key={k}>
              {
                [
                  "Maximum age in days (0 for any)",
                  "Duration in months (0 for any)",
                  "Match limit per query and source",
                ][i]
              }
              <input
                type="number"
                min={i === 2 ? 1 : 0}
                max={[365, 36, 100][i]}
                value={form[k]}
                onChange={(e) => update(k, Number(e.target.value))}
              />
            </label>
          ))}
        </div>
        <fieldset>
          <legend>Permitted sources</legend>
          {Object.entries(settings.sources).map(([k, name]) => {
            const state = states.data?.[k]
            const wait = Math.max(0, Math.ceil((state?.available ?? 0) - now))
            return (
              <div className="discovery-source" key={k}>
                <label className="source-check">
                  <input
                    type="checkbox"
                    disabled={wait > 0 && !form.sources.includes(k)}
                    checked={form.sources.includes(k)}
                    onChange={(e) =>
                      update(
                        "sources",
                        e.target.checked ? [...form.sources, k] : form.sources.filter((s) => s !== k),
                      )
                    }
                  />
                  <span>
                    {name}
                    <small>
                      {state?.error ??
                        (state?.checked
                          ? "Last request succeeded"
                          : state
                            ? "No requests recorded"
                            : "Status unavailable")}
                      {wait > 0 && ` · Available in ${Math.floor(wait / 60)}m ${wait % 60}s`}
                    </small>
                  </span>
                </label>
                {wait > 0 && !form.sources.includes(k) && (
                  <button type="button" onClick={() => update("sources", [...form.sources, k])}>
                    Queue {name} when available
                  </button>
                )}
              </div>
            )
          })}
        </fieldset>
        {states.error && <Failure error={states.error} />}
        <p>
          {terms.length * places.length * form.sources.length} planned queries · Selected sources on
          cooldown will wait their turn.
        </p>
        <button className="primary" disabled={running || action.isPending || !valid}>
          Search now
        </button>
        {action.error && <Failure error={action.error} />}
      </form>
      <h3>Saved searches</h3>
      <div className="discovery-fields">
        <label>
          Search name
          <input maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          Saved configuration
          <select
            value={selected}
            onChange={(e) => {
              selectPreset(e.target.value)
              const found = presets.data?.find((p) => String(p.id) === e.target.value)
              if (found) load(found.config)
            }}
          >
            <option value="">Select a saved search</option>
            {presets.data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="profile-actions">
        <button
          disabled={!valid || !name.trim() || action.isPending}
          onClick={() =>
            action.mutate(
              { path: "/presets", body: { name, config: body } },
              { onSuccess: () => setName("") },
            )
          }
        >
          Save configuration
        </button>
        <button
          disabled={!selected || action.isPending}
          onClick={() =>
            action.mutate(
              { path: "/presets/" + selected + "/remove", body: {} },
              { onSuccess: () => selectPreset("") },
            )
          }
        >
          Remove saved configuration
        </button>
      </div>
      {presets.error && <Failure error={presets.error} />}
    </Card>
  )
}

function ManualImport({ expanded = false }: { expanded?: boolean }) {
  const client = useQueryClient()
  const [open, setOpen] = useState(expanded)
  const save = useMutation({
    mutationFn: (body: Record<string, FormDataEntryValue>) =>
      discover<{ id: number; created: boolean }>("/jobs/manual", { ...body, published: body.published || null }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["discovery"] }),
  })
  return (
    <Card className="panel">
      <button aria-expanded={open} onClick={() => setOpen(!open)}>
        Import a job URL
      </button>
      {open && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            const form = e.currentTarget
            save.mutate(Object.fromEntries(new FormData(form)), { onSuccess: () => form.reset() })
          }}
        >
          <p>
            Save a listing from any board locally. JobAgent keeps the link and any details you enter. It
            makes no request to the website.
          </p>
          <div className="discovery-fields">
            <label>
              Job URL
              <input required name="url" type="url" maxLength={2048} />
            </label>
            <label>
              Position (optional)
              <input name="title" maxLength={300} />
            </label>
            <label>
              Company (optional)
              <input name="company" maxLength={200} />
            </label>
            <label>
              Location (optional)
              <input name="location" maxLength={200} />
            </label>
            <label>Publication date (optional)<input type="date" name="published" /></label>
            <label>
              Description (paste the listing when available)
              <textarea name="description" maxLength={20000} />
            </label>
          </div>
          <button disabled={save.isPending}>Save job link</button>
          {save.error && <Failure error={save.error} />}
          {save.data && (
            <p role="status">
              {save.data.created ? "Saved" : "Already in discovery"} ·{" "}
              <Link to={"/jobs/" + save.data.id}>View opportunity</Link>
            </p>
          )}
        </form>
      )}
    </Card>
  )
}

const rejectionLabels: Record<string, string> = {
  missing_fields: "missing title, employer or valid link",
  contract: "contract mismatch",
  location: "outside selected geography",
  unknown_location: "location unavailable",
  stale: "stale listings",
  unavailable_details: "listing closed during retrieval",
  unknown_date: "publication date unavailable",
  duration: "duration mismatch or unavailable",
  keyword: "keyword mismatch",
  irrelevant_role: "unrelated roles",
  skill: "skill mismatch",
  duplicate: "already stored",
  unclassified: "older results without a reason",
}

function RunSources({ run }: { run: Run }) {
  return (
    <>
      {run.config.sources.map((source) => {
        const reports = run.reports.filter((r) => r.source === source)
        const found = reports.reduce((sum, r) => sum + r.added + r.existing, 0)
        const distinct = reports.every((r) => r.distinct !== undefined)
          ? reports.reduce((sum, r) => sum + (r.distinct ?? 0), 0)
          : null
        const failures = reports.filter((r) => r.error).length
        const rejected = reports.reduce<Record<string, number>>((counts, report) => {
          for (const [reason, count] of Object.entries(report.rejections ?? {
            unclassified: report.filtered,
            duplicate: report.existing,
          })) {
            if (count) counts[reason] = (counts[reason] ?? 0) + count
          }
          return counts
        }, {})
        return (
          <details key={source}>
            <summary>
              {source} ·{" "}
              {reports.length === 0
                ? "No completed queries"
                : `${distinct === null ? found + " query matches" : distinct + " unique listings"} · ${reports.reduce((sum, r) => sum + r.added, 0)} new · ${failures} failed or skipped`}
            </summary>
            {Object.entries(rejected).length > 0 && (
              <p>{Object.entries(rejected).map(([reason, count]) => `${count} ${rejectionLabels[reason] ?? reason}`).join(" · ")}</p>
            )}
            {reports.map((r, i) => (
              <p key={i}>
                {[r.keyword, r.location].filter(Boolean).join(" · ")} ·{" "}
                {r.error ??
                  (r.seen === 0
                    ? "Source returned zero listings"
                    : `${r.seen} examined · ${r.added} new · ${r.existing} existing · ${r.filtered} filtered`)}
                {r.pages ? ` · ${r.pages} provider pages` : ""}
                {r.next_offset != null ? " · More results queued" : ""}
                {r.limit_reason ? ` · ${r.limit_reason}` : ""}
              </p>
            ))}
          </details>
        )
      })}
    </>
  )
}

function OtherSources() {
  return (
    <details className="panel">
      <summary>Native alerts and manual sources</summary>
      <p>Open the provider’s own alerts, then paste the public listing URL and description into Import a job URL. Gmail can display job alerts in Inbox.</p>
      <ul>
        <li><a href="https://www.linkedin.com/help/linkedin/answer/a511279" target="_blank" rel="noreferrer">LinkedIn native alerts</a> · manual import</li>
        <li><a href="https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts" target="_blank" rel="noreferrer">Indeed native alerts</a> · manual import</li>
        <li>ReKrute, Emploi.ma, Stagiaires.ma, ANAPEC and other employer sites · manual import</li>
      </ul>
      <p>Direct job search requires authorized access. Automatic Gmail alert ingestion is gated pending provider and Google API permission.</p>
    </details>
  )
}

export function Discovery() {
  const [routeParams] = useSearchParams()
  const importFromAlert = routeParams.get("import") === "alert"
  const settings = useQuery({
    queryKey: ["discovery", "config"],
    queryFn: () => discover<Settings>("/config"),
    retry: false,
  })
  const [page, setPage] = useState(1),
    [historyPage, setHistory] = useState(1)
  const [filters, setFilters] = useState({ q: "", location: "", state: "all", relevance: "all", sort: "priority" })
  const latest = useQuery({
    queryKey: ["discovery", "runs", 1],
    queryFn: () => discover<Run[]>("/searches?page=1"),
    enabled: !!settings.data,
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 1200 : 10000),
  })
  const older = useQuery({
    queryKey: ["discovery", "runs", historyPage],
    queryFn: () => discover<Run[]>("/searches?page=" + historyPage),
    enabled: !!settings.data && historyPage > 1,
  })
  const runs = historyPage === 1 ? latest : older
  const active = latest.data?.find((r) => r.status === "running")
  const params = new URLSearchParams({ ...filters, page: String(page) })
  const results = useQuery({
    queryKey: [
      "discovery",
      "jobs",
      params.toString(),
      latest.data?.[0]?.id,
      latest.data?.[0]?.status,
      latest.data?.[0]?.reports.reduce((total, report) => total + (report.pages ?? 1), 0),
    ],
    queryFn: () => discover<{ items: Listing[]; total: number }>("/jobs?" + params),
    enabled: !!settings.data,
    refetchInterval: 30000,
  })
  const cache = useQueryClient()
  const batch = useMutation({
    mutationFn: async (jobs: Listing[]) => {
      for (const job of jobs) await discover("/jobs/" + job.id + "/analyze", {})
      return jobs.length
    },
    onSettled: () => cache.invalidateQueries({ queryKey: ["discovery"] }),
  })
  const shortlist = results.data?.items.filter((j) => j.state === "shortlisted") ?? []
  const cancel = useAction()
  if (settings.error)
    return (
      <Card className="panel">
        <Failure error={settings.error} />
      </Card>
    )
  if (!settings.data) return <p>Loading discovery…</p>
  function filter(k: keyof typeof filters, v: string) {
    setFilters({ ...filters, [k]: v })
    setPage(1)
  }
  return (
    <div className="profile discovery">
      {importFromAlert && <ManualImport key="alert" expanded />}
      <SearchForm settings={settings.data} running={!!active} onStart={() => setHistory(1)} />
      <OtherSources />
      {!importFromAlert && <ManualImport />}
      <Card className="panel">
        <h2>Search history</h2>
        {active && historyPage > 1 && <button onClick={() => setHistory(1)}>View active search</button>}
        {runs.error && <Failure error={runs.error} />}
        {!runs.data?.length && <p>No searches recorded.</p>}
        {runs.data?.map((r) => (
          <article key={r.id}>
            <b>
              {(r.config.keywords ?? [r.config.keyword || "All keywords"]).join(", ")} ·{" "}
              {(r.config.locations ?? [r.config.location || "All locations"]).join(", ")}
            </b>
            <p>
              {new Date(r.started).toLocaleString()} · {r.status} · {r.reports.filter(report => report.next_offset == null).length}/
              {r.config.sources.length *
                (r.config.keywords?.length ?? 1) *
                (r.config.locations?.length ?? 1)}{" "}
              queries{r.current && " · " + r.current}
            </p>
            <RunSources run={r} />
            {["paused", "interrupted"].includes(r.status) &&
              <button disabled={cancel.isPending} onClick={() => cancel.mutate({ path: "/searches/" + r.id + "/resume", body: {} })}>
                Resume unfinished queries
              </button>}

            {r.status === "running" && (
              <button
                disabled={cancel.isPending}
                onClick={() => cancel.mutate({ path: "/searches/" + r.id + "/cancel", body: {} })}
              >
                Cancel search
              </button>
            )}
          </article>
        ))}
        {cancel.error && <Failure error={cancel.error} />}
        <div className="profile-actions">
          <button disabled={historyPage === 1} onClick={() => setHistory(historyPage - 1)}>
            Newer searches
          </button>
          <button disabled={runs.data?.length !== 10} onClick={() => setHistory(historyPage + 1)}>
            Older searches
          </button>
        </div>
      </Card>
      <Card className="panel">
        <h2>Discovered internships</h2>
        {shortlist.length > 0 && (
          <button disabled={batch.isPending || cancel.isPending} onClick={() => batch.mutate(shortlist)}>
            {batch.isPending ? "Analyzing shortlist…" : "Analyze shortlisted jobs on this page"}
          </button>
        )}
        {batch.error && <Failure error={batch.error} />}
        {batch.isSuccess && <p>Analyzed {batch.data} shortlisted opportunities.</p>}
        <div className="discovery-fields">
          <label>
            Title or company
            <input value={filters.q} onChange={(e) => filter("q", e.target.value)} />
          </label>
          <label>
            Filter location
            <input value={filters.location} onChange={(e) => filter("location", e.target.value)} />
          </label>
          <label>
            Status
            <select value={filters.state} onChange={(e) => filter("state", e.target.value)}>
              {["all", "discovered", "shortlisted", "dismissed"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <label>
            Relevance
            <select value={filters.relevance} onChange={(e) => filter("relevance", e.target.value)}>
              <option value="all">All opportunities</option>
              <option value="relevant">Relevant</option>
              <option value="uncertain">Needs review</option>
              <option value="irrelevant">Irrelevant</option>
            </select>
          </label>
          <label>
            Sort by
            <select value={filters.sort} onChange={(e) => filter("sort", e.target.value)}>
              {["priority", "match_score", "published", "company", "recent"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
        </div>
        {results.error ? (
          <Failure error={results.error} />
        ) : !results.data ? (
          <p>Loading results…</p>
        ) : !results.data.total ? (
          <p>No internships match these filters.</p>
        ) : (
          <div className="job-table">
            <table>
              <thead>
                <tr>
                  {["Position", "Company", "Location", "Published", "Source", "Status", "Match"].map(
                    (s) => (
                      <th key={s}>{s}</th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {results.data.items.map((j) => (
                  <tr key={j.id}>
                    <td>
                      <Link to={"/jobs/" + j.id}>{j.title}</Link>
                    </td>
                    <td>{j.company}</td>
                    <td>{j.location}</td>
                    <td>{j.published ?? "Unknown"}{j.freshness === "stale" && <small> · Potentially stale</small>}</td>
                    <td>{j.source}{j.last_verified && <small> · Seen {new Date(j.last_verified).toLocaleDateString()}</small>}</td>
                    <td>{j.state}<small> · {j.availability === "unavailable" || j.availability === "incomplete"
                      ? availabilityLabels[j.availability] : j.relevance === "uncertain" ? "Needs relevance review" : j.relevance}</small></td>
                    <td>
                      {j.match_score == null ? (j.analysis_state === "current" ? "Insufficient evidence" : j.analysis_state === "stale" ? "Needs refresh" : "Pending analysis") : j.match_score + "/100"}{" "}
                      <button
                        disabled={cancel.isPending || batch.isPending}
                        onClick={() => cancel.mutate({ path: "/jobs/" + j.id + "/analyze", body: {} })}
                      >
                        Analyze
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="profile-actions">
          <button disabled={page === 1} onClick={() => setPage(page - 1)}>
            Previous
          </button>
          <span>
            Page {page} · {results.data?.total ?? 0} results
          </span>
          <button disabled={page * 15 >= (results.data?.total ?? 0)} onClick={() => setPage(page + 1)}>
            Next
          </button>
        </div>
      </Card>
    </div>
  )
}

export function Agent() {
  const query = useQuery({
    queryKey: ["discovery", "agent"],
    queryFn: () =>
      discover<{
        model: string
        connection: string
        busy: boolean
        job: number | null
        error: string | null
      }>("/agent"),
    refetchInterval: 5000,
    retry: false,
  })
  if (query.error) return <Failure error={query.error} />
  const a = query.data
  return (
    <Card className="panel profile">
      <h2>Local inference</h2>
      {a ? (
        <>
          <p>Ollama · {a.connection}</p>
          <p>Selected model · {a.model}</p>
          <p>Activity · {a.job ? "Analyzing opportunity " + a.job : a.busy ? "Processing" : "Idle"}</p>
          <p>Last inference error · {a.error ?? "None recorded"}</p>
        </>
      ) : (
        <p>Checking Ollama…</p>
      )}
    </Card>
  )
}

import { useState } from "react"
import { Link } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { discover, type Filters, type Settings, type Listing, type Run } from "@/lib/discovery"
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

export function JobDetails({ id }: { id: string }) {
  const query = useQuery({
    queryKey: ["discovery", "detail", id],
    queryFn: () => discover<Listing>("/jobs/" + id),
    retry: false,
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
      <p>Status · {job.state}</p>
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
        <a href={job.url} target="_blank" rel="noopener noreferrer">
          Original application link ↗
        </a>
      </div>
      {action.error && <Failure error={action.error} />}
      <h3>Job description</h3>
      <p style={{ whiteSpace: "pre-wrap" }}>
        {job.description || "The source supplied no description."}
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
  function update<K extends keyof Filters>(k: K, v: Filters[K]) {
    set({ ...form, [k]: v })
  }
  return (
    <Card className="panel">
      <header>
        <h2>Search configuration</h2>
        {settings.previous && <button onClick={() => set(settings.previous!)}>Use last search</button>}
      </header>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          action.mutate({ path: "/searches", body: form }, { onSuccess: onStart })
        }}
      >
        <div className="discovery-fields">
          {(["keyword", "location", "skill"] as const).map((k, i) => (
            <label key={k}>
              {["Search keyword", "Location or Remote", "Required skill"][i]}
              <input
                maxLength={150}
                list={"options-" + k}
                value={form[k]}
                onChange={(e) => update(k, e.target.value)}
              />
              <datalist id={"options-" + k}>
                {[settings.keywords, settings.locations, settings.skills][i].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </datalist>
            </label>
          ))}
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
                  "Results per source",
                ][i]
              }
              <input
                type="number"
                min={i === 2 ? 1 : 0}
                max={[365, 36, 10][i]}
                value={form[k]}
                onChange={(e) => update(k, Number(e.target.value))}
              />
            </label>
          ))}
        </div>
        <fieldset>
          <legend>Permitted sources</legend>
          {Object.entries(settings.sources).map(([k, name]) => (
            <label className="source-check" key={k}>
              <input
                type="checkbox"
                checked={form.sources.includes(k)}
                onChange={(e) =>
                  update(
                    "sources",
                    e.target.checked ? [...form.sources, k] : form.sources.filter((s) => s !== k),
                  )
                }
              />
              {name}
            </label>
          ))}
        </fieldset>
        <button className="primary" disabled={running || action.isPending || !form.sources.length}>
          Search now
        </button>
        {action.error && <Failure error={action.error} />}
      </form>
    </Card>
  )
}

export function Discovery() {
  const settings = useQuery({
    queryKey: ["discovery", "config"],
    queryFn: () => discover<Settings>("/config"),
    retry: false,
  })
  const [page, setPage] = useState(1),
    [historyPage, setHistory] = useState(1)
  const [filters, setFilters] = useState({ q: "", location: "", state: "all", sort: "priority" })
  const runs = useQuery({
    queryKey: ["discovery", "runs", historyPage],
    queryFn: () => discover<Run[]>("/searches?page=" + historyPage),
    enabled: !!settings.data,
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 1200 : 10000),
  })
  const active = runs.data?.find((r) => r.status === "running")
  const params = new URLSearchParams({ ...filters, page: String(page) })
  const results = useQuery({
    queryKey: [
      "discovery",
      "jobs",
      params.toString(),
      runs.data?.[0]?.status,
      runs.data?.[0]?.reports.length,
    ],
    queryFn: () => discover<{ items: Listing[]; total: number }>("/jobs?" + params),
    enabled: !!settings.data,
  })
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
      <SearchForm settings={settings.data} running={!!active} onStart={() => setHistory(1)} />
      <Card className="panel">
        <h2>Search history</h2>
        {runs.error && <Failure error={runs.error} />}
        {!runs.data?.length && <p>No searches recorded.</p>}
        {runs.data?.map((r) => (
          <article key={r.id}>
            <b>
              {r.config.keyword || "All keywords"} · {r.config.location || "All locations"}
            </b>
            <p>
              {new Date(r.started).toLocaleString()} · {r.status} · {r.reports.length}/
              {r.config.sources.length} sources{r.current && " · " + r.current}
            </p>
            {r.reports.map((s) => (
              <p key={s.source}>
                {s.source} ·{" "}
                {s.error ??
                  `${s.seen} examined · ${s.added} new · ${s.existing} existing · ${s.filtered} filtered`}
              </p>
            ))}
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
            Sort by
            <select value={filters.sort} onChange={(e) => filter("sort", e.target.value)}>
              {["priority", "published", "company", "recent"].map((s) => (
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
                  {["Position", "Company", "Location", "Published", "Source", "Status"].map((s) => (
                    <th key={s}>{s}</th>
                  ))}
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
                    <td>{j.published ?? "Unknown"}</td>
                    <td>{j.source}</td>
                    <td>{j.state}</td>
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

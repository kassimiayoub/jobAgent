import { ArrowUpRight, Bookmark, ChevronLeft, Compass, Grid2X2, List, ScanSearch, SlidersHorizontal, X } from "lucide-react"
import { Badge, CompanyMark, DisclosureLabel, EmptyState, SectionHeader, Skeleton } from "@/components/ui/workspace"
import { OpportunityEnrichment } from "@/components/OpportunityEnrichment"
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
  closed: "Closed", open: "Verified open", potentially_stale: "Potentially stale", unverified: "Availability unverified",
}

function sourceName(source?: string) {
  return source ? ({ "linkedin-manual": "LinkedIn · manual", "indeed-manual": "Indeed · manual", manual: "Manual import", jooble: "Jooble Morocco", forvismazars: "Forvis Mazars" }[source] ??
    source[0].toUpperCase() + source.slice(1)) : "Source unspecified"
}

function EvidenceList({ items }: { items?: string[] }) {
  return items?.length ? <ul className="evidence-list">{items.map((item, index) => <li key={index}>{item}</li>)}</ul> :
    <p className="empty-copy">No evidence identified.</p>
}

function Compatibility({ label, value }: { label: string; value?: number | null }) {
  return <div className="compatibility">
    <span>{label}</span>
    {value == null ? <strong className="unscored">Insufficient evidence</strong> : <>
      <strong>{value}<small>/100</small></strong>
      <meter min={0} max={100} value={value} aria-label={label} />
    </>}
  </div>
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
  if (!query.data) return <Card className="panel"><Skeleton label="Loading opportunity" /></Card>
  const job = query.data
  const analysis = job.analysis
  const contract = /\bpfe\b/i.test(job.title) ? "Stage PFE" : /\b(?:alternance|apprentice)\b/i.test(job.title) ? "Apprenticeship" :
    /\b(?:stage|stagiaire|intern|internship)\b/i.test(job.title) ? "Internship" : "Contract unspecified"
  const sectionLinks = [["job-overview", "Overview"], ["job-duties", "Responsibilities"], ["job-fit", "Evidence"], ["job-eligibility", "Eligibility"], ["job-preparation", "Preparation"], ["job-original", "Description"]]
  return (
    <div className="profile discovery job-details">
      <Link className="back-link" to="/discovery"><ChevronLeft size={16} aria-hidden="true" /> Internship discovery</Link>
      <Card className="panel job-hero">
        <div className="job-hero-content">
          <CompanyMark name={job.company} />
          <div><div className="toolbar"><Badge>{contract}</Badge><Badge tone={job.availability === "closed" || job.freshness === "stale" ? "warning" : "neutral"} dot>{availabilityLabels[job.availability ?? "unverified"]}</Badge></div>
            <h1>{job.title}</h1>
            <p className="company-line">{job.company || "Employer unspecified"} <span>·</span> {job.location || "Location unspecified"}</p>
          </div>
        </div>
        <dl className="job-facts">
          <div><dt>Discovered</dt><dd>{job.discovered_at ? new Date(job.discovered_at).toLocaleDateString() : "Date unavailable"}</dd></div>
          <div><dt>Published</dt><dd>{job.published ?? "Date unavailable"}</dd></div>
          <div><dt>Source</dt><dd>{sourceName(job.source)}</dd></div>
          <div><dt>Last seen in source</dt><dd>{job.last_seen ? new Date(job.last_seen).toLocaleDateString() : "Unverified"}</dd></div>
          <div><dt>Availability checked</dt><dd>{job.availability_verified_at ? new Date(job.availability_verified_at).toLocaleString() : "Date unavailable"}{job.availability_source ? ` · ${job.availability_source === "owner" ? "Owner review" : sourceName(job.availability_source)}` : ""}</dd></div>
          {job.original_company && job.original_company !== job.company && <div><dt>Employer label from source</dt><dd>{job.original_company}</dd></div>}
          {job.jooble_updated && <div><dt>Updated by Jooble</dt><dd>{job.jooble_updated_local
            ? job.jooble_updated.replace("T", " ") + " · timezone unspecified" : new Date(job.jooble_updated).toLocaleString()}</dd></div>}
          {job.jooble_origin && <div><dt>Original source reported by Jooble</dt><dd>{job.jooble_origin}</dd></div>}
          {job.requisition && <div><dt>Employer reference</dt><dd>{job.requisition}</dd></div>}
          {job.duration_months && <div><dt>Confirmed duration</dt><dd>{job.duration_months} months</dd></div>}
          <div><dt>Workplace</dt><dd>{analysis?.workplace || "Unspecified"}</dd></div>
        </dl>
        <div className="toolbar">
          {(job.employer_url || job.url) && <a className="button primary" href={job.employer_url || job.url} target="_blank" rel="noopener noreferrer">
            {job.employer_url ? "Open employer posting" : job.source === "jooble" ? "Open Jooble listing" : "Original application link"} <ArrowUpRight size={16} aria-hidden="true" />
          </a>}
          {job.jooble_url && (job.source !== "jooble" || job.employer_url) && <a className="button" href={job.jooble_url} target="_blank" rel="noopener noreferrer">Also listed on Jooble</a>}
          {job.availability !== "closed" && <TrackApplication job={id}/>}
          <button disabled={action.isPending || (job.availability === "closed" && job.state !== "shortlisted")} onClick={() => action.mutate({
            path: "/jobs/" + id + "/state", body: { state: job.state === "shortlisted" ? "discovered" : "shortlisted" },
          })}><Bookmark size={15} aria-hidden="true" />{job.state === "shortlisted" ? "Remove from shortlist" : "Shortlist"}</button>
          <details className="job-more"><summary>More actions</summary><div className="toolbar">
            <button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/state", body: { state: job.state === "dismissed" ? "discovered" : "dismissed" },
            })}>{job.state === "dismissed" ? "Restore" : "Dismiss"}</button>
            <button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/availability", body: { unavailable: true },
            })}>Confirm closed</button>
            <button disabled={action.isPending} onClick={() => {
              if (window.confirm("Have you checked that the original posting is currently accepting applications?")) {
                action.mutate({ path: "/jobs/" + id + "/availability", body: { unavailable: false } })
              }
            }}>Confirm open from original posting</button>
            <Link className="button" to={"/cv-studio?job=" + id}>Open optional CV Studio</Link>
          </div></details>
        </div>
        {action.error && <Failure error={action.error} />}
      </Card>

      <OpportunityEnrichment job={job} />
      {!!job.duplicate_candidates?.length && <Card className="panel">
        <SectionHeader title="Duplicate review" description="Link records for notification deduplication. Each record keeps its application history and decisions." />
        <ul className="evidence-list">{job.duplicate_candidates.map(candidate => <li key={candidate.id}>
          <Link to={"/jobs/" + candidate.id}>{candidate.title}</Link>
          <p>{sourceName(candidate.source)} · {candidate.location} · {candidate.reason}</p>
          <div className="toolbar"><Badge>{candidate.status === "confirmed" ? "Same opportunity" :
            candidate.status === "separate" ? "Kept separate" : "Possible duplicate"}</Badge>
            {candidate.status !== "confirmed" && <button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/duplicate-review", body: { job_id: candidate.id, same_opportunity: true },
            })}>Confirm same opportunity</button>}
            {candidate.status !== "separate" && <button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/duplicate-review", body: { job_id: candidate.id, same_opportunity: false },
            })}>Keep separate</button>}
          </div>
        </li>)}</ul>
      </Card>}
      {analysis && <nav aria-label="Opportunity sections" className="section-links">
        {sectionLinks.map(([key, label]) => <a href={"#" + key} key={key}>{label}</a>)}
      </nav>}
      <Card className="panel" id="job-overview">
        <SectionHeader title="Opportunity analysis" description={analysis?.assessment_scope} action={
          <button className="secondary" disabled={action.isPending} onClick={() => action.mutate({
            path: "/jobs/" + id + "/analyze", body: {},
          })}><ScanSearch size={16} aria-hidden="true" />
            {action.isPending ? "Working…" : "Analyze job"}
          </button>
        } />
        {job.description_is_snippet && <p className="empty-copy">Jooble supplied an excerpt. Check the full listing for mandatory qualifications and academic eligibility.</p>}
        {analysis ? <>
          <h3 className="match-title">{analysis.score == null ? "Match not scored" : `Match · ${analysis.score}/100`}</h3>
          {analysis.priority_label && <Badge tone={analysis.priority_label === "Strong opportunity" ? "success" :
            analysis.priority_label === "Confirmed incompatibility" ? "warning" : "neutral"}>{analysis.priority_label}</Badge>}
          {analysis.recommendation && <p>{analysis.recommendation}</p>}
          <div className="compatibility-grid">
            <Compatibility label="Technical compatibility" value={analysis.technical_score} />
            <Compatibility label="Role evidence" value={analysis.role_score} />
            <Compatibility label="Evidence coverage" value={analysis.evidence_coverage} />
            <div className="compatibility"><span>Eligibility</span><strong className="unscored">{analysis.eligibility}</strong></div>
          </div>
          <p className="empty-copy">{analysis.basis}</p>
          {analysis.coverage_counts && analysis.coverage_counts.extracted > 0 && <p className="empty-copy">
            Evidence resolved for {analysis.coverage_counts.compared} of {analysis.coverage_counts.extracted} extracted criteria.
          </p>}
          <details className="inline-disclosure"><summary><DisclosureLabel>How this assessment was made</DisclosureLabel></summary>
            <p>{analysis.method ?? analysis.status}</p>
            <p>Technical compatibility covers named qualifications. Role evidence covers work and competency topics relevant to this posting.</p>
          </details>
          {!!analysis.summary?.length && <div className="evidence-section"><h3>Posting summary</h3><EvidenceList items={analysis.summary} /></div>}
        </> : <EmptyState icon={ScanSearch} title={job.analysis_state === "stale" ? "Analysis needs a refresh" : "Analysis pending"}
          description={job.analysis_stale_reason ?? "Analyze the posting to compare it with your verified experience."} />}
        {job.previous_analysis && <details className="inline-disclosure"><summary><DisclosureLabel>Previous assessment</DisclosureLabel></summary>
          <p>{job.previous_analysis.recommendation ?? job.previous_analysis.basis}</p>
          <EvidenceList items={job.previous_analysis.required_gaps} />
        </details>}
      </Card>

      {analysis && <>
        <div className="detail-grid">
          <Card className="panel" id="job-duties">
            <SectionHeader title="Responsibilities" /><EvidenceList items={analysis.responsibilities} />
            <div className="evidence-section"><h3>Required technical qualifications</h3>
              {analysis.required_skills?.length ? <EvidenceList items={analysis.required_skills} /> : <p>No named technical prerequisites extracted.</p>}
            </div>
            <div className="evidence-section"><h3>Preferred qualifications</h3><EvidenceList items={analysis.preferred_skills} /></div>
            {!!analysis.work_technologies?.length && <div className="evidence-section">
              <h3>Technologies mentioned in the work</h3><EvidenceList items={analysis.work_technologies} />
            </div>}
            {!!analysis.competency_fit?.length && <div className="evidence-section"><h3>Broader competencies</h3>
              <ul className="evidence-list">{analysis.competency_fit.map(item => <li key={item.topic}>
                <strong>{item.topic}</strong> · {item.category.toLowerCase()} · {item.scope.replaceAll("_", " ")}
                {item.candidate && <p>{item.candidate}</p>}<p>{item.job_excerpt}</p>
              </li>)}</ul>
            </div>}
            {!!analysis.requirements?.length && <details className="inline-disclosure"><summary><DisclosureLabel>Original requirement excerpts</DisclosureLabel></summary>
              <ul className="evidence-list">{analysis.requirements.map(label =>
                <li key={label}><strong>{label}</strong>{analysis.supporting?.[label] && <p>{analysis.supporting[label]}</p>}</li>)}</ul>
            </details>}
          </Card>
          <Card className="panel" id="job-fit">
            <SectionHeader title="Candidate evidence" />
            <div className="evidence-section"><h3>Verified matching skills</h3><EvidenceList items={analysis.matching} /></div>
            <div className="evidence-section"><h3>Transferable skills</h3><EvidenceList items={analysis.transferable} /></div>
            <div className="evidence-section"><h3>Missing or unverified qualifications</h3><EvidenceList items={analysis.required_gaps ?? analysis.missing} />
              {!!analysis.required_competency_gaps?.length && <><h3>Required competencies to confirm</h3><EvidenceList items={analysis.required_competency_gaps} /></>}
              {!!analysis.preferred_gaps?.length && <><h3>Preferred skills to verify</h3><EvidenceList items={analysis.preferred_gaps} /></>}
            </div>
            <div className="evidence-section"><h3>Relevant projects and experience</h3>
              {analysis.candidate_examples?.length ? <ul className="evidence-list">{analysis.candidate_examples.map((item, index) =>
                <li key={item.name + index}><strong>{item.name}</strong> · {item.section === "experience" ? "Professional experience" : "Project"} · {item.scope.replaceAll("_", " ")}
                  {item.topics.length > 0 && <small>{item.topics.join(", ")}</small>}<p>{item.excerpt}</p>
                </li>)}</ul> : <EvidenceList items={[...analysis.projects, ...analysis.experience]} />}
            </div>
            {!!analysis.role_evidence?.length && <details className="inline-disclosure"><summary><DisclosureLabel>How evidence relates to the job</DisclosureLabel></summary>
              <ul className="evidence-list">{analysis.role_evidence.map((item) => <li key={item.topic}>
                <strong>{item.topic}</strong> · {item.scope.replaceAll("_", " ")}
                {item.candidate && <p>{item.candidate} · {item.candidate_excerpt}</p>}
                <p>{item.job_excerpt}</p>{item.note && <p>{item.note}</p>}
              </li>)}</ul>
            </details>}
            {!!analysis.technical_groups?.length && <details className="inline-disclosure"><summary><DisclosureLabel>Technical comparisons</DisclosureLabel></summary>
              <ul className="evidence-list">{analysis.technical_groups.map(item => <li key={item.category + item.label}>
                <strong>{item.label}</strong> · {item.category.toLowerCase()} · {item.status}<p>{item.excerpt}</p>
              </li>)}</ul>
            </details>}
          </Card>
          <Card className="panel" id="job-eligibility">
            <SectionHeader title="Eligibility and open questions" />
            {Object.keys(analysis.conditions ?? {}).length ? <ul className="evidence-list">{Object.entries(analysis.conditions ?? {}).map(([label, state]) =>
              <li key={label}>{label} · <Badge tone={state === "supported" ? "success" : "warning"}>{state === "unknown" ? "Needs confirmation" : state === "potential" ? "Potentially relevant education · confirm level" : state}</Badge></li>)}</ul> : <p className="empty-copy">Academic eligibility, start date, or duration may need confirmation.</p>}
            {analysis.geography && <p>{analysis.geography}</p>}
            <EvidenceList items={analysis.unknown} />
            {!!analysis.apply?.length && <><h3>Reasons to consider</h3><EvidenceList items={analysis.apply} /></>}
            {!!analysis.skip?.length && <><h3>Concerns to review</h3><EvidenceList items={analysis.skip} /></>}
            {!!analysis.evidence?.length && <details className="inline-disclosure"><summary><DisclosureLabel>Verified evidence notes</DisclosureLabel></summary><EvidenceList items={analysis.evidence} /></details>}
          </Card>
          <Card className="panel" id="job-preparation">
            <SectionHeader title="Prepare your application" />
            <div className="evidence-section"><h3>CV adjustments</h3><EvidenceList items={analysis.adjustments} /></div>
            <div className="evidence-section"><h3>Motivation letter talking points</h3><EvidenceList items={analysis.talking_points} /></div>
            <div className="evidence-section"><h3>Interview preparation</h3><EvidenceList items={analysis.learning_points} /></div>
            {!!analysis.highlights?.length && <><h3>Local AI-selected requirements</h3><EvidenceList items={analysis.highlights} /></>}
          </Card>
        </div>
      </>}
      <Card className="panel" id="job-original">
        <SectionHeader title={job.description_is_snippet ? "Provider excerpt" : job.description_source === "owner" ? "Employer description supplied by you" : "Job description"}
          description={job.enriched_at ? "Owner-reviewed information saved " + new Date(job.enriched_at).toLocaleDateString() : undefined} />
        <p className="posting-text">{job.description || "Use Enrich opportunity to add the employer’s description."}</p>
        {job.original_description && !job.description_is_snippet && job.original_description !== job.description && job.description_source === "owner" &&
          <details className="inline-disclosure"><summary><DisclosureLabel>Original provider text</DisclosureLabel></summary>
            <p className="posting-text">{job.original_description}</p>
          </details>}
      </Card>
    </div>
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
  const [configurationOpen, setConfigurationOpen] = useState(!settings.previous)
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
  const client = useQueryClient()
  const probe = useMutation({
    mutationFn: () => discover<{ok: boolean; error: string | null}>("/sources/jooble/test", {}),
    onSettled: () => client.invalidateQueries({ queryKey: ["discovery", "sources"] }),
  })
  const [now, setNow] = useState(Date.now() / 1000)
  useEffect(() => {
    if (!configurationOpen) return
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => window.clearInterval(timer)
  }, [configurationOpen])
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
      <SectionHeader title="Search configuration" description={`${terms.length * places.length * form.sources.length} possible query combinations`} action={
        <button aria-expanded={configurationOpen} aria-controls="discovery-configuration" onClick={() => setConfigurationOpen(!configurationOpen)}>
          <SlidersHorizontal size={16} aria-hidden="true" />{configurationOpen ? "Collapse filters" : "Configure search"}
        </button>
      } />
      {!configurationOpen && <p>{terms.join(" · ")} • {places.join(" · ")} • {form.sources.length} sources</p>}
      {configurationOpen && settings.previous && <button className="previous-search" onClick={() => load(settings.previous!)}>Use last search</button>}
      <form id="discovery-configuration" hidden={!configurationOpen}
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
        <div className="query-chips">
          <div className="toolbar" aria-label="Selected keywords">{terms.map((term, index) => <button key={index} type="button" className="chip" onClick={() => setKeywords(terms.filter((_, i) => i !== index).join("\n"))} aria-label={`Remove keyword ${term}`}>{term}<X size={12} aria-hidden="true" /></button>)}</div>
          <div className="toolbar" aria-label="Selected locations">{places.map((place, index) => <button key={index} type="button" className="chip" onClick={() => setLocations(places.filter((_, i) => i !== index).join("\n"))} aria-label={`Remove location ${place}`}>{place}<X size={12} aria-hidden="true" /></button>)}</div>
        </div>
        <fieldset className="source-grid">
          <legend>Automatic discovery sources</legend>
          {Object.entries(settings.sources).map(([k, name]) => {
            const state = states.data?.[k]
            const wait = Math.max(0, Math.ceil((state?.available ?? 0) - now))
            return (
              <div className="discovery-source" data-selected={form.sources.includes(k)} key={k}>
                <label className="source-check">
                  <input
                    type="checkbox"
                    disabled={!form.sources.includes(k) && (wait > 0 || state?.configured === false)}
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
                      {state?.setup ?? state?.error ??
                        (state?.checked
                          ? "Last request succeeded"
                          : state
                            ? "No requests recorded"
                            : "Status unavailable")}
                      {wait > 0 && ` · Available in ${Math.floor(wait / 60)}m ${wait % 60}s`}
                    </small>
                  </span>
                </label>
                {k === "jooble" && <div className="toolbar">
                  {state?.budget !== undefined && <small>{state.used ?? 0}/{state.budget} requests used · Resets at midnight UTC</small>}
                  <button type="button" disabled={!state?.configured || running || probe.isPending || wait > 0 || (state.used ?? 0) >= (state.budget ?? 0)}
                    onClick={() => probe.mutate()}>{probe.isPending ? "Testing…" : "Test Jooble connection"}</button>
                  {probe.data && <small role="status">{probe.data.ok ? "Jooble responded. No listings saved by this test." : probe.data.error}</small>}
                  {probe.error && <Failure error={probe.error} />}
                </div>}
                {wait > 0 && state?.configured !== false && !form.sources.includes(k) && (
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
          {terms.length * places.length * form.sources.length} possible query combinations. Jooble uses Moroccan locations and skips separate city requests when Morocco is selected.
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
  restricted_origin: "restricted original sources",
  insufficient_relevance: "without enough software relevance",
  accepted_limit: "over the accepted-match limit",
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
                {r.deferred ?? r.error ??
                  (r.seen === 0
                    ? "Source returned zero listings"
                    : `${r.seen} examined · ${r.added} new · ${r.existing} existing · ${r.filtered} filtered`)}
                {r.pages ? ` · ${r.pages} provider pages` : ""}
                {r.relevant !== undefined || r.potential !== undefined
                  ? ` · ${r.relevant ?? 0} relevant · ${r.potential ?? 0} potential · ${r.incomplete ?? 0} incomplete` : ""}
                {r.deferred_until && ` · Resumes after ${new Date(r.deferred_until * 1000).toLocaleString()}`}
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
      <p>Direct job search requires authorized access. Inbox can save a listing you review when its alert includes a direct link, title, employer and location.</p>
    </details>
  )
}

function plannedQueries(run: Run) {
  return run.planned ?? run.config.sources.length * (run.config.keywords?.length ?? 1) * (run.config.locations?.length ?? 1)
}

function completedQueries(run: Run) {
  return run.reports.filter(report => report.next_offset == null).length
}

function ListingStatus({ job }: { job: Listing }) {
  return <Badge tone={job.freshness === "unknown" || job.freshness === "stale" || job.availability === "closed" ? "warning" :
    job.state === "shortlisted" ? "success" : "neutral"}>{
      job.availability === "closed" || job.availability === "potentially_stale" ? availabilityLabels[job.availability] :
      job.state === "shortlisted" ? "Shortlisted" : job.state === "dismissed" ? "Dismissed" :
      job.relevance === "uncertain" ? "Needs information" : job.relevance === "irrelevant" ? "Irrelevant" :
      job.relevance === "not_internship" ? "Not an internship" : job.relevance === "transition" ? "Career transition" : job.relevance === "potential" ? "Related technical" : "Direct software"
  }</Badge>
}

function MatchBadge({ job }: { job: Listing }) {
  return <Badge tone={job.match_score == null ? "neutral" : "info"}>{
    job.match_score == null ? (job.analysis_state === "current" ? "Insufficient evidence" :
      job.analysis_state === "stale" ? "Needs refresh" : "Pending analysis") : job.match_score + "/100"
  }</Badge>
}

function ListingActions({ job, action, disabled }: { job: Listing; action: ReturnType<typeof useAction>; disabled: boolean }) {
  const decide = (state: string) => action.mutate({ path: "/jobs/" + job.id + "/state", body: { state } })
  return <div className="toolbar listing-actions">
    <button disabled={disabled || action.isPending} title="Analyze opportunity" onClick={() => action.mutate({ path: "/jobs/" + job.id + "/analyze", body: {} })}>Analyze</button>
    <details><summary title="Opportunity actions">More</summary><div className="toolbar">
      <button disabled={action.isPending} onClick={() => decide(job.state === "shortlisted" ? "discovered" : "shortlisted")}>{job.state === "shortlisted" ? "Unshortlist" : "Shortlist"}</button>
      <button disabled={action.isPending} onClick={() => decide(job.state === "dismissed" ? "discovered" : "dismissed")}>{job.state === "dismissed" ? "Restore" : "Dismiss"}</button>
      {job.url && <a className="button" href={job.url} target="_blank" rel="noopener noreferrer">Open listing <ArrowUpRight size={14} aria-hidden="true" /></a>}
    </div></details>
  </div>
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
  const [view, setView] = useState<"table" | "cards">("table")
  const [filters, setFilters] = useState({ q: "", location: "", state: "all", relevance: "useful", source: "", date_status: "all", completeness: "all", analysis_state: "all", sort: routeParams.get("sort") === "match_score" ? "match_score" : "priority" })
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
  if (!settings.data) return <Card className="panel"><Skeleton label="Loading discovery" /></Card>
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
      {active && <Card className="panel search-progress">
        <SectionHeader title="Discovery in progress" description={active.current ?? "Preparing provider queries"}
          action={<button disabled={cancel.isPending} onClick={() => cancel.mutate({ path: "/searches/" + active.id + "/cancel", body: {} })}>Cancel search</button>} />
        <progress aria-label="Discovery queries completed" max={plannedQueries(active)} value={completedQueries(active)} />
        <p>{completedQueries(active)} of {plannedQueries(active)} queries completed</p>
      </Card>}
      <Card className="panel">
        <SectionHeader title="Discovered internships" description={results.data ? `${results.data.total.toLocaleString()} results` : undefined} action={
          <div className="toolbar segmented" aria-label="Result layout">
            <button aria-pressed={view === "table"} onClick={() => setView("table")}><List size={16} aria-hidden="true" /> Table</button>
            <button aria-pressed={view === "cards"} onClick={() => setView("cards")}><Grid2X2 size={16} aria-hidden="true" /> Cards</button>
          </div>
        } />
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
              <option value="useful">Active direct and related</option>
              <option value="all">All saved opportunities</option>
              <option value="relevant">Relevant</option>
              <option value="potential">Related technical</option>
              <option value="transition">Career transition</option>
              <option value="uncertain">Needs more information</option>
              <option value="irrelevant">Irrelevant</option>
              <option value="not_internship">Not an internship</option>
            </select>
          </label>
          <label>Source<select value={filters.source} onChange={event => filter("source", event.target.value)}>
            <option value="">All sources</option>
            {Object.entries({ ...settings.data?.sources, "linkedin-manual": "LinkedIn · manual",
              "indeed-manual": "Indeed · manual", manual: "Manual import" }).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
          </select></label>
          <label>Publication<select value={filters.date_status} onChange={event => filter("date_status", event.target.value)}>
            <option value="all">Any publication date</option><option value="recent">Fresh</option>
            <option value="unknown">Unknown publication date</option><option value="stale">Potentially stale</option>
          </select></label>
          <label>Description<select value={filters.completeness} onChange={event => filter("completeness", event.target.value)}>
            <option value="all">Any completeness</option><option value="full">Full description</option>
            <option value="incomplete">Incomplete or excerpt</option>
          </select></label>
          <label>Analysis<select value={filters.analysis_state} onChange={event => filter("analysis_state", event.target.value)}>
            <option value="all">Any analysis state</option><option value="current">Current</option>
            <option value="stale">Needs refresh</option><option value="pending">Pending</option>
          </select></label>
          <label>
            Sort by
            <select value={filters.sort} onChange={(e) => filter("sort", e.target.value)}>
              {["priority", "match_score", "published", "company", "recent"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
        </div>
        {results.error ? <Failure error={results.error} /> : !results.data ? <Skeleton label="Loading search results" /> :
          !results.data.total ? <EmptyState icon={Compass} title="No internships match these filters" description="Broaden your filters or search another source." /> :
          view === "cards" ? <div className="discovery-results-grid">{results.data.items.map(job => <article className="result-card" key={job.id}>
            <CompanyMark name={job.company} />
            <h3><Link to={"/jobs/" + job.id}>{job.title}</Link></h3>
            <p>{[job.company, job.location].filter(Boolean).join(" · ")}</p>
            <small>{job.published ?? "Date unknown"} · {sourceName(job.source)}</small>
            <div className="toolbar"><ListingStatus job={job} /><MatchBadge job={job} /></div>
            <ListingActions job={job} action={cancel} disabled={batch.isPending} />
          </article>)}</div> : <div className="job-table discovery-table">
            <table>
              <colgroup>{[27, 12, 10, 12, 13, 12, 14].map((width, index) => <col key={index} style={{ width: width + "%" }} />)}</colgroup>
              <thead><tr>{["Opportunity", "Location", "Published", "Source", "Status", "Match", "Actions"].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
              <tbody>{results.data.items.map(job => <tr key={job.id}>
                <td data-label="Opportunity"><div className="table-opportunity"><CompanyMark name={job.company} /><div>
                  <Link to={"/jobs/" + job.id}>{job.title}</Link><small>{job.company}</small></div></div></td>
                <td data-label="Location">{job.location || "Unspecified"}</td>
                <td data-label="Published">{job.published ?? "Unknown"}<small>{availabilityLabels[job.availability ?? "unverified"]}</small></td>
                <td data-label="Source">{sourceName(job.source)}{job.last_seen && <small>Seen {new Date(job.last_seen).toLocaleDateString()}</small>}</td>
                <td data-label="Status"><ListingStatus job={job} /></td>
                <td data-label="Match"><MatchBadge job={job} /></td>
                <td data-label="Actions"><ListingActions job={job} action={cancel} disabled={batch.isPending} /></td>
              </tr>)}</tbody>
            </table>
          </div>}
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
      <Card className="panel">
        <SectionHeader title="Search history" />
        {active && historyPage > 1 && <button onClick={() => setHistory(1)}>View active search</button>}
        {runs.error && <Failure error={runs.error} />}
        {!runs.data?.length && <p>No searches recorded.</p>}
        {runs.data?.map((r) => (
          <details key={r.id} className="run-disclosure" open={r.status === "running" ? true : undefined}>
            <summary><DisclosureLabel><strong>{r.status}</strong> · {new Date(r.started).toLocaleString()} · {(r.config.locations ?? [r.config.location]).join(", ")}</DisclosureLabel></summary>
            <div className="run-details"><b>
              {(r.config.keywords ?? [r.config.keyword || "All keywords"]).join(", ")} ·{" "}
              {(r.config.locations ?? [r.config.location || "All locations"]).join(", ")}
            </b>
            <p>
              {new Date(r.started).toLocaleString()} · {r.status} · {r.reports.filter(report => report.next_offset == null).length}/
              {plannedQueries(r)} queries{r.current && " · " + r.current}
              {!!r.jooble_requests && ` · ${r.jooble_requests} Jooble requests`}
            </p>
            <RunSources run={r} />
            {["paused", "interrupted"].includes(r.status) &&
              <button disabled={cancel.isPending} onClick={() => cancel.mutate({ path: "/searches/" + r.id + "/resume", body: {} })}>
                Resume unfinished queries
              </button>}

            {["running", "paused", "interrupted"].includes(r.status) && (
              <button
                disabled={cancel.isPending}
                onClick={() => cancel.mutate({ path: "/searches/" + r.id + "/cancel", body: {} })}
              >
                Cancel search
              </button>
            )}
            </div></details>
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
    </div>
  )
}

export function Agent({ settings = false }: { settings?: boolean } = {}) {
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
    refetchInterval: settings ? 15000 : 5000,
    retry: false,
  })
  const a = query.data
  return (
    <Card className="panel profile">
      <SectionHeader title="Local inference" description="Ollama runs on this device" action={a && <Badge dot tone={a.connection === "Connected" ? "success" : "warning"}>{a.connection}</Badge>} />
      {query.error ? <Failure error={query.error} /> : a ? (
        <>
          <p>Selected model · <strong>{a.model}</strong></p>
          <p>Activity · {a.job ? "Analyzing opportunity " + a.job : a.busy ? "Processing" : "Idle"}</p>
          {a.error && <p role="alert">{a.error}</p>}
          {settings && <p>Use AI Agent to review model activity. If Ollama is unavailable, check the local Ollama service and installed model.</p>}
        </>
      ) : (
        <p>Checking Ollama…</p>
      )}
    </Card>
  )
}

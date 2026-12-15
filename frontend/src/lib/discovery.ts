import { profileRequest } from "./profile"

export type Filters = {
  keywords?: string[] | null
  locations?: string[] | null
  keyword: string
  location: string
  kind: string
  days: number
  months: number
  skill: string
  limit: number
  sources: string[]
}
export type Settings = {
  defaults: Filters
  previous: Filters | null
  keywords: string[]
  locations: string[]
  skills: string[]
  sources: Record<string, string>
}
export type Listing = {
  id: number
  title: string
  company: string
  location: string
  published: string | null
  url: string
  source: string
  state: string
  last_seen?: string | null
  availability_verified_at?: string | null
  availability_source?: string | null
  original_company?: string | null
  company_source?: string | null
  discovered_at?: string | null
  enriched_at?: string | null
  employer_url?: string | null
  requisition?: string | null
  duration_months?: number | null
  description_source?: string
  original_description?: string
  previous_analysis?: Analysis | null
  analysis_stale_reason?: string | null
  jooble_url?: string | null
  jooble_origin?: string | null
  jooble_updated?: string | null
  jooble_updated_local?: boolean
  duplicate_candidates?: { id: number; title: string; location: string; source: string;
    reason: string; status: "possible" | "confirmed" | "separate" }[]
  description_is_snippet?: boolean
  availability?: "closed" | "open" | "potentially_stale" | "unverified"
  freshness: "recent" | "stale" | "unknown"
  relevance: "relevant" | "potential" | "transition" | "irrelevant" | "uncertain" | "not_internship"
  match_score?: number | null
  analysis?: Analysis | null
  analysis_state?: "current" | "stale" | "pending"
  priority: number
  skills: string[]
  description?: string
}
export type Stats = {
  first_name?: string | null
  today?: number
  strong?: number
  review?: number
  activity?: { date: string; searches: number; added: number }[]
  sources?: { label: string; count: number }[]
  total: number; relevant: number; irrelevant: number; unanalyzed: number; stale: number; searches: number; recent: Listing[] }
export type Run = {
  id: number
  started: string
  status: string
  config: Filters
  current: string | null
  planned?: number
  jooble_requests?: number
  reports: {
    source: string
    keyword?: string
    location?: string
    distinct?: number
    seen: number
    added: number
    existing: number
    filtered: number
    rejections?: Record<string, number>
    error?: string
    deferred?: string
    deferred_until?: number
    relevant?: number
    potential?: number
    incomplete?: number
    pages?: number
    next_offset?: number
    limit_reason?: string
  }[]
}
export async function discover<T>(path: string, body?: unknown): Promise<T> {
  const options =
    body === undefined
      ? {}
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
  return (await profileRequest("/discovery" + path, options)).json()
}

export type Preset = { id: number; name: string; config: Filters }
export type SourceStatus = {
  available: number; checked: number | null; error: string | null
  configured?: boolean; setup?: string | null; used?: number; budget?: number; resets_at?: number
}

export type Analysis = {
  summary?: string[]
  responsibilities?: string[]
  required_skills?: string[]
  preferred_skills?: string[]
  required_gaps?: string[]
  preferred_gaps?: string[]
  workplace?: string
  geography?: string
  priority_label?: string
  method?: string
  coverage_counts?: { compared: number; extracted: number } | null
  work_technologies?: string[]
  required_competency_gaps?: string[]
  competency_fit?: {topic: string; scope: string; category: string; candidate?: string; job_excerpt: string}[]
  candidate_examples?: {name: string; section: string; scope: string; excerpt: string; topics: string[]}[]
  talking_points?: string[]
  score: number | null
  assessment_scope?: string
  role_score?: number | null
  role_evidence?: { topic: string; scope: string; candidate?: string; candidate_excerpt?: string; job_excerpt: string; points: number; note?: string }[]
  technical_groups?: { label: string; category: string; status: string; excerpt: string; matches: string[] }[]
  transferable?: string[]
  learning_points?: string[]
  conditions?: Record<string, string>
  recommendation?: string
  basis: string
  technical_score?: number | null
  evidence_coverage?: number | null
  unresolved_requirements?: string[]
  status: string
  eligibility: string
  matching: string[]
  missing: string[]
  requirements: string[]
  supporting?: Record<string, string>
  unknown: string[]
  concerns: string[]
  evidence: string[]
  projects: string[]
  experience: string[]
  apply: string[]
  skip: string[]
  adjustments: string[]
  highlights: string[]
}

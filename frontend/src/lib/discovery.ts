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
  priority: number
  skills: string[]
  description?: string
}
export type Stats = { total: number; relevant: number; searches: number; recent: Listing[] }
export type Run = {
  id: number
  started: string
  status: string
  config: Filters
  current: string | null
  reports: {
    source: string
    keyword?: string
    location?: string
    distinct?: number
    seen: number
    added: number
    existing: number
    filtered: number
    error?: string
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
export type SourceStatus = { available: number; checked: number | null; error: string | null }

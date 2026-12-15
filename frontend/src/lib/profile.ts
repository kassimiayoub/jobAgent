export type Section = {key:string; label:string; group:string; multiple:boolean; fields:Record<string,string>}
export type Fact = {section:string; value:string; fields:Record<string,string>}
export type ReviewStatus = "ready" | "equivalent" | "partial" | "duplicate" | "conflict" | "invalid" | "needs_review"
export type ProfileItem = Fact & {id:number; source:string; status?:ReviewStatus; matches?:number[]}
export type ProfileData = {
  revision:number; entries:ProfileItem[]; proposals:ProfileItem[]; completeness:number
  skill_groups?: {label: string; skills: {name: string; ids: number[]}[]}[]
  education_display?: Record<number, {title: string; institution?: string; location?: string; dates?: string}>
  missing:string[]; language_review?:number[]; pdfs:{id:number; label:string}[]
}
export class ProfileError extends Error {
  constructor(message:string, readonly status:number) { super(message) }
}
export async function profileRequest(path = "", options:RequestInit = {}) {
  const response = await fetch("/api/profile"+path,{
    ...options, cache:"no-store", signal:AbortSignal.timeout(45000),
    headers:{"X-JobAgent-Client":"dashboard", ...options.headers},
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    const message = typeof body.detail === "string" ? body.detail : body.detail?.[0]?.msg
    throw new ProfileError(message ?? "Request failed. Check the backend connection.",response.status)
  }
  return response
}
export async function loadProfile():Promise<{data:ProfileData,sections:Section[]}> {
  const [data,sections] = await Promise.all(["","/sections"].map(async path => (await profileRequest(path)).json()))
  return {data,sections}
}

export async function downloadProfileFile(path:string, filename:string) {
  const url = URL.createObjectURL(await (await profileRequest(path)).blob())
  const link = document.createElement("a")
  link.href = url
  link.download = filename
  link.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}

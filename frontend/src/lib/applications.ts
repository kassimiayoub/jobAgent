import { profileRequest } from "./profile"

export const stages = {
  shortlisted: "Shortlisted",
  preparing: "Preparing application",
  awaiting_approval: "Awaiting approval",
  approved: "Approved",
  applied: "Applied",
  response_received: "Response received",
  technical_test: "Technical test",
  interview_scheduled: "Interview scheduled",
  rejected: "Rejected",
  accepted: "Accepted",
  archived: "Archived",
}
export type Stage = keyof typeof stages
export type Answer = { question: string; answer: string }
export type Contents = {
  language: string
  name: string
  email: string
  phone: string
  letter: string
  message: string
  answers: Answer[]
}
export type Attachments = { cv_id: number | null; letter_id: number | null; email_id: number | null }
export type ApplicationRow = {
  id: number
  job_id: number
  url: string
  status: Stage
  created: string
  updated: string
  submitted: string | null
  responded: string | null
  title: string
  company: string
  location: string
  documents_ready: { cv: boolean; letter: boolean }
  match_score: number | null
}
export type ApplicationDetail = ApplicationRow &
  Attachments & {
    revision: number
    notes: string
    contents: Contents
    approval: string | null
    missing: string[]
    ready_for_review: boolean
    analysis_state: "current" | "missing" | "outdated"
    requirements_to_review: string[]
    warnings: string[]
    quality_blockers?: string[]
    transitions: Stage[]
    verified_answers: Answer[]
    documents: { id: number; kind: string; version: number; language: string; pdf_available: boolean; freshness: string; suggested: boolean }[]
    history: { id: number; created: string; status: Stage; action: string; detail: string }[]
  }
export type ApplicationStats = {
  applied: number
  responded: number
  response_rate: number | null
  awaiting: number
  interviews: number
}
export async function application<T>(path = "", body?: unknown): Promise<T> {
  return (
    await profileRequest(
      "/applications" + path,
      body === undefined
        ? {}
        : {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          },
    )
  ).json()
}

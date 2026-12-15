import { useEffect, useState } from "react"
import { useMutation, useQuery } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { Badge } from "@/components/ui/workspace"
import { profileRequest } from "@/lib/profile"

type Language = "fr" | "en"
type Status = "pending" | "approved" | "missing" | "stale"
type Item = {
  id: number
  title: string
  section: string
  source: string
  evidence: Record<string, string>
  other_wording: string
  suggestion: string
  status?: Status
  draft?: string | null
  approved?: string | null
}
type Review = { revision: number; items: Item[] }

const sections = { project: "Projects", experience: "Professional experience", education: "Education", summary: "Profile summary" }
const evidenceLabels: Record<string, string> = {
  responsibilities: "Verified responsibilities", details: "Verified background", features: "Project features",
  summary: "Verified summary", employer: "Employer", institution: "Institution", location: "Location",
  dates: "Dates", kind: "Project context", technologies: "Recorded technologies",
}
const statuses = { pending: "Pending review", approved: "Approved", missing: "Wording missing", stale: "Source changed" }

export function LocalizationReview({ initialLanguage = "fr", focusId, onSaved }: {
  initialLanguage?: Language
  focusId?: number
  onSaved: () => void
}) {
  const [language, setLanguage] = useState<Language>(initialLanguage)
  const [edits, setEdits] = useState<Record<number, string>>({})
  const [selected, select] = useState<number[]>([])
  const route = "/localization/" + language
  const review = useQuery({
    queryKey: ["profile", "localization", language],
    queryFn: async (): Promise<Review> => (await profileRequest(route)).json(),
    gcTime: 0,
    refetchOnWindowFocus: false,
  })
  useEffect(() => {
    if (focusId && review.data) document.getElementById("localization-" + focusId)?.scrollIntoView({ block: "nearest" })
  }, [focusId, review.data])
  const items = review.data?.items ?? []
  const text = (item: Item) => edits[item.id] ?? item.draft ?? ""
  const staged = items.filter(item => edits[item.id]?.trim())
  const ready = items.filter(item => selected.includes(item.id) && item.status !== "stale" && text(item).trim())
  const save = useMutation({
    mutationFn: async ({ mode, items: entries }: { mode: "draft" | "approve"; items: Item[] }) => {
      const drafts = mode === "draft"
      await profileRequest(drafts ? "/localization/drafts/batch" : route, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ revision: review.data?.revision, entries: entries.map(item => ({
          id: item.id, wording: text(item),
          ...(drafts ? { language } : item.approved ? { replace: true } : {}),
        })) }),
      })
      return { mode, ids: entries.map(item => item.id) }
    },
    onSuccess: ({ ids }) => {
      setEdits(previous => Object.fromEntries(Object.entries(previous).filter(([id]) => !ids.includes(Number(id)))))
      select(previous => previous.filter(id => !ids.includes(id)))
      onSaved()
      void review.refetch()
    },
  })
  function update(item: Item, value: string) {
    setEdits({ ...edits, [item.id]: value })
    select(value.trim() && !selected.includes(item.id) ? [...selected, item.id] : selected)
  }
  function submit(mode: "draft" | "approve", entries: Item[]) {
    if (mode === "approve" && entries.some(item => item.approved) &&
        !window.confirm("Replace the existing approved wording for the selected entries?")) return
    save.mutate({ mode, items: entries })
  }
  return <Card className="panel" id="localization">
    <h2>Localized wording review</h2>
    <p>Compare each draft with the original evidence. Keep personal contributions, team features and AI-assisted work clearly attributed.</p>
    <label>Review language<select value={language} disabled={save.isPending} onChange={event => {
      if (Object.keys(edits).length && !window.confirm("Discard unsaved wording edits? Saved drafts are kept.")) return
      setLanguage(event.target.value as Language)
      setEdits({})
      select([])
      save.reset()
    }}><option value="fr">French</option><option value="en">English</option></select></label>
    {review.isPending && <p>Loading wording to review…</p>}
    {review.data && <p role="status">{items.filter(item => item.status === "pending").length} pending review · {items.filter(item => item.approved).length} approved · {items.filter(item => item.status === "missing").length} missing · {items.filter(item => item.status === "stale").length} source changes</p>}
    {Object.entries(sections).map(([key, label]) => {
      const group = items.filter(item => item.section === key)
      return !!group.length && <details key={key} className="wording-group" open={key === "project" || group.some(item => item.id === focusId)}>
        <summary>{label} ({group.length})</summary>
        {group.map(item => <details key={item.id} id={"localization-" + item.id} open={item.id === focusId || undefined} className="wording-item">
          <summary>{item.evidence.employer ? `${item.evidence.employer} · ${item.title}` : item.title}
            {" "}<Badge tone={item.status === "stale" || item.status === "missing" ? "warning" : "neutral"}>{statuses[item.status ?? "missing"]}</Badge>
          </summary>
          <small>Source · {item.source}</small>
          <dl>{Object.entries(item.evidence).map(([field, value]) => <div key={field}>
            <dt>{evidenceLabels[field] ?? field}</dt><dd>{value}</dd>
          </div>)}</dl>
          {item.other_wording && <p>Approved in the other language · {item.other_wording}</p>}
          {item.approved && <div><strong>Approved wording</strong><p>{item.approved}</p>
            {!text(item) && <button type="button" disabled={save.isPending} onClick={() => update(item, item.approved ?? "")}>Draft a replacement</button>}
          </div>}
          {!item.draft && item.suggestion && <div><p>Suggested wording for review</p><p>{item.suggestion}</p>
            <button type="button" disabled={save.isPending} onClick={() => update(item, item.suggestion)}>Use suggestion in editor</button></div>}
          {item.status === "stale" && <p>Compare the draft with the updated evidence and save it again before approving.</p>}
          <label>{item.draft ? "Draft wording for" : "Reviewed wording for"} {item.title}
            <textarea rows={4} value={text(item)} maxLength={4000} disabled={save.isPending}
              onChange={event => update(item, event.target.value)} />
          </label>
          <div className="toolbar">
            <label className="wording-select"><input type="checkbox" checked={selected.includes(item.id)} disabled={!text(item).trim() || item.status === "stale" || save.isPending}
              onChange={event => select(event.target.checked ? [...selected, item.id] : selected.filter(id => id !== item.id))} /> Include in approval</label>
            <button disabled={!text(item).trim() || item.status === "stale" || save.isPending} onClick={() => submit("approve", [item])}>Approve this wording</button>
            <button disabled={!text(item).trim() || save.isPending || (item.status !== "stale" && !edits[item.id])}
              onClick={() => submit("draft", [item])}>Save as draft</button>
          </div>
        </details>)}
      </details>
    })}
    <div className="toolbar">
      <button disabled={!staged.length || staged.length > 50 || save.isPending} onClick={() => submit("draft", staged)}>Save draft edits ({staged.length})</button>
      <button className="primary" disabled={!ready.length || ready.length > 50 || save.isPending} onClick={() => submit("approve", ready)}>Confirm and save reviewed wording ({ready.length})</button>
    </div>
    {!!save.data && <p role="status">{save.data.ids.length} entries {save.data.mode === "draft" ? "saved as drafts" : "approved"}.</p>}
    {(review.error || save.error) && <p role="alert">{(review.error ?? save.error)?.message}</p>}
  </Card>
}

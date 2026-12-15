import { useState } from "react"
import { useMutation, useQuery } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { profileRequest } from "@/lib/profile"

type Language = "fr" | "en"
type Item = {
  id: number
  title: string
  section: string
  source: string
  evidence: Record<string, string>
  other_wording: string
  suggestion: string
}
type Review = { revision: number; items: Item[] }

const sections = { project: "Projects", experience: "Professional experience", education: "Education", summary: "Profile summary" }
const evidenceLabels: Record<string, string> = {
  responsibilities: "Verified responsibilities",
  details: "Verified background",
  features: "Project features",
  summary: "Verified summary",
}

export function LocalizationReview({ onSaved }: { onSaved: () => void }) {
  const [language, setLanguage] = useState<Language>("fr")
  const [edits, setEdits] = useState<Record<number, string>>({})
  const route = "/localization/" + language
  const review = useQuery({
    queryKey: ["profile", "localization", language],
    queryFn: async (): Promise<Review> => (await profileRequest(route)).json(),
    gcTime: 0,
  })
  const save = useMutation({
    mutationFn: async () => {
      const entries = review.data?.items.flatMap(({ id }) => edits[id]?.trim() ? [{ id, wording: edits[id] }] : [])
      await profileRequest(route, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ revision: review.data?.revision, entries }) })
      return entries?.length ?? 0
    },
    onSuccess: () => { setEdits({}); onSaved(); void review.refetch() },
  })
  const selected = review.data?.items.filter(item => edits[item.id]?.trim()).length ?? 0
  return <Card className="panel" id="localization">
    <h2>Localized wording review</h2>
    <p>Compare each draft to its verified source. Keep official names and distinguish your work from team features, coursework and AI-assisted work.</p>
    <label>Review language<select value={language} disabled={save.isPending} onChange={event => {
      if (selected && !window.confirm("Discard wording you have not saved?")) return
      setLanguage(event.target.value as Language)
      setEdits({})
      save.reset()
    }}><option value="fr">French</option><option value="en">English</option></select></label>
    {review.isPending && <p>Loading wording to review…</p>}
    {review.data?.items.length === 0 && <p>All descriptions for this language have reviewed wording.</p>}
    {Object.entries(sections).map(([key, label]) => {
      const items = review.data?.items.filter(item => item.section === key)
      return !!items?.length && <details key={key} className="wording-group" open={key === "project"}>
        <summary>{label} ({items.length})</summary>
        {items.map(item => <details key={item.id} className="wording-item">
          <summary>{item.title}</summary>
          <small>Source · {item.source}</small>
          <dl>{Object.entries(item.evidence).map(([field, text]) => <div key={field}>
            <dt>{evidenceLabels[field]}</dt><dd>{text}</dd>
          </div>)}</dl>
          {item.other_wording && <p>Other language · {item.other_wording}</p>}
          {item.suggestion && <div><p>Suggested wording for review</p><p>{item.suggestion}</p>
            <button type="button" disabled={save.isPending} onClick={() => setEdits({ ...edits, [item.id]: item.suggestion })}>Use suggestion in editor</button></div>}
          <label>Reviewed wording for {item.title}
            <textarea rows={4} value={edits[item.id] ?? ""} maxLength={4000} disabled={save.isPending}
              onChange={event => setEdits({ ...edits, [item.id]: event.target.value })} />
          </label>
        </details>)}
      </details>
    })}
    <button className="primary" disabled={!selected || selected > 50 || save.isPending} onClick={() => save.mutate()}>Confirm and save reviewed wording ({selected})</button>
    {selected > 50 && <p>Save up to 50 entries per batch.</p>}
    {!!save.data && <p role="status">{save.data} entries saved.</p>}
    {(review.error || save.error) && <p role="alert">{(review.error ?? save.error)?.message}</p>}
  </Card>
}

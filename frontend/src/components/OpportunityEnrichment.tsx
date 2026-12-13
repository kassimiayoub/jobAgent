import { useState, type FormEvent } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { SectionHeader } from "@/components/ui/workspace"
import { discover, type Listing } from "@/lib/discovery"

export function OpportunityEnrichment({ job }: { job: Listing }) {
  const [open, setOpen] = useState(false)
  const cache = useQueryClient()
  const refresh = () => cache.invalidateQueries({ queryKey: ["discovery"] })
  const save = useMutation({
    mutationFn: (body: object) => discover("/jobs/" + job.id + "/enrich", body),
    onSuccess: () => { void refresh(); setOpen(false) },
  })
  const analyze = useMutation({
    mutationFn: () => discover("/jobs/" + job.id + "/analyze", {}),
    onSettled: refresh,
  })
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const value = (key: string) => String(data.get(key) ?? "").trim()
    const description = value("description")
    save.mutate({
      title: value("title"), company: value("company") || null, location: value("location") || null,
      employer_url: value("employer_url") || null, requisition: value("requisition") || null,
      published: value("published") || null, duration_months: value("duration_months") ? Number(value("duration_months")) : null,
      ...(description ? { description } : {}),
    })
  }
  return <Card className="panel" id="job-enrichment">
    <SectionHeader title="Employer information" action={<button type="button" aria-expanded={open}
      onClick={() => setOpen(!open)}>{open ? "Close editor" : "Enrich opportunity"}</button>} />
    {open && <form onSubmit={submit}>
      <p>Open the employer’s posting and add the details you confirmed. Saving updates this opportunity and keeps the original provider text.</p>
      <div className="discovery-fields">
        <label>Official employer URL<input name="employer_url" type="url" maxLength={2048} defaultValue={job.employer_url ?? ""} /></label>
        <label>Employer requisition ID<input name="requisition" maxLength={40} defaultValue={job.requisition ?? ""} /></label>
        <label>Job title<input name="title" required maxLength={300} defaultValue={job.title} /></label>
        <label>Employer<input name="company" maxLength={200} defaultValue={job.company} /></label>
        <label>Location<input name="location" maxLength={200} defaultValue={job.location} /></label>
        <label>Confirmed publication date<input name="published" type="date" defaultValue={job.published ?? ""} /></label>
        <label>Duration (months)<input name="duration_months" type="number" min={1} max={36} defaultValue={job.duration_months ?? ""} /></label>
      </div>
      <label>Full employer description<textarea name="description" rows={8} maxLength={30000}
        defaultValue={job.description_source === "owner" ? job.description : ""} /></label>
      <button className="primary" disabled={save.isPending}>{save.isPending ? "Saving…" : "Save employer information"}</button>
    </form>}
    {save.isSuccess && <div className="toolbar"><p role="status">Employer information saved.</p>
      <button type="button" disabled={analyze.isPending} onClick={() => analyze.mutate()}>{analyze.isPending ? "Analyzing…" : "Reanalyze opportunity"}</button></div>}
    {(save.error || analyze.error) && <p role="alert">{(save.error ?? analyze.error)?.message}</p>}
  </Card>
}

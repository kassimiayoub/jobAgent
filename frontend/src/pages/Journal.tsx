import { useState } from "react"
import { useInfiniteQuery } from "@tanstack/react-query"
import { Activity } from "lucide-react"
import { read, type Entry } from "@/lib/workspace"
import { Card } from "@/components/ui/card"
import { Badge, DisclosureLabel, EmptyState, SectionHeader, Skeleton } from "@/components/ui/workspace"

function severity(entry: Entry) {
  if (/\b(?:error|failed|unavailable|failure)\b/i.test(entry.message)) return "Error"
  if (/\b(?:cancell?ed|paused|rate limit|retry|interrupted)\b/i.test(entry.message)) return "Warning"
  return "Information"
}

export function Journal() {
  const [level, setLevel] = useState("All levels")
  const [text, setText] = useState("")
  const query = useInfiniteQuery({
    queryKey:["activity","history"], initialPageParam:0,
    queryFn:({pageParam}) => read<Entry[]>("activity?limit=20" + (pageParam ? "&before="+pageParam : "")),
    getNextPageParam:(rows) => rows.length === 20 ? rows.at(-1)?.id : undefined,
  })
  const entries = query.data?.pages.flat() ?? []
  const filtered = entries.filter(entry => (level === "All levels" || severity(entry) === level)
    && entry.message.toLowerCase().includes(text.trim().toLowerCase()))
  return <Card className="panel profile">
    <SectionHeader title="Workspace journal" description="Filter events loaded from the local workspace." />
    <div className="journal-filter">
      <label>Search events<input placeholder="Search activity…" value={text} onChange={event => setText(event.target.value)} /></label>
      <label>Severity<select value={level} onChange={event => setLevel(event.target.value)}>
        {["All levels", "Information", "Warning", "Error"].map(item => <option key={item}>{item}</option>)}
      </select></label>
    </div>
    {query.isError ? <p role="alert">Could not load workspace activity.</p> : query.isPending ? <Skeleton label="Loading activity" /> :
      filtered.length ? <div className="journal-events">{filtered.map(entry => {
        const kind = severity(entry)
        return <details key={entry.id} className="run-disclosure">
          <summary><DisclosureLabel><Badge tone={kind === "Error" ? "danger" : kind === "Warning" ? "warning" : "info"}>{kind}</Badge>
            <strong>{entry.message}</strong><time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString()}</time>
          </DisclosureLabel></summary>
          <div className="run-details"><p>Event #{entry.id} · {entry.created_at}</p></div>
        </details>
      })}</div> : <EmptyState icon={Activity} title="No matching events" description="Change the filters or load older activity." />}
    {query.hasNextPage && <button disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Load older events</button>}
  </Card>
}

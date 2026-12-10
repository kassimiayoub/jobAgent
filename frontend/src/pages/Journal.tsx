import { useInfiniteQuery } from "@tanstack/react-query"
import { read, type Entry } from "@/lib/workspace"
import { Card } from "@/components/ui/card"
import { EventList } from "./Dashboard"
export function Journal() {
  const query = useInfiniteQuery({
    queryKey:["activity","history"], initialPageParam:0,
    queryFn:({pageParam}) => read<Entry[]>("activity?limit=20" + (pageParam ? "&before="+pageParam : "")),
    getNextPageParam:(rows) => rows.length === 20 ? rows.at(-1)?.id : undefined,
  })
  return <Card className="panel">{query.isError && <p role="alert">Could not load workspace activity.</p>}
    {query.isPending ? <p>Loading activity…</p> : <EventList entries={query.data?.pages.flat() ?? []}/>}
    {query.hasNextPage && <button disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Load older events</button>}
  </Card>
}

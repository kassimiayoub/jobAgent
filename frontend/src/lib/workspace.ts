import { useEffect } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"

export type Entry = { id: number, message: string, created_at: string }
export type Health = { status: "ready", database: "connected", revision: string }

export async function read<T>(path: string): Promise<T> {
  const response = await fetch("/api/" + path, {signal: AbortSignal.timeout(5000)})
  if (!response.ok) throw new Error("Workspace service unavailable")
  return response.json()
}

export function useWorkspace() {
  const client = useQueryClient()
  const health = useQuery({queryKey:["health"], queryFn:() => read<Health>("health"), refetchInterval:15000, retry:1})
  const journal = useQuery({queryKey:["activity","recent"], queryFn:() => read<Entry[]>("activity?limit=4"), refetchInterval:60000})
  useEffect(() => {
    let closed = false
    let timer: ReturnType<typeof setTimeout>
    let socket: WebSocket
    function connect() {
      const protocol = location.protocol === "https:" ? "wss:" : "ws:"
      socket = new WebSocket(protocol + "//" + location.host + "/api/events")
      socket.onmessage = (event) => {
        if (JSON.parse(event.data).type === "activity") {
          void client.invalidateQueries({queryKey:["activity"]})
          void client.invalidateQueries({queryKey:["discovery"]})
          void client.invalidateQueries({queryKey:["health"]})
        }
      }
      socket.onclose = () => { if (!closed) timer = setTimeout(connect, 10000) }
    }
    connect()
    return () => { closed = true; clearTimeout(timer); socket.close() }
  }, [client])
  return {health, journal}
}

import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Card } from "@/components/ui/card"
import { profileRequest, ProfileError } from "@/lib/profile"

type Status = {
  token_configured: boolean
  connected: boolean
  chat_id: number | null
  enabled: boolean
  minimum_score: number
  notifications: string[]
  categories: Record<string, string>
  error: string | null
  deliveries: Record<string, number>
}

async function telegram<T>(path: string, body?: unknown): Promise<T> {
  const response = await profileRequest("/telegram" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  })
  return response.json()
}

function Failure({ error }: { error: Error }) {
  return <p role="alert">{error instanceof ProfileError && error.status === 401
    ? <Link to="/profile">Unlock My profile</Link> : error.message}</p>
}

function Preferences({ status }: { status: Status }) {
  const [chat, setChat] = useState(status.chat_id?.toString() ?? "")
  const [enabled, enable] = useState(status.enabled)
  const [score, setScore] = useState(status.minimum_score)
  const [selected, select] = useState(status.notifications)
  const cache = useQueryClient()
  const save = useMutation({
    mutationFn: () => telegram("/settings", {
      chat_id: Number(chat), enabled, minimum_score: score, notifications: selected,
    }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["telegram"] }),
  })
  const test = useMutation({
    mutationFn: () => telegram<{ state: string; error?: string }>("/test", {}),
    onSettled: () => cache.invalidateQueries({ queryKey: ["telegram"] }),
  })
  const draftChanged = status.chat_id?.toString() !== chat || status.enabled !== enabled ||
    status.minimum_score !== score || status.notifications.join() !== selected.join()
  return <>
    <p>{status.connected ? "Bot API reached" : status.enabled ? "Waiting for the bot connection" : "Polling disabled"}</p>
    <p>{status.token_configured ? "Private bot token file found." :
      <>Place the token in the private workspace file <code>telegram/token</code> with permissions 0600.</>}</p>
    <form onSubmit={(event) => {
      event.preventDefault()
      if (enabled && (!status.enabled || status.chat_id?.toString() !== chat) &&
          !window.confirm("Enable Telegram commands and selected notifications for this personal chat?")) return
      save.mutate()
    }}>
      <div className="discovery-fields">
        <label>Authorized personal chat ID<input required inputMode="numeric" pattern="[0-9]+" maxLength={16} value={chat}
          onChange={(e) => setChat(e.target.value)} /></label>
        <label>High-match threshold<input type="number" required min={1} max={100} value={score} onChange={(e) => setScore(Number(e.target.value))} /></label>
      </div>
      <label><input type="checkbox" checked={enabled} onChange={(e) => enable(e.target.checked)} /> Enable Telegram polling and notifications</label>
      <fieldset>
        <legend>Notifications</legend>
        {Object.entries(status.categories).map(([key, label]) => <label key={key}>
          <input type="checkbox" checked={selected.includes(key)} onChange={(e) => select(e.target.checked
            ? [...selected, key] : selected.filter((item) => item !== key))} /> {label}
        </label>)}
      </fieldset>
      <div className="profile-actions">
        <button disabled={save.isPending || !chat || (enabled && !status.token_configured)}>Save Telegram settings</button>
        <button type="button" disabled={test.isPending || draftChanged || !status.chat_id || !status.token_configured}
          onClick={() => { if (window.confirm("Send a test notification to the configured personal chat?")) test.mutate() }}>
          Send test notification
        </button>
      </div>
    </form>
    {save.isSuccess && <p>Telegram settings saved.</p>}
    {save.error && <Failure error={save.error} />}
    {test.error && <Failure error={test.error} />}
    {test.data?.state === "sent" && <p>Test notification delivered.</p>}
    {test.data && test.data.state !== "sent" && <p role="alert">{test.data.error || "Test delivery " + test.data.state}</p>}
    {status.error && <p role="alert">{status.error}</p>}
    {Object.entries(status.deliveries).some(([, count]) => count > 0) && <p>
      {Object.entries(status.deliveries).map(([state, count]) => count + " " + state).join(" · ")}
    </p>}
  </>
}

export function TelegramSettingsCard() {
  const status = useQuery({
    queryKey: ["telegram", "status"], queryFn: () => telegram<Status>("/status"), retry: false, refetchInterval: 15000,
  })
  return <Card className="panel profile">
    <h2>Telegram bot</h2>
    {status.error && <Failure error={status.error} />}
    {status.data && <Preferences status={status.data} />}
  </Card>
}

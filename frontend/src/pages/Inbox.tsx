import { useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { Badge, SectionHeader, Skeleton } from "@/components/ui/workspace"
import { profileRequest, ProfileError } from "@/lib/profile"
import { application, type ApplicationRow } from "@/lib/applications"

type Status = {
  configured: boolean
  account: string | null
  pending: boolean
  error: string | null
  sync_error: string | null
  more: boolean
}
type Mail = {
  id: number
  category: string
  suggested_broadcast_category?: string | null
  native_listing?: { title: string; company: string; location: string } | null
  confirmed: boolean
  application_id: number | null
  sender: string
  subject: string
  excerpt: string
  received: number
  facts: Record<string, string | string[] | Record<string, unknown> | boolean>
}
type Content = {
  application_id: number | null
  message_id: number | null
  recipients: string[]
  subject: string
  body: string
  attachments: number[]
}
type Doc = { id: number; kind: string; version: number; language: string; pdf_available?: boolean }
type DraftRef = { id: number; revision: number }
type Saved = DraftRef & { content: Content; state: string; subject: string }
type Preview = DraftRef & {
  digest: string
  preview: {
    account: string
    content: Content
    files: { id: number; filename: string; sha256: string }[]
  }
}
const categories = [
  "confirmation",
  "job_alert",
  "alert_confirmation",
  "newsletter",
  "promotion",
  "response",
  "interview",
  "technical_test",
  "documents",
  "rejection",
  "offer",
  "uncertain",
  "unrelated",
]

const categoryLabels: Record<string, string> = {
  job_alert: "Job alerts", alert_confirmation: "Alert confirmations", interview: "Interviews", newsletter: "Career newsletters", promotion: "Promotions",
  response: "Recruiter responses", technical_test: "Technical tests", confirmation: "Application confirmations",
}
const categoryName = (category: string) => categoryLabels[category] ?? category.replaceAll("_", " ")

async function gmail<T>(path: string, body?: unknown): Promise<T> {
  return (
    await profileRequest(
      "/gmail" + path,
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
function ErrorLine({ error }: { error: Error }) {
  return (
    <p role="alert">
      {error instanceof ProfileError && error.status === 401 ? (
        <Link to="/profile">Unlock My profile</Link>
      ) : (
        error.message
      )}
    </p>
  )
}
function useStatus() {
  return useQuery({
    queryKey: ["gmail", "status"],
    queryFn: () => gmail<Status>("/status"),
    retry: false,
    refetchInterval: (q) => (q.state.data?.pending ? 2000 : 15000),
  })
}
export function GmailSettings() {
  const status = useStatus()
  const cache = useQueryClient()
  const action = useMutation({
    mutationFn: async (path: string) => {
      const r = await gmail<{ url?: string }>(path, {})
      if (!r.url) {
        cache.removeQueries({ queryKey: ["gmail"] })
      }
      await cache.invalidateQueries({ queryKey: ["gmail"] })
      return r.url
    },
  })
  return (
    <Card className="panel profile">
      <h2>Gmail connection</h2>
      {status.error ? (
        <ErrorLine error={status.error} />
      ) : !status.data ? (
        <p>Checking configuration…</p>
      ) : (
        <>
          <p>
            {status.data.account ?? "Disconnected"} ·{" "}
            Read-only access
          </p>
          {!status.data.configured && (
            <p>
              Place the Desktop OAuth client JSON in the private workspace file{" "}
              <code>gmail/client.json</code> with permissions 0600. Setup instructions are in README.md.
            </p>
          )}
          {status.data.pending && action.data && (
            <p><a href={action.data} target="_blank" rel="noreferrer">Continue to Google authorization ↗</a></p>
          )}
          <div className="profile-actions">
            <button
              disabled={!status.data.configured || action.isPending}
              onClick={() => action.mutate("/connect?permission=read")}
            >
              Connect read access
            </button>
            <button
              disabled={(!status.data.account && !status.data.pending) || action.isPending}
              onClick={() => {
                if (window.confirm("Disconnect Gmail on this computer?")) action.mutate("/disconnect")
              }}
            >
              Disconnect
            </button>
          </div>
          {status.data.error && <p role="alert">{status.data.error}</p>}
        </>
      )}
      {action.error && <ErrorLine error={action.error} />}
    </Card>
  )
}

function Apps({ value, change }: { value: number | null; change: (n: number | null) => void }) {
  const [q, search] = useState("")
  const apps = useQuery({
    queryKey: ["applications", "gmail-options", q],
    queryFn: () => application<{ items: ApplicationRow[] }>("?q=" + encodeURIComponent(q)),
  })
  return (
    <div className="discovery-fields">
      <label>
        Find application
        <input maxLength={120} value={q} onChange={(e) => search(e.target.value)} />
      </label>
      <label>
        Application
        <select value={value ?? ""} onChange={(e) => change(Number(e.target.value) || null)}>
          <option value="">Unassigned</option>
          {value && !apps.data?.items.some((a) => a.id === value) && (
            <option value={value}>Application #{value}</option>
          )}
          {apps.data?.items.map((a) => (
            <option key={a.id} value={a.id}>
              {a.company} · {a.title}
            </option>
          ))}
        </select>
      </label>
    </div>
  )
}
function Details({ mail, onReply }: { mail: Mail; onReply: (m: Mail, reply?: string) => void }) {
  const cache = useQueryClient()
  const imported = useMutation({ mutationFn: () => gmail<{ id: number }>("/messages/" + mail.id + "/import-listing", {}) })
  const [category, choose] = useState(mail.category),
    [app, associate] = useState(mail.application_id)
  const review = useMutation({
    mutationFn: () => gmail("/messages/" + mail.id + "/review", { category, application_id: app }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["gmail"] }),
  })
  const correctBroadcast = useMutation({
    mutationFn: () => gmail<{ category: string }>("/messages/" + mail.id + "/apply-broadcast-category", {}),
    onSuccess: (data) => {
      choose(data.category)
      associate(null)
      return cache.invalidateQueries({ queryKey: ["gmail"] })
    },
  })
  const suggest = useMutation({
    mutationFn: () =>
      gmail<{ kind: string; suggestion: string; source: string }>(
        "/messages/" + mail.id + "/suggest",
        {},
      ),
    onSuccess: (r) => {
      if (r.kind === "category") choose(r.suggestion)
      else onReply(mail, r.suggestion)
    },
  })
  return (
    <Card className="panel">
      <h2>{mail.subject}</h2>
      <p>
        {mail.sender} · {new Date(mail.received).toLocaleString()}
      </p>
      <p>{mail.excerpt}</p>
      {mail.suggested_broadcast_category && <p>
        Suggested correction · {mail.suggested_broadcast_category.replaceAll("_", " ")}{" "}
        <button disabled={correctBroadcast.isPending} onClick={() => correctBroadcast.mutate()}>Apply classification correction</button>
      </p>}
      {correctBroadcast.error && <ErrorLine error={correctBroadcast.error} />}
      {mail.category === "alert_confirmation" && <p>This message confirms an alert subscription. Listings arrive in separate messages.</p>}
      {mail.category === "job_alert" && !mail.suggested_broadcast_category && (
        <div className="toolbar">
          {mail.native_listing ? <>
            <button disabled={imported.isPending} onClick={() => imported.mutate()}>Save {mail.native_listing.title} at {mail.native_listing.company}</button>
            {imported.data && <Link to={"/jobs/" + imported.data.id}>Review saved listing</Link>}
            {imported.error && <ErrorLine error={imported.error} />}
          </> : <Link className="button" to="/discovery?import=alert">Import a job from this alert</Link>}
        </div>
      )}
      {Object.entries(mail.facts)
        .filter(([k, v]) => k !== "reference" && (typeof v === "string" || Array.isArray(v)) && v.length > 0)
        .map(([k, v]) => (
          <p key={k}>
            <b>{k.replaceAll("_", " ")} </b>
            {Array.isArray(v) ? v.join(", ") : typeof v === "string" ? v : ""}
          </p>
        ))}
      <label>
        Classification
        <select value={category} onChange={(e) => choose(e.target.value)}>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      <Apps value={app} change={associate} />
      <div className="profile-actions">
        <button onClick={() => review.mutate()} disabled={review.isPending}>
          Confirm classification and association
        </button>
        {!mail.suggested_broadcast_category && !["job_alert", "alert_confirmation", "newsletter", "promotion"].includes(mail.category) && <button disabled={suggest.isPending} onClick={() => suggest.mutate()}>
          Suggest with local model
        </button>}
        {!mail.suggested_broadcast_category && !["job_alert", "alert_confirmation", "newsletter", "promotion"].includes(mail.category) && <button onClick={() => onReply(mail)}>Prepare reply</button>}
        {mail.application_id && (
          <Link to={"/applications/" + mail.application_id}>Review application status</Link>
        )}
      </div>
      {suggest.data && (
        <p>
          {suggest.data.source} suggestion · {suggest.data.suggestion}
        </p>
      )}
      {review.isSuccess && <p>Review saved</p>}
      {suggest.error && <ErrorLine error={suggest.error} />}
      {review.error && <ErrorLine error={review.error} />}
    </Card>
  )
}
function Composer({
  initial,
  saved,
  docs,
  close,
}: {
  initial: Content
  saved?: DraftRef
  docs: Doc[]
  close: () => void
}) {
  const cache = useQueryClient()
  const [draft, setDraft] = useState(saved)
  const [content, edit] = useState(initial),
    [addresses, setAddresses] = useState(initial.recipients.join(", "))
  const [preview, setPreview] = useState<Preview>()
  async function verify() {
    if (!preview) throw new Error("Save the current email version first.")
    return gmail<Preview>(`/drafts/${preview.id}/verify?revision=${preview.revision}`)
  }
  const download = useMutation({ mutationFn: async (file: { id: number; filename: string; sha256: string }) => {
    const checked = await verify()
    if (!checked.preview.files.some(current => current.id === file.id && current.sha256 === file.sha256)) throw new Error("The saved attachment changed.")
    const response = await profileRequest(`/documents/${file.id}/file?download=true${file.filename.endsWith(".pdf") ? "&format=pdf" : ""}`)
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement("a")
    link.href = url
    link.download = file.filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } })
  const clipboard = useMutation({ mutationFn: async () => {
    const { preview: { content: verified } } = await verify()
    await navigator.clipboard.writeText(verified.subject + "\n\n" + verified.body)
  } })
  const action = useMutation({
    mutationFn: async () => {
      const result = await gmail<Preview>(draft ? `/drafts/${draft.id}/edit?revision=${draft.revision}` : "/drafts", {
        ...content, recipients: addresses.split(",").map((s) => s.trim()).filter(Boolean),
      })
      setPreview(result)
      setDraft(result)
    },
    onSettled: () => cache.invalidateQueries({ queryKey: ["gmail", "outbox"] }),
  })
  return (
    <Card className="panel">
      <h2>{preview ? "Review exact email" : "Edit email draft"}</h2>
      <fieldset disabled={!!preview || action.isPending}>
        <label>
          Recipients (comma separated)
          <input value={addresses} onChange={(e) => setAddresses(e.target.value)} />
        </label>
        <label>
          Subject
          <input
            maxLength={300}
            value={content.subject}
            onChange={(e) => edit({ ...content, subject: e.target.value })}
          />
        </label>
        <label>
          Message
          <textarea
            rows={9}
            maxLength={16000}
            value={content.body}
            onChange={(e) => edit({ ...content, body: e.target.value })}
          />
        </label>
        {docs.map((d) => (
          <label key={d.id}>
            <input
              type="checkbox"
              checked={content.attachments.includes(d.id)}
              onChange={(e) =>
                edit({
                  ...content,
                  attachments: e.target.checked
                    ? [...content.attachments.filter((id) => docs.find((doc) => doc.id === id)?.kind !== d.kind), d.id]
                    : content.attachments.filter((id) => id !== d.id),
                })
              }
            />
            {d.kind} · {d.language} · v{d.version}{d.pdf_available ? " · PDF" : ""}
          </label>
        ))}
      </fieldset>
      {preview && (
        <p>
          From {preview.preview.account} · To {preview.preview.content.recipients.join(", ")} ·
          Attachments {preview.preview.files.map((f) => f.filename).join(", ") || "none"}
        </p>
      )}
      <div className="profile-actions">
        {!preview ? (
          <button disabled={action.isPending} onClick={() => action.mutate()}>
            Save draft and preview
          </button>
        ) : (
          <>
            <button
              onClick={() => {
                setPreview(undefined)
              }}
            >
              Edit new version
            </button>
            <button onClick={() => clipboard.mutate()}>Copy subject and message</button>
            {preview.preview.files.map((file) => <button key={file.id} onClick={() =>
              download.mutate(file)}>Download {file.filename}</button>)}
          </>
        )}
        <button onClick={close}>Close draft</button>
      </div>
      {clipboard.isSuccess && <p>Copied for manual sending.</p>}
      {clipboard.error && <ErrorLine error={clipboard.error} />}
      {download.error && <ErrorLine error={download.error} />}
      {action.error && <ErrorLine error={action.error} />}
    </Card>
  )
}
function EmailVersions({ id }: { id: number }) {
  const [opened, setOpened] = useState(false)
  const [before, setBefore] = useState<number>()
  const history = useQuery({
    queryKey: ["gmail", "outbox", "versions", id, before],
    queryFn: () => gmail<{ revision: number; content: Content }[]>(
      `/drafts/${id}/versions${before ? "?before=" + before : ""}`),
    enabled: opened,
  })
  return <details onToggle={event => setOpened(event.currentTarget.open)}>
    <summary>Earlier drafts</summary>
    {history.isLoading && <p>Loading versions…</p>}
    {history.error && <ErrorLine error={history.error} />}
    {history.data?.length === 0 && <p>No earlier versions.</p>}
    {history.data?.map(version => <details key={version.revision}>
      <summary>Version {version.revision} · {version.content.subject}</summary>
      <p className="email-version-body">{version.content.body}</p>
      <p>{version.content.attachments.length} selected attachments</p>
    </details>)}
    {before && <button onClick={() => setBefore(undefined)}>Latest versions</button>}
    {history.data?.length === 20 && <button onClick={() => setBefore(history.data?.at(-1)?.revision)}>Older versions</button>}
  </details>
}

function Mailbox({ status }: { status: Status }) {
  const cache = useQueryClient()
  const [categoryFilter, setCategoryFilter] = useState("all")
  const [before, page] = useState<number>(),
    [selected, select] = useState<number>(),
    [app, chooseApp] = useState<number | null>(null)
  const [compose, open] = useState<{ content: Content; docs: Doc[]; saved?: DraftRef; key: number }>()
  const list = useQuery({
    queryKey: ["gmail", "messages", status.account, before],
    queryFn: () => gmail<Mail[]>("/messages" + (before ? "?before=" + before : "")),
  })
  const drafts = useQuery({
    queryKey: ["gmail", "outbox", status.account],
    queryFn: () => gmail<Saved[]>("/drafts"),
  })
  const [reclassifyAfter, setReclassifyAfter] = useState<number | null>(0)
  const reclassify = useMutation({
    mutationFn: () => gmail<{ scanned: number; changed: number; next_after: number | null }>(
      "/messages/reclassify?after=" + (reclassifyAfter ?? 0), {}),
    onSuccess: result => { setReclassifyAfter(result.next_after); void cache.invalidateQueries({queryKey: ["gmail", "messages"]}) },
  })
  const sync = useMutation({
    mutationFn: () => gmail<{ added: number; scanned?: number; classified?: number; relevant?: number; ignored?: number; uncertain?: number; remaining_in_page?: number; more: boolean }>("/sync", {}),
    onSettled: () => cache.invalidateQueries({ queryKey: ["gmail"] }),
  })
  const [mode, setMode] = useState<"application" | "spontaneous" | "follow_up">("application")
  const start = useMutation({
    mutationFn: async ({
      message,
      reply,
      saved,
    }: {
      message?: Mail
      reply?: string
      saved?: Saved
    }) => {
      const key = saved?.content.message_id ?? message?.id
      const application = saved?.content.application_id ?? app
      const data = await gmail<Content & { documents: Doc[] }>(
        "/compose" + (key ? "?message_id=" + key : application ? "?application_id=" + application + (saved ? "" : "&mode=" + mode) : ""),
      )
      const { documents, ...fields } = data
      open({
        saved,
        content: saved?.content ?? { ...fields, body: reply ?? fields.body },
        docs: documents,
        key: Date.now(),
      })
    },
  })
  const available = list.data ?? []
  const shown = categoryFilter === "all" ? available : available.filter(message => message.category === categoryFilter)
  const mail = shown.find((m) => m.id === selected)
  return (
    <>
      <Card className="panel">
        <SectionHeader title="Recruiter messages" description={list.data ? `${available.length} on this page · ${available.filter(message => !message.confirmed).length} pending review` : undefined} action={
        <button className="primary" disabled={sync.isPending} onClick={() => sync.mutate()}>
          {sync.isPending
            ? "Synchronizing…"
            : status.more
              ? "Continue synchronization"
              : "Synchronize now"}
        </button>} />
        <button disabled={reclassify.isPending} onClick={() => reclassify.mutate()}>
          {reclassifyAfter ? "Reclassify next batch" : "Reclassify unreviewed messages"}
        </button>
        {reclassify.data && <p role="status">{reclassify.data.scanned} checked · {reclassify.data.changed} changed</p>}
        {reclassify.error && <ErrorLine error={reclassify.error} />}
        <label>Message category<select value={categoryFilter} onChange={event => setCategoryFilter(event.target.value)}>
          <option value="all">All categories ({available.length})</option>
          {categories.filter(category => category !== "unrelated").map(category =>
            <option value={category} key={category}>{categoryName(category)} ({available.filter(message => message.category === category).length})</option>)}
        </select></label>
        {sync.data && (
          <p>
            {sync.data.scanned ?? 0} scanned · {sync.data.classified ?? sync.data.added} classified · {sync.data.relevant ?? sync.data.added} relevant · {sync.data.ignored ?? 0} ignored · {sync.data.uncertain ?? 0} uncertain
            {!!sync.data.remaining_in_page && ` · ${sync.data.remaining_in_page} left in this page`}
            {sync.data.more ? " · More messages available" : ""}
          </p>
        )}
        {(status.sync_error || sync.error) && (
          <p role="alert">{sync.error?.message ?? status.sync_error}</p>
        )}
        {list.error && <ErrorLine error={list.error} />}
        {list.isPending && <Skeleton label="Loading inbox" />}
        {list.data && shown.length === 0 && <p>No messages in this category on the current page.</p>}
        {shown.map((m) => (
          <article key={m.id}>
            <button aria-pressed={selected === m.id} onClick={() => select(m.id)}>{m.subject || "(No subject)"}</button>
            <div className="toolbar inbox-badges"><Badge tone={m.category === "interview" ? "success" : m.category === "job_alert" ? "info" : "neutral"}>{categoryName(m.category)}</Badge>
              <Badge tone={m.confirmed ? "success" : "warning"}>{m.confirmed ? "Confirmed" : "Pending review"}</Badge></div>
            <small>{m.sender} · {new Date(m.received).toLocaleDateString()}</small>
            {m.excerpt && <p className="inbox-preview">{m.excerpt}</p>}
          </article>
        ))}
        {before && <button onClick={() => page(undefined)}>Latest</button>}
        {list.data?.length === 30 && (
          <button onClick={() => page(list.data?.at(-1)?.id)}>Older messages</button>
        )}
      </Card>
      {mail && (
        <Details
          key={mail.id}
          mail={mail}
          onReply={(message, reply) => start.mutate({ message, reply })}
        />
      )}
      <Card className="panel">
        <h2>Prepare application email</h2>
        <Apps value={app} change={chooseApp} />
        <label>Draft type<select value={mode} onChange={event => {
          const value = event.target.value
          setMode(value === "spontaneous" || value === "follow_up" ? value : "application")
        }}>
          <option value="application">Advertised application</option>
          <option value="spontaneous">Spontaneous inquiry</option>
          <option value="follow_up">Follow-up after manual submission</option>
        </select></label>
        <button disabled={!app || start.isPending} onClick={() => start.mutate({})}>
          Prepare email
        </button>
        {start.error && <ErrorLine error={start.error} />}
      </Card>
      {compose && (
        <Composer
          key={compose.key}
          initial={compose.content}
          saved={compose.saved}
          docs={compose.docs}
          close={() => open(undefined)}
        />
      )}
      <Card className="panel">
        <h2>Local outbox</h2>
        {drafts.data?.length === 0 && <p>No saved emails.</p>}
        {drafts.data?.map((d) => (
          <article key={d.id}>
            <b>{d.subject} · v{d.revision}</b>
            <p>
              {["sending", "uncertain"].includes(d.state)
                ? "Delivery uncertain · check Gmail Sent"
                : d.state}
            </p>
            {["draft", "approved"].includes(d.state) && (
              <button onClick={() => start.mutate({ saved: d })}>
                Edit and review new version
              </button>
            )}
            {d.revision > 1 && <EmailVersions id={d.id} />}
          </article>
        ))}
      </Card>
    </>
  )
}
export function Inbox() {
  const status = useStatus()
  return (
    <div className="profile discovery">
      <GmailSettings />
      {status.data?.account && <Mailbox key={status.data.account} status={status.data} />}
    </div>
  )
}

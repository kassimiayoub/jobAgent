import { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import {
  application,
  stages,
  type ApplicationDetail,
  type ApplicationRow,
  type Attachments,
  type Stage,
} from "@/lib/applications"
import { downloadProfileFile, ProfileError } from "@/lib/profile"

function Failure({ error }: { error: Error }) {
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

export function PrepareApplication({ job }: { job: string }) {
  const navigate = useNavigate()
  const start = useMutation({
    mutationFn: () => application<{ id: number }>("", { job_id: Number(job) }),
    onSuccess: (row) => navigate("/applications/" + row.id),
  })
  return (
    <>
      <button disabled={start.isPending} onClick={() => start.mutate()}>
        Prepare application
      </button>
      {start.error && <Failure error={start.error} />}
    </>
  )
}

function PipelineCard({ row }: { row: ApplicationRow }) {
  return (
    <article>
      <Link to={"/applications/" + row.id}>{row.title}</Link>
      <p>{row.company}</p>
    </article>
  )
}

export function Applications() {
  const [mode, setMode] = useState<"table" | "board">("table")
  const [q, search] = useState("")
  const [status, filter] = useState("")
  const [before, next] = useState<number>()
  const params = new URLSearchParams()
  if (q) params.set("q", q)
  if (status) params.set("status", status)
  if (before) params.set("before", String(before))
  const list = useQuery({
    queryKey: ["applications", "list", params.toString()],
    queryFn: () => application<{ items: ApplicationRow[]; more: boolean }>("?" + params),
    retry: false,
  })
  const rows = list.data?.items ?? []
  return (
    <Card className="panel profile discovery">
      <div className="profile-actions">
        <button aria-pressed={mode === "table"} onClick={() => setMode("table")}>
          Table
        </button>
        <button aria-pressed={mode === "board"} onClick={() => setMode("board")}>
          Kanban
        </button>
      </div>
      <div className="discovery-fields">
        <label>
          Search applications
          <input
            maxLength={120}
            value={q}
            onChange={(e) => {
              search(e.target.value)
              next(undefined)
            }}
          />
        </label>
        <label>
          Status
          <select
            value={status}
            onChange={(e) => {
              filter(e.target.value)
              next(undefined)
            }}
          >
            <option value="">All statuses</option>
            {Object.entries(stages).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {list.error ? (
        <Failure error={list.error} />
      ) : list.isPending ? (
        <p>Loading applications…</p>
      ) : rows.length === 0 ? (
        <p>
          No applications match. <Link to="/discovery">Browse internships</Link>
        </p>
      ) : mode === "board" ? (
        <div className="application-board" aria-label="Application pipeline">
          {Object.entries(stages)
            .filter(([key]) => !status || key === status)
            .map(([key, label]) => (
              <section key={key}>
                <h3>{label}</h3>
                {rows
                  .filter((row) => row.status === key)
                  .map((row) => (
                    <PipelineCard key={row.id} row={row} />
                  ))}
              </section>
            ))}
        </div>
      ) : (
        <div className="job-table">
          <table>
            <thead>
              <tr>
                <th>Position</th>
                <th>Company</th>
                <th>Status</th>
                <th>Updated</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>
                    <Link to={"/applications/" + row.id}>{row.title}</Link>
                  </td>
                  <td>{row.company}</td>
                  <td>{stages[row.status]}</td>
                  <td>{new Date(row.updated).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="profile-actions">
        {before && <button onClick={() => next(undefined)}>Latest applications</button>}
        {list.data?.more && <button onClick={() => next(rows.at(-1)?.id)}>More applications</button>}
      </div>
    </Card>
  )
}

const fields = {
  cv_id: ["CV", "cv"],
  letter_id: ["Motivation letter document", "letter"],
  email_id: ["Application email document", "email"],
} as const

function PackageEditor({
  row,
  action,
  onDirty,
}: {
  row: ApplicationDetail
  onDirty: (dirty: boolean) => void
  action: (path: string, body: object) => void
}) {
  const [contents, setContents] = useState(row.contents)
  const [docs, setDocs] = useState<Attachments>({
    cv_id: row.cv_id,
    letter_id: row.letter_id,
    email_id: row.email_id,
  })
  const [verified, pick] = useState("")
  const editable = row.status === "preparing"
  const dirty =
    JSON.stringify(contents) !== JSON.stringify(row.contents) ||
    docs.cv_id !== row.cv_id ||
    docs.letter_id !== row.letter_id ||
    docs.email_id !== row.email_id
  useEffect(() => onDirty(dirty), [dirty, onDirty])
  return (
    <Card className="panel">
      <h2>Application package</h2>
      <div className="discovery-fields">
        <label>
          Applicant name
          <input
            value={contents.name}
            maxLength={300}
            readOnly={!editable}
            onChange={(e) => setContents({ ...contents, name: e.target.value })}
          />
        </label>
        <label>
          Contact email
          <input
            value={contents.email}
            maxLength={300}
            readOnly={!editable}
            onChange={(e) => setContents({ ...contents, email: e.target.value })}
          />
        </label>
        <label>
          Contact phone
          <input
            value={contents.phone}
            maxLength={300}
            readOnly={!editable}
            onChange={(e) => setContents({ ...contents, phone: e.target.value })}
          />
        </label>
      </div>
      <div className="discovery-fields">
        {(Object.keys(fields) as (keyof Attachments)[]).map((key) => {
          const versions = row.documents.filter((d) => d.kind === fields[key][1])
          const active = versions.find((d) => d.id === docs[key])
          return (
            <div key={key}>
              <label>
                {fields[key][0]}
                <select
                  disabled={!editable}
                  value={docs[key] ?? ""}
                  onChange={(e) => setDocs({ ...docs, [key]: Number(e.target.value) || null })}
                >
                  <option value="">No version selected</option>
                  {versions.map((d) => (
                    <option value={d.id} key={d.id}>
                      {d.language.toUpperCase()} · Version {d.version}
                    </option>
                  ))}
                </select>
              </label>
              {active && docs[key] === row[key] && (
                <button
                  onClick={() =>
                    action("document", { id: active.id, kind: active.kind, version: active.version })
                  }
                >
                  Download {fields[key][0]}
                </button>
              )}
            </div>
          )
        })}
      </div>
      {editable && (
        <div className="profile-actions">
          <Link to={"/cv-studio?job=" + row.job_id}>Open CV Studio for this internship</Link>
          {!row.cv_id && (
            <button disabled={dirty} onClick={() => action("/generate-cv", {})}>
              Generate tailored CV
            </button>
          )}
        </div>
      )}
      <label>
        Motivation letter draft
        <textarea
          rows={8}
          readOnly={!editable}
          maxLength={10000}
          value={contents.letter}
          onChange={(e) => setContents({ ...contents, letter: e.target.value })}
        />
      </label>
      <button onClick={() => action("copy", { text: contents.letter })}>Copy motivation letter</button>
      <label>
        Application email draft
        <textarea
          rows={8}
          readOnly={!editable}
          maxLength={10000}
          value={contents.message}
          onChange={(e) => setContents({ ...contents, message: e.target.value })}
        />
      </label>
      <button onClick={() => action("copy", { text: contents.message })}>Copy application email</button>
      <h3>Screening answers</h3>
      {contents.answers.length === 0 && <p>No screening questions in this package.</p>}
      {contents.answers.map((answer, index) => (
        <article key={index}>
          <label>
            Question
            <input
              readOnly={!editable}
              maxLength={1000}
              value={answer.question}
              onChange={(e) =>
                setContents({
                  ...contents,
                  answers: contents.answers.map((item, i) =>
                    i === index ? { ...item, question: e.target.value } : item,
                  ),
                })
              }
            />
          </label>
          <label>
            Answer
            <textarea
              readOnly={!editable}
              rows={2}
              maxLength={2000}
              value={answer.answer}
              onChange={(e) =>
                setContents({
                  ...contents,
                  answers: contents.answers.map((item, i) =>
                    i === index ? { ...item, answer: e.target.value } : item,
                  ),
                })
              }
            />
          </label>
          {editable && (
            <button
              onClick={() =>
                setContents({ ...contents, answers: contents.answers.filter((_, i) => i !== index) })
              }
            >
              Remove question
            </button>
          )}
        </article>
      ))}
      {editable && (
        <>
          <button
            disabled={contents.answers.length >= 20}
            onClick={() =>
              setContents({ ...contents, answers: [...contents.answers, { question: "", answer: "" }] })
            }
          >
            Add screening question
          </button>
          {row.verified_answers.length > 0 && (
            <div className="profile-actions">
              <label>
                Verified answers
                <select value={verified} onChange={(e) => pick(e.target.value)}>
                  <option value="">Select a verified answer</option>
                  {row.verified_answers.map((a, i) => (
                    <option key={i} value={i}>
                      {a.question}
                    </option>
                  ))}
                </select>
              </label>
              <button
                disabled={!verified || contents.answers.length >= 20}
                onClick={() => {
                  const answer = row.verified_answers[Number(verified)]
                  setContents({
                    ...contents,
                    answers: [...contents.answers.filter((a) => a.question !== answer.question), answer],
                  })
                  pick("")
                }}
              >
                Use verified answer
              </button>
            </div>
          )}
          <button className="primary" onClick={() => action("/edit", { ...docs, contents })}>
            Save package changes
          </button>
        </>
      )}
    </Card>
  )
}

function Notes({ value, save }: { value: string; save: (notes: string) => void }) {
  const [notes, edit] = useState(value)
  return (
    <Card className="panel">
      <h2>Notes</h2>
      <label>
        Tracking notes
        <textarea rows={4} maxLength={5000} value={notes} onChange={(e) => edit(e.target.value)} />
      </label>
      <button onClick={() => save(notes)}>Save notes</button>
    </Card>
  )
}

export function ApplicationDetails({ id }: { id: string }) {
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: ["applications", "detail", id],
    queryFn: () => application<ApplicationDetail>("/" + id),
    retry: false,
  })
  const [dirty, setDirty] = useState(false)
  const [feedback, setFeedback] = useState("")
  const [note, setNote] = useState("")
  const [next, setNext] = useState<Stage | "">("")
  const change = useMutation({
    mutationFn: async ({ path, body }: { path: string; body: object }) => {
      if (path === "copy" && "text" in body) return navigator.clipboard.writeText(String(body.text))
      if (path === "document" && "id" in body && "kind" in body && "version" in body)
        return downloadProfileFile(
          "/documents/" + body.id + "/file?download=true",
          body.kind + "-v" + body.version + (body.kind === "cv" ? ".pdf" : ".txt"),
        )
      if (path === "bundle")
        return downloadProfileFile("/applications/" + id + "/package", "application-" + id + ".zip")
      await application("/" + id + path, { ...body, revision: query.data?.revision })
      await cache.invalidateQueries({ queryKey: ["applications"] })
    },
    onSuccess: (_, input) => {
      setFeedback(
        input.path === "copy"
          ? "Copied"
          : input.path === "document" || input.path === "bundle"
            ? "Download ready"
            : "Application updated",
      )
      if (input.path === "/status") {
        setNext("")
        setNote("")
      }
    },
  })
  if (query.error)
    return (
      <Card className="panel">
        <Failure error={query.error} />
      </Card>
    )
  if (!query.data) return <p>Loading application…</p>
  const row = query.data
  const action = (path: string, body: object) => {
    setFeedback("")
    change.mutate({ path, body })
  }
  function transition(status: Stage) {
    const prompt =
      status === "approved"
        ? "Approve this exact package and its selected document versions?"
        : status === "applied"
          ? "Confirm that you already submitted this package through the original application channel?"
          : status === "archived"
            ? "Archive this application?"
            : ""
    if (prompt && !window.confirm(prompt)) return
    action("/status", { status, note, confirmed: !!prompt })
  }
  return (
    <div className="profile discovery">
      <Card className="panel">
        <Link to="/applications">← Applications</Link>
        <h2>
          {row.title} · {row.company}
        </h2>
        <p>
          {stages[row.status]}
          {row.match_score == null ? "" : " · Match " + row.match_score + "/100"}
        </p>
        {row.submitted && <p>Submission confirmed {new Date(row.submitted).toLocaleString()}</p>}
        {row.approval && <p>Package approved</p>}
        <div className="profile-actions">
          <Link to={"/jobs/" + row.job_id}>Job details</Link>
          <a href={row.url} target="_blank" rel="noopener noreferrer">
            Original application link ↗
          </a>
          <button disabled={change.isPending} onClick={() => action("bundle", {})}>
            Download package
          </button>
        </div>
        {row.status === "preparing" && row.missing.length > 0 && (
          <ul>
            {row.missing.map((gap) => (
              <li key={gap}>{gap}</li>
            ))}
          </ul>
        )}
        {row.status === "preparing" && <p>Save package edits before requesting approval.</p>}
        {row.transitions.length > 0 && (
          <fieldset disabled={change.isPending}>
            <div className="discovery-fields">
              <label>
                Status update
                <select value={next} onChange={(e) => setNext(e.target.value as Stage | "")}>
                  <option value="">Select next status</option>
                  {row.transitions.map((s) => (
                    <option key={s} value={s}>
                      {s === "preparing" && row.status !== "shortlisted" ? "Request changes" : stages[s]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                History note (optional)
                <input value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
              </label>
            </div>
            <button
              disabled={!next || (next === "awaiting_approval" && dirty)}
              onClick={() => {
                if (next) transition(next)
              }}
            >
              Update status
            </button>
            {row.status === "shortlisted" && (
              <button onClick={() => transition("preparing")}>Prepare package</button>
            )}
            {row.status === "preparing" && (
              <button
                disabled={dirty || row.missing.length > 0}
                onClick={() => transition("awaiting_approval")}
              >
                Request approval
              </button>
            )}
            {row.status === "awaiting_approval" && (
              <>
                <button onClick={() => transition("approved")}>Approve package</button>
                <button onClick={() => transition("preparing")}>Request changes</button>
              </>
            )}
            {row.status === "approved" && (
              <button onClick={() => transition("applied")}>Confirm manual submission</button>
            )}
          </fieldset>
        )}
        {change.error && <Failure error={change.error} />}
        <p role="status">{change.isPending ? "Working…" : feedback}</p>
      </Card>
      {row.status !== "shortlisted" && (
        <fieldset disabled={change.isPending}>
          <PackageEditor key={row.revision} row={row} action={action} onDirty={setDirty} />
        </fieldset>
      )}
      <Notes key={row.notes} value={row.notes} save={(notes) => action("/notes", { notes })} />
      <Card className="panel">
        <h2>Application history</h2>
        {row.history.map((h) => (
          <article key={h.id}>
            <b>
              {h.action} · {stages[h.status]}
            </b>
            <p>
              {new Date(h.created).toLocaleString()}
              {h.detail ? " · " + h.detail : ""}
            </p>
          </article>
        ))}
      </Card>
    </div>
  )
}

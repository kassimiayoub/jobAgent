import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { ApplicationDetails, Applications } from "./Applications"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const row = {
  id: 4,
  job_id: 9,
  title: "Backend internship",
  company: "Example",
  url: "https://example.org/job",
  status: "awaiting_approval",
  updated: "2026-01-01T08:00:00Z",
  revision: 3,
  notes: "",
  contents: {
    name: "Synthetic Candidate",
    email: "",
    phone: "",
    language: "en",
    letter: "Letter draft",
    message: "Email draft",
    answers: [],
  },
  cv_id: 3,
  letter_id: null,
  email_id: null,
  documents: [{ id: 3, kind: "cv", version: 2, language: "en" }],
  verified_answers: [],
  missing: [],
  transitions: ["approved", "preparing", "archived"],
  history: [],
}

function mount(node: React.ReactNode) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  )
}

it("requires a positive confirmation before approving the reviewed revision", async () => {
  const requests: unknown[] = []
  vi.stubGlobal("fetch", async (_url: string, init: RequestInit) => {
    if (init.method === "POST") {
      requests.push(JSON.parse(String(init.body)))
      return Response.json({ status: "approved", revision: 4 })
    }
    return Response.json(
      requests.length
        ? { ...row, status: "approved", revision: 4, approval: "exact", transitions: ["applied"] }
        : row,
    )
  })
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true)
  mount(<ApplicationDetails id="4" />)
  const approve = await screen.findByRole("button", { name: "Approve package" })
  fireEvent.click(approve)
  expect(confirm).toHaveBeenCalledTimes(1)
  expect(requests).toEqual([])
  fireEvent.click(approve)
  await screen.findByRole("button", { name: "Confirm manual submission" })
  expect(requests[0]).toMatchObject({ status: "approved", revision: 3, confirmed: true })
})

it("shows real rows in the table and filtered Kanban", async () => {
  vi.stubGlobal("fetch", async (url: string) =>
    Response.json({ items: url.includes("q=missing") ? [] : [row], more: false }),
  )
  mount(<Applications />)
  expect(await screen.findByRole("table")).toBeTruthy()
  fireEvent.click(screen.getByRole("button", { name: "Kanban" }))
  expect(await screen.findByRole("link", { name: "Backend internship" })).toBeTruthy()
  fireEvent.change(screen.getByLabelText("Search applications"), { target: { value: "missing" } })
  await waitFor(() => expect(screen.queryByRole("link", { name: "Backend internship" })).toBeNull())
})

it("shows readiness and lets the owner stage a suggested version before saving", async () => {
  const writes: unknown[] = []
  const preparing = {
    ...row,
    status: "preparing",
    ready_for_review: true,
    analysis_state: "outdated",
    requirements_to_review: ["Verify availability"],
    warnings: [],
    transitions: ["awaiting_approval"],
    documents: [
      ...row.documents,
      { id: 6, kind: "letter", version: 3, language: "en", suggested: true, pdf_available: true },
    ],
  }
  vi.stubGlobal("fetch", async (_url: string, init: RequestInit) => {
    if (init.method === "POST") writes.push(JSON.parse(String(init.body)))
    return Response.json(preparing)
  })
  mount(<ApplicationDetails id="4" />)
  await screen.findByText("Ready for review")
  expect(screen.getByText("Saved analysis is outdated.")).toBeTruthy()
  expect(screen.getByText("Verify availability")).toBeTruthy()
  fireEvent.click(screen.getByRole("button", { name: "Select suggested versions" }))
  await screen.findByText("Save edits to check readiness.")
  expect(writes).toEqual([])
  fireEvent.click(screen.getByRole("button", { name: "Save package changes" }))
  await waitFor(() => expect(writes[0]).toMatchObject({ revision: 3, letter_id: 6 }))
})

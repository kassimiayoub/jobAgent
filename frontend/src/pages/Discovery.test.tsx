import { afterEach, expect, it, vi } from "vitest"
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { Discovery, JobDetails } from "./Discovery"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
it("submits the edited query with profile defaults and lists persisted jobs", async () => {
  const requests: unknown[] = []
  const defaults = {
    keyword: "Stage PFE",
    location: "Morocco",
    kind: "pfe",
    days: 30,
    months: 0,
    skill: "",
    limit: 2,
    sources: ["devoteam"],
  }
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if (opts.method === "POST") {
      requests.push(JSON.parse(String(opts.body)))
      return Response.json({ id: 1 })
    }
    if (url.endsWith("/config"))
      return Response.json({
        defaults,
        previous: null,
        locations: [],
        keywords: [],
        skills: [],
        sources: { devoteam: "Devoteam" },
      })
    if (url.includes("/jobs?"))
      return Response.json({
        items: [{ id: 2, title: "Synthetic internship", company: "Example", state: "shortlisted" }],
        total: 1,
      })
    return Response.json([])
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Discovery />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.change(await screen.findByLabelText(/Keywords · one per line/), {
    target: { value: "Software intern\nStage PFE" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Search now" }))
  await waitFor(() =>
    expect(requests).toEqual([
      expect.objectContaining({ keywords: ["Software intern", "Stage PFE"], locations: ["Morocco"] }),
    ]),
  )
  expect((await screen.findByRole("link", { name: "Synthetic internship" })).getAttribute("href")).toBe(
    "/jobs/2",
  )
})

it("loads saved locations, queues a cooling source and saves an external link locally", async () => {
  const posts: [string, unknown][] = []
  const defaults = {
    keyword: "stage",
    location: "Morocco",
    sources: ["alten"],
    days: 0,
    months: 0,
    limit: 1,
    kind: "internship",
    skill: "",
  }
  const config = { ...defaults, keywords: ["stage", "intern"], locations: ["Morocco", "Remote"] }
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      posts.push([url, JSON.parse(String(options.body))])
      return Response.json({ id: 11, created: true })
    }
    if (url.endsWith("/config"))
      return Response.json({
        defaults,
        previous: null,
        sources: { alten: "ALTEN", nuitee: "Nuitée" },
        skills: [],
        keywords: [],
        locations: [],
      })
    if (url.endsWith("/presets"))
      return Response.json([{ id: 3, name: "Bilingual internships", config }])
    if (url.endsWith("/sources"))
      return Response.json({
        nuitee: {
          checked: 1,
          error: "HTTP 429: provider rate limit",
          available: Date.now() / 1000 + 240,
        },
      })
    if (url.includes("/jobs?")) return Response.json({ items: [], total: 0 })
    return Response.json([])
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Discovery />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  await screen.findByText("Bilingual internships")
  fireEvent.change(screen.getByLabelText("Saved configuration"), { target: { value: "3" } })
  expect((screen.getByLabelText(/Locations · one per line/) as HTMLTextAreaElement).value).toBe(
    "Morocco\nRemote",
  )
  expect((screen.getByRole("checkbox", { name: /Nuitée/ }) as HTMLInputElement).disabled).toBe(true)
  fireEvent.click(screen.getByRole("button", { name: /Queue Nuitée/ }))
  fireEvent.click(screen.getByRole("button", { name: "Search now" }))
  await waitFor(() =>
    expect(posts[0][1]).toMatchObject({
      keywords: ["stage", "intern"],
      locations: ["Morocco", "Remote"],
      sources: ["alten", "nuitee"],
    }),
  )
  fireEvent.click(screen.getByRole("button", { name: "Import a job URL" }))
  fireEvent.change(screen.getByLabelText("Job URL"), { target: { value: "https://example.org/role" } })
  fireEvent.click(screen.getByRole("button", { name: "Save job link" }))
  expect((await screen.findByRole("link", { name: "View opportunity" })).getAttribute("href")).toBe(
    "/jobs/11",
  )
  expect(posts[1]).toEqual([
    "/api/profile/discovery/jobs/manual",
    expect.objectContaining({ url: "https://example.org/role" }),
  ])
})

it("analyzes a job and displays the persisted rule-based evidence", async () => {
  let analyzed = false
  const analysis = {
    score: 50,
    basis: "4 of 8 weighted evidence points",
    status: "Rules only",
    eligibility: "Review flagged requirements",
    matching: ["Python"],
    missing: ["Docker"],
    requirements: [],
    projects: [],
    experience: [],
    unknown: [],
    evidence: [],
    apply: [],
    skip: [],
    adjustments: [],
    highlights: [],
  }
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url.endsWith("/analyze") && options.method === "POST") analyzed = true
    return Response.json({
      id: 7,
      title: "Example intern",
      state: "discovered",
      skills: [],
      analysis: analyzed ? analysis : null,
    })
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <JobDetails id="7" />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.click(await screen.findByRole("button", { name: "Analyze job" }))
  expect(await screen.findByText("Match · 50/100")).toBeDefined()
  expect(screen.getByText("Docker")).toBeDefined()
})

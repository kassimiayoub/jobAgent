import { afterEach, expect, it, vi } from "vitest"
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { Discovery } from "./Discovery"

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
  fireEvent.change(await screen.findByLabelText("Search keyword"), {
    target: { value: "Software intern" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Search now" }))
  await waitFor(() =>
    expect(requests).toEqual([
      expect.objectContaining({ keyword: "Software intern", location: "Morocco" }),
    ]),
  )
  expect((await screen.findByRole("link", { name: "Synthetic internship" })).getAttribute("href")).toBe(
    "/jobs/2",
  )
})

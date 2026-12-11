import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { CVStudio } from "./CVStudio"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("saves an edited French letter for the linked internship and opens its saved preview", async () => {
  const requests: unknown[] = []
  const doc = { id: 1, version: 1, kind: "letter", language: "fr", job_id: 9 }
  let saved = false
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url.includes("/discovery/jobs"))
      return Response.json({ items: [{ id: 9, title: "Stage PFE", company: "Example" }] })
    if (options.method === "POST") {
      requests.push(JSON.parse(String(options.body)))
      if (url.endsWith("/draft"))
        return Response.json({
          revision: "draft-test",
          entries: [],
          selected: [],
          draft: "Madame, Monsieur,",
        })
      if (url.endsWith("/delete")) {
        saved = false
        return new Response(null, { status: 204 })
      }
      saved = true
      return Response.json(doc)
    }
    if (url.endsWith("/file")) return new Response("Candidature modifiée")
    return Response.json(saved ? [doc] : [])
  })
  vi.spyOn(window, "confirm").mockReturnValue(true)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/cv-studio?job=9"]}>
        <CVStudio />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.change(screen.getByLabelText("Document"), { target: { value: "letter" } })
  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "fr" } })
  fireEvent.click(screen.getByRole("button", { name: "Prepare draft" }))
  fireEvent.change(await screen.findByLabelText("Edit draft"), {
    target: { value: "Candidature modifiée" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Save draft version" }))
  expect(await screen.findByText("Candidature modifiée", { selector: "pre" })).toBeDefined()
  expect(requests[1]).toMatchObject({
    job_id: 9,
    language: "fr",
    kind: "letter",
    draft: "Candidature modifiée",
  })
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }))
  await waitFor(() => expect(screen.queryByText("Candidature modifiée", { selector: "pre" })).toBeNull())
})

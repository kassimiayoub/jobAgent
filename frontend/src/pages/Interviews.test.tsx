import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { afterEach, expect, it, vi } from "vitest"
import { Interviews } from "./Interviews"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("asks the owner to confirm the exact interview revision before publishing", async () => {
  const events: unknown[] = []
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      events.push(JSON.parse(String(options.body)))
      return Response.json({})
    }
    if (url.endsWith("/status")) return Response.json({ account: "test@example.test", calendar_id: "calendar", timezone: "Africa/Casablanca" })
    if (url.includes("/interviews?")) return Response.json([{
      id: 1, revision: 3, company: "Synthetic Company", position: "Web intern",
      start: "2027-01-10T12:00:00+01:00", timezone: "Africa/Casablanca",
      kind: "interview", state: "draft",
    }])
    return Response.json([])
  })
  const confirmation = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true)
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Interviews /></MemoryRouter></QueryClientProvider>)
  const button = await screen.findByRole("button", { name: "Confirm Calendar event" })
  await screen.findByText("Calendar selected ·", { exact: false })
  fireEvent.click(button)
  expect(confirmation).toHaveBeenCalledOnce()
  expect(events).toEqual([])
  fireEvent.click(button)
  await waitFor(() => expect(events).toEqual([{ revision: 3, confirmed: true, action: "publish", account: "test@example.test", calendar_id: "calendar", accept_conflicts: false }]))
})

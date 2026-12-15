import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { afterEach, expect, it, vi } from "vitest"
import { Inbox } from "./Inbox"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("copies a reviewed recruiter reply locally without a send action", async () => {
  const requests: [string, unknown][] = []
  const content = { recipients: ["hr@example.test"], subject: "Re: Interview", body: "Thank you.", attachments: [], application_id: null, message_id: 1 }
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const path = url.replace("/api/profile/gmail", "")
    if (init.method === "POST") requests.push([path, JSON.parse(String(init.body))])
    if (path === "/status") return Response.json({ configured: true, account: "candidate@example.test", sending: true })
    if (path === "/messages") return Response.json([{ id: 1, subject: "Interview", sender: "hr@example.test", received: 100, category: "interview", facts: {}, excerpt: "Invite", application_id: null }])
    if (path.startsWith("/compose")) return Response.json({ ...content, documents: [] })
    if (path === "/drafts/8/verify?revision=1") return Response.json({ id: 8, revision: 1, digest: "reviewed", preview: { content, account: "candidate@example.test", files: [] } })
    if (path === "/drafts") return Response.json(init.method === "POST" ? { id: 8, revision: 1, digest: "reviewed", preview: { content, account: "candidate@example.test", files: [] } } : [])
    return Response.json({ items: [] })
  })
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Inbox /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", { name: "Interview" }))
  fireEvent.click(screen.getByRole("button", { name: "Prepare reply" }))
  fireEvent.click(await screen.findByRole("button", { name: "Save draft and preview" }))
  fireEvent.click(await screen.findByRole("button", { name: "Copy subject and message" }))
  await waitFor(() => expect(writeText).toHaveBeenCalledWith("Re: Interview\n\nThank you."))
  expect(screen.queryByRole("button", { name: /send approved email/i })).toBeNull()
  expect(requests.map(([path]) => path)).toEqual(["/drafts"])
})

it("opens the owner-driven import form from a job alert without forwarding mailbox data", async () => {
  const requests: string[] = []
  vi.stubGlobal("fetch", async (url: string) => {
    requests.push(url)
    if (url.endsWith("/status")) return Response.json({ configured: true, account: "candidate@example.test" })
    if (url.endsWith("/messages")) return Response.json([{
      id: 1, subject: "LinkedIn job alert", sender: "alerts@example.test", received: 100,
      category: "job_alert", facts: {}, excerpt: "Private mailbox excerpt", application_id: null,
    }])
    return Response.json(url.startsWith("/api/profile/applications") ? { items: [] } : [])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Inbox /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", { name: "LinkedIn job alert" }))
  const link = screen.getByRole("link", { name: "Import a job from this alert" })
  expect(link.getAttribute("href")).toBe("/discovery?import=alert")
  expect(screen.queryByRole("button", { name: "Prepare reply" })).toBeNull()
  expect(requests.every(url => !url.includes("/discovery"))).toBe(true)
})

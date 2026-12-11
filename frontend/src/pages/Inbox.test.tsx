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

it("requires preview, exact approval and send confirmation for a recruiter reply", async () => {
  const requests: [string, unknown][] = []
  const content = { recipients: ["hr@example.test"], subject: "Re: Interview", body: "Thank you.", attachments: [], application_id: null, message_id: 1 }
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const path = url.replace("/api/profile/gmail", "")
    if (init.method === "POST") requests.push([path, JSON.parse(String(init.body))])
    if (path === "/status") return Response.json({ configured: true, account: "candidate@example.test", sending: true })
    if (path === "/messages") return Response.json([{ id: 1, subject: "Interview", sender: "hr@example.test", received: 100, category: "interview", facts: {}, excerpt: "Invite", application_id: null }])
    if (path.startsWith("/compose")) return Response.json({ ...content, documents: [] })
    if (path === "/drafts") return Response.json(init.method === "POST" ? { id: 8, revision: 1, digest: "reviewed", preview: { content, account: "candidate@example.test", files: [] } } : [])
    return Response.json({ items: [] })
  })
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true)
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Inbox /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", { name: "Interview" }))
  fireEvent.click(screen.getByRole("button", { name: "Prepare reply" }))
  fireEvent.click(await screen.findByRole("button", { name: "Save draft and preview" }))
  fireEvent.click(await screen.findByRole("button", { name: "Approve exact email" }))
  const send = await screen.findByRole("button", { name: "Send approved email" })
  fireEvent.click(send)
  expect(confirm).toHaveBeenCalledOnce()
  expect(requests.map(([path]) => path)).toEqual(["/drafts", "/drafts/8/approve"])
  fireEvent.click(send)
  await waitFor(() => expect(requests.at(-1)).toEqual(["/drafts/8/send", { digest: "reviewed", confirmed: true }]))
})

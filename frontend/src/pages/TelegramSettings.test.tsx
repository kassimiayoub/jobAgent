import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { afterEach, expect, it, vi } from "vitest"
import { TelegramSettingsCard } from "./TelegramSettings"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("requires explicit confirmation to enable notifications for the supplied chat", async () => {
  const writes: unknown[] = []
  vi.stubGlobal("fetch", async (_url: string, init: RequestInit) => {
    if (init.method === "POST") writes.push(JSON.parse(String(init.body)))
    return Response.json({
      token_configured: true, connected: false, chat_id: 123456, enabled: false,
      minimum_score: 80, notifications: ["jobs"], categories: { jobs: "Relevant jobs" },
      error: null, deliveries: {},
    })
  })
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true)
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><TelegramSettingsCard /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByLabelText("Enable Telegram polling and notifications"))
  const save = screen.getByRole("button", { name: "Save Telegram settings" })
  fireEvent.click(save)
  expect(confirm).toHaveBeenCalledOnce()
  expect(writes).toEqual([])
  fireEvent.click(save)
  await waitFor(() => expect(writes).toEqual([{ chat_id: 123456, enabled: true, minimum_score: 80, notifications: ["jobs"] }]))
})

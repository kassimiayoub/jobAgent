import { afterEach, expect, it, vi } from "vitest"
import { cleanup, render, screen, fireEvent } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"

afterEach(() => { cleanup(); vi.unstubAllGlobals() })
function mount(ready: boolean) {
  vi.stubGlobal("WebSocket", class {close() {}})
  vi.stubGlobal("fetch", async (url:string) => (url.includes("/profile/discovery") || url.endsWith("/profile/agent")) ? Response.json({detail:"Locked"},{status:401}) : Response.json(url.includes("health")
    ? {status:"ready",database:"connected",revision:"0001_workspace"} : [],
    {status:ready ? 200 : 503}))
  const client = new QueryClient({defaultOptions:{queries:{retryDelay:1}}})
  render(<QueryClientProvider client={client}><MemoryRouter><App/></MemoryRouter></QueryClientProvider>)
}
it("shows health and opens the discovery empty state", async () => {
  mount(true)
  expect(await screen.findByText("Backend connected")).toBeTruthy()
  fireEvent.click(screen.getByRole("link",{name:"Internship discovery"}))
  expect(await screen.findByText("Unlock My profile to use discovery →")).toBeTruthy()
})
it("reports backend failure", async () => {
  mount(false)
  expect(await screen.findByText("Backend unavailable")).toBeTruthy()
})

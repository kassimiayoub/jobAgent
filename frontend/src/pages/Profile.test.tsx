import { afterEach, expect, it, vi } from "vitest"
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react"
import { QueryClientProvider, QueryClient } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { Profile } from "./Profile"

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
function mount(){render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Profile/></MemoryRouter></QueryClientProvider>)}
it("keeps the profile behind the local unlock form",async()=>{
  vi.stubGlobal("fetch",async()=>Response.json({detail:"Locked"},{status:401}))
  mount()
  expect(await screen.findByLabelText("Local access key")).toBeTruthy()
  expect(screen.queryByText("Master profile")).toBeNull()
})
it("shows extracted facts in review and sends the edited value only on confirmation",async()=>{
  const pending={id:3,value:"Original",section:"name",fields:{},source:"test.pdf"}
  const submitted:unknown[]=[]
  HTMLDialogElement.prototype.showModal = function(){this.setAttribute("open","")}
  vi.stubGlobal("fetch",async(url:string,opts:RequestInit)=>{
    if(url.endsWith("/entries")) {submitted.push(JSON.parse(String(opts.body)));return new Response(null,{status:204})}
    if(url.endsWith("/sections")) return Response.json([{key:"name",label:"Full name",group:"Identity",fields:{},multiple:false}])
    return Response.json({revision:1,entries:[],proposals:[pending],missing:["Full name"],pdfs:[],completeness:0})
  })
  mount()
  fireEvent.click(await screen.findByRole("button",{name:/Import & review/}))
  fireEvent.click(screen.getByRole("button",{name:"Review"}))
  fireEvent.change(screen.getByLabelText("Full name"),{target:{value:"Corrected"}})
  expect(submitted).toHaveLength(0)
  fireEvent.click(screen.getByRole("button",{name:"Save as verified"}))
  expect(await screen.findByText("Verified profile saved")).toBeTruthy()
  expect(submitted[0]).toEqual({revision:1,proposal_id:3,fact:{section:"name",value:"Corrected",fields:{}}})
})

it("requests approval for only the ready proposals at the reviewed revision",async()=>{
  const posts:unknown[]=[]
  vi.spyOn(window,"confirm").mockReturnValue(true)
  vi.stubGlobal("fetch",async(url:string,opts:RequestInit)=>{
    if(url.endsWith("/proposals/approve")) {
      posts.push(JSON.parse(String(opts.body)))
      return new Response(null,{status:204})
    }
    if(url.endsWith("/sections")) return Response.json([])
    const proposals=["ready","conflict","needs_review"].map((status,id)=>({status,id:id+1,section:"skill",value:"Item "+id,source:"PROFILE.md",fields:{}}))
    return Response.json({revision:8,entries:[],proposals,missing:[],pdfs:[],completeness:0})
  })
  try {
    mount()
    fireEvent.click(await screen.findByRole("button",{name:/Import & review/}))
    expect(screen.getByLabelText("Choose Markdown or text file")).toBeTruthy()
    fireEvent.click(screen.getByRole("button",{name:"Approve all ready proposals (1)"}))
    expect(await screen.findByText("Ready proposals approved")).toBeTruthy()
    expect(posts).toEqual([{ids:[1],revision:8}])
  } finally {vi.restoreAllMocks()}
})

it("filters and previews the exact selected proposals before bulk rejection", async () => {
  HTMLDialogElement.prototype.showModal = function(){this.setAttribute("open","")}
  const verified = {id:1, value:"Verified Name", section:"name", source:"Manual", fields:{}}
  const pending = [
    {id:2, value:"Proposed Name", section:"name", status:"conflict", matches:[1], source:"PROFILE.md", fields:{}},
    {id:3, value:"Résumé instructions", section:"unassigned", status:"invalid", source:"PROFILE.md", fields:{}},
  ]
  const requests: {path:string; body:unknown}[] = []
  vi.stubGlobal("fetch", async (url:string, opts:RequestInit) => {
    if (url.endsWith("/sections")) return Response.json([{key:"name",label:"Full name",group:"Identity",fields:{},multiple:false}])
    if (url.includes("/proposals/reject")) {
      requests.push({path:url,body:JSON.parse(String(opts.body))})
      if (url.endsWith("/preview")) return Response.json({items:[pending[1]],preview_token:"preview-id"})
      pending.pop()
      return new Response(null,{status:204})
    }
    return Response.json({revision:7,entries:[verified],proposals:pending,missing:[],pdfs:[],completeness:100})
  })
  mount()
  fireEvent.click(await screen.findByRole("button",{name:/Import & review/}))
  expect(screen.getByText("Verified Name")).toBeTruthy()
  fireEvent.change(screen.getByLabelText("Search proposals"),{target:{value:"resume"}})
  expect(screen.queryByText("Proposed Name")).toBeNull()
  fireEvent.click(screen.getByRole("checkbox",{name:/Select proposal Résumé/}))
  fireEvent.click(screen.getByRole("button",{name:"Preview selected rejection"}))
  expect(await screen.findByRole("heading",{name:"Preview proposal rejection"})).toBeTruthy()
  expect(requests).toEqual([{path:"/api/profile/proposals/reject/preview",body:{revision:7,ids:[3]}}])
  const confirmation = await screen.findByRole("button",{name:"Reject 1 selected"})
  await waitFor(()=>expect((confirmation as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(confirmation)
  expect(await screen.findByText("Selected proposals rejected")).toBeTruthy()
  expect(requests[1]).toEqual({path:"/api/profile/proposals/reject",body:{revision:7,ids:[3],preview_token:"preview-id"}})
})

it("stages localized wording and saves only after explicit review", async () => {
  const posts: unknown[] = []
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (url.endsWith("/sections")) return Response.json([])
    if (url.endsWith("/localization/fr")) {
      if (init.method === "POST") {
        posts.push(JSON.parse(String(init.body)))
        return new Response(null, { status: 204 })
      }
      return Response.json({ revision: 7, items: [{
        id: 12, title: "Example project", section: "project", source: "Manual entry",
        evidence: { responsibilities: "Wrote tests in Python." },
        other_wording: "", suggestion: "J’ai écrit des tests en Python.",
      }] })
    }
    return Response.json({ revision: 7, entries: [], proposals: [], missing: [], pdfs: [], completeness: 0 })
  })
  mount()
  fireEvent.click(await screen.findByRole("button", { name: "Localization" }))
  fireEvent.click(await screen.findByRole("button", { name: "Use suggestion in editor" }))
  expect(posts).toHaveLength(0)
  fireEvent.click(screen.getByRole("button", { name: "Confirm and save reviewed wording (1)" }))
  await waitFor(() => expect(posts).toEqual([{ revision: 7, entries: [{ id: 12, wording: "J’ai écrit des tests en Python." }] }]))
})

it("shows persisted drafts without selecting them for approval", async () => {
  const posts: unknown[] = []
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (url.endsWith("/sections")) return Response.json([])
    if (url.includes("/localization/")) {
      if (init.method === "POST") {
        posts.push(JSON.parse(String(init.body)))
        return new Response(null, { status: 204 })
      }
      return Response.json({ revision: 9, items: [{
        id: 12, title: "Example project", section: "project", source: "Manual entry",
        evidence: { responsibilities: "Wrote tests in Python." }, other_wording: "", suggestion: "",
        draft: url.endsWith("/fr") ? "J’ai écrit des tests en Python." : "I wrote tests in Python.",
        status: "pending",
      }] })
    }
    return Response.json({ revision: 9, entries: [], proposals: [], missing: [], pdfs: [], completeness: 0 })
  })
  mount()
  fireEvent.click(await screen.findByRole("button", { name: "Localization" }))
  const french = await screen.findByLabelText("Draft wording for Example project") as HTMLTextAreaElement
  expect(french.value).toBe("J’ai écrit des tests en Python.")
  expect((screen.getByRole("button", { name: "Confirm and save reviewed wording (0)" }) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.change(screen.getByLabelText("Review language"), { target: { value: "en" } })
  await waitFor(() => expect((screen.getByLabelText("Draft wording for Example project") as HTMLTextAreaElement).value).toBe("I wrote tests in Python."))
  fireEvent.change(screen.getByLabelText("Draft wording for Example project"), { target: { value: "I wrote integration tests in Python." } })
  fireEvent.click(screen.getByRole("button", { name: "Save as draft" }))
  await waitFor(() => expect(posts).toEqual([{ revision: 9, entries: [{
    id: 12, language: "en", wording: "I wrote integration tests in Python.",
  }] }]))
})

import { afterEach, expect, it, vi } from "vitest"
import { cleanup, render, screen, fireEvent } from "@testing-library/react"
import { QueryClientProvider, QueryClient } from "@tanstack/react-query"
import { Profile } from "./Profile"

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
function mount(){render(<QueryClientProvider client={new QueryClient()}><Profile/></QueryClientProvider>)}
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

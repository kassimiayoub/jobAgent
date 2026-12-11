import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { afterEach, expect, it, vi } from "vitest"
import { AgentControl } from "./AgentControl"

afterEach(()=>{cleanup();vi.unstubAllGlobals()})

it("allows a dry preview before enabling automation and shows the persisted run", async()=>{
  const writes:{url:string;body:unknown}[]=[]
  vi.stubGlobal("fetch", async(url:string,init:RequestInit)=>{
    if(init.method==="POST"){
      writes.push({url,body:JSON.parse(String(init.body))})
      return Response.json({id:1})
    }
    return Response.json({
      state:"disabled",policy:{mode:"manual",timezone:"Africa/Casablanca",language:"en",
        template:"engineeringresumes",intervals:{analysis:120},enabled_tasks:["analysis"],presets:[],
        minimum_score:75,max_age:30,analysis_limit:5,daily_packages:1},
      review:{mail:0,calendar:0}, suggestions:[], totals:{discovered:0,prepared:0,analyzed:0},integrations:{gmail:"Disconnected"},pending:0,
      presets:[],schedules:[{task:"analysis",due:null,success:null,retries:0}],
      history:writes.length?[{id:1,task:"workflow",status:"completed",step:"Finished",detail:"Preview",dry:true,started:1,counts:{planned_analyses:2}}]:[],
    })
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><AgentControl/></MemoryRouter></QueryClientProvider>)
  expect((await screen.findByRole("button",{name:"Run now"}) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(screen.getByRole("button",{name:"Preview dry run"}))
  await waitFor(()=>expect(writes).toEqual([{url:"/api/profile/agent/run",body:{task:"workflow",dry:true}}]))
  expect(await screen.findByText("planned analyses 2")).toBeTruthy()
})

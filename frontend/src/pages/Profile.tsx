import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { CheckCheck, FileText, Github, LockKeyhole, Plus } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Badge, Skeleton } from "@/components/ui/workspace"
import { MarkdownImport } from "@/components/MarkdownImport"
import { ProfileEditor, type Editing } from "@/components/ProfileEditor"
import { downloadProfileFile, loadProfile, profileRequest, ProfileError, type ProfileItem } from "@/lib/profile"

type ReferenceComparison = {
  file: string
  lines: { section: string; text: string; state: "corroborated" | "overlap" | "conflict" | "additional" | "unclassified"; fact_ids: number[] }[]
}

export function Profile() {
  const client = useQueryClient()
  const query = useQuery({queryKey:["profile"],queryFn:loadProfile,retry:false,gcTime:0,refetchOnWindowFocus:false})
  const [editor,setEditor] = useState<Editing|null>(null)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState("")
  const [notice,setNotice] = useState("")
  const [group,setGroup] = useState("Identity")
  const [tab,setTab] = useState("Verified profile")
  const [target,setTarget] = useState("")
  const [key,setKey] = useState("")
  const [reference,setReference] = useState<ReferenceComparison>()
  const [page,setPage] = useState(0)
  async function perform(action:()=>Promise<void|string>, message:string) {
    setBusy(true); setError(""); setNotice("")
    try {
      const result = await action()
      setEditor(null)
      await client.invalidateQueries({queryKey:["profile"]})
      setNotice(result ?? message)
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Request failed")
      if (issue instanceof ProfileError && [401,409].includes(issue.status)) {
        setEditor(null)
        await query.refetch()
      }
    } finally {setBusy(false)}
  }
  if (query.isPending) return <Card className="panel"><Skeleton label="Loading professional profile" /></Card>
  if (query.error instanceof ProfileError && query.error.status===401) return <Card className="panel profile">
    <form className="unlock" onSubmit={e=>{e.preventDefault(); void perform(async()=>{
      await profileRequest("/unlock",{method:"POST",headers:{"X-JobAgent-Key":key.trim()},body:""})
      setKey("")
    },"Profile unlocked")}}>
      <LockKeyhole/><h2>Unlock your local profile</h2><p>Read <code>data/profile.key</code> in your project directory and paste the key below. A custom data directory holds its own key.</p>
      <label>Local access key<input type="password" autoComplete="off" required value={key} onChange={e=>setKey(e.target.value)}/></label>
      {error && <p role="alert">{error}</p>}<button className="primary" disabled={busy}>Unlock profile</button>
    </form></Card>
  if (query.isError || !query.data) return <Card className="panel profile"><p role="alert">Could not load your profile.</p><button onClick={()=>void query.refetch()}>Retry</button></Card>
  const {data,sections} = query.data
  const groups = [...new Set(sections.map(s=>s.group))]
  const revision = data.revision
  function open(item:ProfileItem,mode:"edit"|"review") {
    setError("");setEditor({mode,id:item.id,matches:item.matches,initial:{section:item.section,value:item.value,fields:item.fields},revision})
  }
  function remove(path:string, message:string) {
    void perform(async()=>{await profileRequest(path+"?revision="+revision,{method:"DELETE"})},message)
  }
  const ready = data.proposals.filter(item=>item.status==="ready")
  const statusLabels = {ready:"Ready to approve", conflict:"Conflicting information", duplicate:"Duplicate", needs_review:"Needs individual review"}
  const reviewPage = Math.min(page, Math.max(0,Math.ceil(data.proposals.length/8)-1))
  return <div className="profile"><Card className="panel completeness"><header><div><h2>Profile completeness</h2><div className="toolbar"><Badge tone="success">{data.entries.length} verified entries</Badge><Badge tone={data.proposals.length ? "warning" : "neutral"}>{data.proposals.length} pending review</Badge></div></div><strong>{data.completeness}%</strong></header>
    <progress max={100} value={data.completeness} aria-label="Profile completeness"/>
    <p>{data.missing.length ? "Still needed · "+data.missing.join(", ") : "Core professional information is complete."}</p></Card>
    <div className="profile-tabs">{["Verified profile","Import & review"].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>{setTab(t);setError("");setNotice("")}}>{t}{t.startsWith("Import") && !!data.proposals.length && " ("+data.proposals.length+")"}</button>)}
      <button disabled={busy} onClick={()=>void perform(async()=>{await profileRequest("/lock",{method:"POST",body:""});client.clear();window.location.reload()},"")}>Lock profile</button></div>
    {!editor && error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    {tab==="Verified profile" ? <Card className="panel"><header><h2>Master profile</h2><button disabled={busy} onClick={()=>void perform(
          ()=>downloadProfileFile("/markdown/export","PROFILE.md"),"Verified profile exported"
        )}><CheckCheck size={16}/> Export profile as Markdown</button></header>
      <div className="group-picker">{groups.map(g=><button key={g} aria-pressed={g===group} onClick={()=>setGroup(g)}>{g}</button>)}</div>
      {sections.filter(s=>s.group===group).map(s=>{
        const records=data.entries.filter(i=>i.section===s.key)
        return <section className="profile-section" key={s.key}><header><h3>{s.label}</h3>{(s.multiple || !records.length) && <button disabled={busy} aria-label={"Add "+s.label} onClick={()=>{setError("");setEditor({mode:"add",initial:{section:s.key,value:"",fields:{}},revision})}}><Plus size={14}/> Add</button>}</header>
          {records.length===0 && <p>No verified entry</p>}{records.map(i=><article key={i.id}><b>{i.value}</b>
            {Object.entries(i.fields).map(([k,v])=><details key={k} open={k!=="readme"}><summary>{s.fields[k]}</summary><p>{v}</p></details>)}
            {data.language_review?.includes(i.id) && <p>Review whether this belongs under Spoken language or Programming language.</p>}
            <small>Source · {i.source}</small><div className="profile-actions"><button disabled={busy} onClick={()=>open(i,"edit")}>Edit</button>
            <button disabled={busy} onClick={()=>{if(window.confirm("Delete this verified entry?")) remove("/entries/"+i.id,"Entry deleted")}}>Delete</button></div></article>)}</section>
      })}</Card> : <>
      <Card className="panel"><h2>Reference CVs</h2>
        <p>Compare the French and English PDFs in the private reference-cvs folder with verified entries.</p>
        <div className="profile-actions">{(["fr", "en"] as const).map(language => <button key={language} disabled={busy}
          onClick={() => void perform(async () => {
            setReference(undefined)
            const response = await profileRequest("/reference-cvs/" + language + "/compare", { method: "POST", body: "" })
            setReference(await response.json())
          }, "Reference CV compared")}>{language === "fr" ? "Compare French CV" : "Compare English CV"}</button>)}</div>
        {reference && <section><h3>{reference.file}</h3>
          <p>{reference.lines.filter(line => line.state === "corroborated").length} exact matches to verified entries</p>
          {reference.lines.filter(line => line.state !== "corroborated").map((line, index) =>
            <article key={index}><small>{line.state === "conflict" ? "Possible conflict" : line.state === "additional" ? "Possible additional information" : line.state === "overlap" ? "Mentions verified evidence · review the surrounding text" : "Needs classification"} · {line.section}</small>
              <p>{line.text}</p>
              {line.fact_ids.map(id => { const fact = data.entries.find(item => item.id === id); return fact &&
                <p key={id}>Verified · {fact.value}</p> })}
            </article>)}</section>}
      </Card>
      <div className="columns"><Card className="panel"><FileText/><h2>Import a CV</h2><p>Text-based PDF, up to 5 MiB. Review each extracted line before saving.</p>
        <label>Choose PDF<input type="file" accept=".pdf,application/pdf" disabled={busy} onChange={e=>{
          const file=e.target.files?.[0];e.target.value=""
          if(file) void perform(async()=>{
            if(file.size>5*1024*1024) throw new Error("Maximum PDF size is 5 MiB")
            await profileRequest("/imports/pdf",{method:"POST",headers:{"Content-Type":"application/pdf","X-CV-Name":encodeURIComponent(file.name)},body:file})
          },"CV ready for review")
        }}/></label></Card>
      <Card className="panel"><Github/><h2>Import from GitHub</h2><p>A username imports public profile details and up to three recently updated repositories. Use owner/repository for one project.</p>
        <form onSubmit={e=>{e.preventDefault();void perform(async()=>{
          await profileRequest("/imports/github",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({target})})
          setTarget("")
        },"GitHub import ready for review")}}><label>GitHub username or repository<input required maxLength={180} value={target} onChange={e=>setTarget(e.target.value)}/></label><button disabled={busy}>Import for review</button></form>
      </Card><MarkdownImport busy={busy} perform={perform}/></div><Card className="panel"><header><h2>Review queue</h2><span>{data.proposals.length} pending</span></header><p>Repository languages and technologies describe the codebase. Verify personal contributions separately.</p>
      {ready.length>0 && <button disabled={busy} onClick={()=>{
        if (!window.confirm(`Approve all ${ready.length} ready proposals across the review queue? Each will become a new verified entry.`)) return
        void perform(async()=>{await profileRequest("/proposals/approve",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({revision,ids:ready.map(item=>item.id)})})},"Ready proposals approved")
      }}>Approve all ready proposals ({ready.length})</button>}
      {!data.proposals.length && <p>No information awaiting review.</p>}{data.proposals.slice(reviewPage*8,reviewPage*8+8).map(i=><article key={i.id}><small>{sections.find(s=>s.key===i.section)?.label ?? "Choose a profile field"} · {i.source}</small>
        <p>{i.value}</p>{i.status && <small>{statusLabels[i.status]}</small>}<div className="profile-actions"><button disabled={busy} onClick={()=>open(i,"review")}>Review</button><button disabled={busy} onClick={()=>remove("/proposals/"+i.id,"Proposal rejected")}>Reject</button></div></article>)}
      {data.proposals.length>8 && <div className="profile-actions"><button disabled={!reviewPage} onClick={()=>setPage(reviewPage-1)}>Previous</button><button disabled={(reviewPage+1)*8>=data.proposals.length} onClick={()=>setPage(reviewPage+1)}>Next</button></div>}</Card>
      <Card className="panel"><h2>Source PDFs</h2>{!data.pdfs.length && <p>No saved PDFs.</p>}{data.pdfs.map(doc=><article key={doc.id}><b>{doc.label}</b><div className="profile-actions"><button disabled={busy} onClick={()=>void perform(async()=>{
        const url=URL.createObjectURL(await (await profileRequest("/pdfs/"+doc.id)).blob())
        const a=document.createElement("a");a.href=url;a.download=doc.label;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
      },"Download prepared")}>Download</button><button disabled={busy} onClick={()=>{if(window.confirm("Remove the saved PDF? Its profile entries and proposals will remain available.")) remove("/pdfs/"+doc.id,"Source PDF removed")}}>Remove</button></div></article>)}</Card></>}
    {busy && <p role="status">Working…</p>}
    {(data.entries.length+data.proposals.length+data.pdfs.length)>0 && <button disabled={busy} onClick={()=>{if(window.confirm("Delete all verified profile data, pending proposals and source PDFs? This cannot be undone.")) remove("","Profile deleted")}}>Delete entire profile</button>}
    {editor && <ProfileEditor editor={editor} sections={sections} entries={data.entries} busy={busy} error={error} onClose={()=>{setEditor(null);setError("")}} onSave={(fact,targetId)=>void perform(async()=>{
      await profileRequest("/entries",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({revision:editor.revision,fact,entry_id:targetId,proposal_id:editor.mode==="review" ? editor.id : undefined})})
    },"Verified profile saved")}/>}
  </div>
}

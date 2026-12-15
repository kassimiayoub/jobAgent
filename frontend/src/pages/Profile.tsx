import { useEffect, useState } from "react"
import { useLocation } from "react-router-dom"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { CheckCheck, FileText, Github, LockKeyhole, Plus } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Badge, Skeleton } from "@/components/ui/workspace"
import { LocalizationReview } from "@/components/LocalizationReview"
import { MarkdownImport } from "@/components/MarkdownImport"
import { ProfileReviewQueue } from "@/components/ProfileReviewQueue"
import { ProfileEditor, type Editing } from "@/components/ProfileEditor"
import { downloadProfileFile, loadProfile, profileRequest, ProfileError, type ProfileItem } from "@/lib/profile"

const referenceLabels = {
  corroborated: "Equivalent verified evidence", overlap: "Partial evidence", conflict: "Possible conflict",
  additional: "Possible new fact", duplicate: "Repeated in this CV", unclassified: "Unclassified",
  invalid: "Invalid fragment",
}
type ReferenceComparison = {
  file: string
  lines: { section: string; text: string; state: keyof typeof referenceLabels; fact_ids: number[] }[]
}

export function Profile() {
  const client = useQueryClient()
  const query = useQuery({queryKey:["profile"],queryFn:loadProfile,retry:false,gcTime:0,refetchOnWindowFocus:false})
  const [editor,setEditor] = useState<Editing|null>(null)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState("")
  const [notice,setNotice] = useState("")
  const [group,setGroup] = useState("Identity")
  const location = useLocation()
  const [tab,setTab] = useState(location.hash.startsWith("#localization") ? "Localization" : "Verified profile")
  useEffect(() => {
    if (location.hash.startsWith("#localization")) setTab("Localization")
  }, [location.hash])
  const [target,setTarget] = useState("")
  const [key,setKey] = useState("")
  const [reference,setReference] = useState<ReferenceComparison>()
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
  const evidence = [
    ["Education", ["education"]], ["Experience", ["experience"]], ["Projects", ["project"]],
    ["Projects with responsibility notes", ["project"]], ["Technical skills", ["skill", "framework", "programming"]],
  ] as const
  return <div className="profile"><Card className="panel completeness"><header><div><h2>Core profile completeness</h2><div className="toolbar"><Badge tone="success">{data.entries.length} verified entries</Badge><Badge tone={data.proposals.length ? "warning" : "neutral"}>{data.proposals.length} pending review</Badge></div></div><strong>{data.completeness}%</strong></header>
    <progress max={100} value={data.completeness} aria-label="Core profile completeness"/>
    <p>{data.missing.length ? "Still needed · "+data.missing.join(", ") : "Core profile information is complete."}</p>
    <h3 className="profile-evidence-heading">Professional evidence coverage</h3>
    <div className="toolbar">{evidence.map(([label, keys]) => {
      const values = data.entries.filter(item => keys.some(key => key === item.section) &&
        (label !== "Projects with responsibility notes" || item.fields.responsibilities?.trim()))
      const count = label === "Technical skills"
        ? (data.skill_groups?.reduce((total, group) => total + group.skills.length, 0) ?? new Set(values.map(item => item.value.trim().toLowerCase())).size) : values.length
      return <Badge key={label} tone={count ? "neutral" : "warning"}>{label} · {count}</Badge>
    })}</div></Card>
    <div className="profile-tabs">{["Verified profile","Localization","Import & review"].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>{setTab(t);setError("");setNotice("")}}>{t}{t.startsWith("Import") && !!data.proposals.length && " ("+data.proposals.length+")"}</button>)}
      <button disabled={busy} onClick={()=>void perform(async()=>{await profileRequest("/lock",{method:"POST",body:""});client.clear();window.location.reload()},"")}>Lock profile</button></div>
    {!editor && error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    {tab==="Verified profile" ? <Card className="panel"><header><h2>Master profile</h2><button disabled={busy} onClick={()=>void perform(
          ()=>downloadProfileFile("/markdown/export","PROFILE.md"),"Verified profile exported"
        )}><CheckCheck size={16}/> Export profile as Markdown</button></header>
      <div className="group-picker">{groups.map(g=><button key={g} aria-pressed={g===group} onClick={()=>setGroup(g)}>{g}</button>)}</div>
      {group === "Skills & languages" && !!data.skill_groups?.length && <section className="profile-section">
        <h3>Verified technical skills</h3>
        <p>Project technology lists and contributions are available under Projects.</p>
        {data.skill_groups.map(family => <details className="wording-group" key={family.label}>
          <summary>{family.label} ({family.skills.length})</summary>
          <div className="profile-skill-list">{family.skills.map(skill => <details className="profile-skill" key={skill.name}>
            <summary>{skill.name}</summary>
            {skill.ids.map(id => data.entries.find(item => item.id === id)).map(item => item && <div key={item.id}>
              <p>{item.value} · {item.source}</p>{item.fields.details && <p>{item.fields.details}</p>}
              <div className="profile-actions"><button disabled={busy} onClick={() => open(item, "edit")}>Edit source entry</button>
                <button disabled={busy} onClick={() => { if (window.confirm("Delete this verified entry?")) remove("/entries/" + item.id, "Entry deleted") }}>Delete source entry</button></div>
            </div>)}
          </details>)}</div>
        </details>)}
      </section>}
      {sections.filter(s=>s.group===group).map(s=>{
        const grouped = !!data.skill_groups?.length && ["skill", "framework", "programming"].includes(s.key)
        const records = grouped ? [] : data.entries.filter(i=>i.section===s.key)
        const compact = s.group === "Skills & languages"
        const structured = s.group === "Projects" || s.group === "Background"
        const controls = (i: ProfileItem) => <div className="profile-actions"><button disabled={busy} onClick={()=>open(i,"edit")}>Edit</button>
          <button disabled={busy} onClick={()=>{if(window.confirm("Delete this verified entry?")) remove("/entries/"+i.id,"Entry deleted")}}>Delete</button></div>
        return <section className="profile-section" key={s.key}><header><h3>{s.label}</h3>{(s.multiple || !records.length) && <button disabled={busy} aria-label={"Add "+s.label} onClick={()=>{setError("");setEditor({mode:"add",initial:{section:s.key,value:"",fields:{}},revision})}}><Plus size={14}/> Add</button>}</header>
          {!records.length && !grouped && <p>No verified entry.</p>}
          <div className={compact ? "profile-skill-list" : structured ? "profile-record-grid" : undefined}>
          {records.map(i => compact ? <details className="profile-skill" key={i.id}>
            <summary>{i.value}</summary>
            <div>{Object.entries(i.fields).map(([k,v])=><p key={k}>{s.fields[k]} · {v}</p>)}
              {data.language_review?.includes(i.id) && <p>Check whether this belongs under Spoken language or Programming language.</p>}
              {s.key === "language" && !i.fields.level && !data.language_review?.includes(i.id) && <p>Proficiency awaits confirmation.</p>}
            <small>Source · {i.source}</small>{controls(i)}</div>
          </details> : <article className={structured ? "profile-record" : undefined} key={i.id}>
            <h4>{data.education_display?.[i.id]?.title ?? i.value}</h4>
            {[data.education_display?.[i.id]?.institution ?? i.fields.institution, i.fields.employer,
              data.education_display?.[i.id]?.location ?? i.fields.location,
              data.education_display?.[i.id]?.dates ?? i.fields.dates].filter(Boolean).length > 0 &&
              <small>{[data.education_display?.[i.id]?.institution ?? i.fields.institution, i.fields.employer,
                data.education_display?.[i.id]?.location ?? i.fields.location,
                data.education_display?.[i.id]?.dates ?? i.fields.dates].filter(Boolean).join(" · ")}</small>}
            {Object.entries(i.fields).filter(([k])=>!["institution","employer","dates","location"].includes(k)).map(([k,v])=>
              <details key={k} open={["details","description","responsibilities","technologies"].includes(k)}>
                <summary>{k==="features" ? "Project features" : s.fields[k]}</summary><p>{v}</p></details>)}
            <small>Source · {i.source}</small>{controls(i)}
          </article>)}</div></section>
      })}</Card> : tab === "Localization" ? <LocalizationReview key={location.search + location.hash}
        initialLanguage={new URLSearchParams(location.search).get("wording") === "en" ? "en" : "fr"}
        focusId={Number(location.hash.match(/^#localization-(\d+)$/)?.[1]) || undefined} onSaved={() => {
        void client.invalidateQueries({queryKey:["profile"]})
      }} /> : <>
      <ProfileReviewQueue data={data} sections={sections} busy={busy} perform={perform} edit={item=>open(item,"review")}/>
      <Card className="panel"><h2>Reference CVs</h2>
        <p>Compare the French and English PDFs in the private reference-cvs folder with verified entries.</p>
        <div className="profile-actions">{(["fr", "en"] as const).map(language => <button key={language} disabled={busy}
          onClick={() => void perform(async () => {
            setReference(undefined)
            const response = await profileRequest("/reference-cvs/" + language + "/compare", { method: "POST", body: "" })
            setReference(await response.json())
          }, "Reference CV compared")}>{language === "fr" ? "Compare French CV" : "Compare English CV"}</button>)}</div>
        {reference && <section><h3>{reference.file}</h3>
          {(Object.keys(referenceLabels) as (keyof typeof referenceLabels)[]).map(state => {
            const lines = reference.lines.filter(line => line.state === state)
            return lines.length > 0 && <details className="profile-comparison" key={state} open={state==="conflict"}>
              <summary>{referenceLabels[state]} ({lines.length})</summary>
              {lines.map((line,index)=><article key={index}><small>{sections.find(section => section.key === line.section)?.label ?? "Unclassified"}</small>
                <p>{line.text}</p>
                {line.fact_ids.map(id => {const fact = data.entries.find(item => item.id===id);return fact && <p key={id}>Verified · {fact.value}</p>})}
              </article>)}
            </details>
          })}</section>}
      </Card>
      <div className="columns"><Card className="panel"><FileText/><h2>Import a CV</h2><p>Text-based PDF, up to 5 MiB. Review extracted candidate information before saving.</p>
        <label>Choose PDF<input type="file" accept=".pdf,application/pdf" disabled={busy} onChange={e=>{
          const file=e.target.files?.[0];e.target.value=""
          if(file) void perform(async()=>{
            if(file.size>5*1024*1024) throw new Error("Maximum PDF size is 5 MiB")
            const response = await profileRequest("/imports/pdf",{method:"POST",headers:{"Content-Type":"application/pdf","X-CV-Name":encodeURIComponent(file.name)},body:file})
            const counts = await response.json()
            return `${counts.proposals} staged for review · ${counts.duplicates} duplicates skipped`
          },"CV ready for review")
        }}/></label></Card>
      <Card className="panel"><Github/><h2>Import from GitHub</h2><p>A username imports public profile details and up to three recently updated repositories. Use owner/repository for one project.</p>
        <form onSubmit={e=>{e.preventDefault();void perform(async()=>{
          await profileRequest("/imports/github",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({target})})
          setTarget("")
        },"GitHub import ready for review")}}><label>GitHub username or repository<input required maxLength={180} value={target} onChange={e=>setTarget(e.target.value)}/></label><button disabled={busy}>Import for review</button></form>
      </Card><MarkdownImport busy={busy} perform={perform}/></div>
      <Card className="panel"><h2>Local project suggestion</h2>
        <p>Stage JobAgent’s project scope and technologies. Record your own responsibilities during review.</p>
        <button disabled={busy} onClick={()=>void perform(async()=>{
          const response = await profileRequest("/imports/local-jobagent",{method:"POST",body:""})
          const counts = await response.json()
          return counts.proposals ? "JobAgent project staged for review" : "This JobAgent suggestion is already present"
        },"")}>Suggest JobAgent for review</button>
      </Card>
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

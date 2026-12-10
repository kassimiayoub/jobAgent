import { useEffect, useRef, useState } from "react"
import type { Fact, ProfileItem, Section } from "@/lib/profile"
export type Editing = {mode:"add"|"edit"|"review"; initial:Fact; id?:number; revision:number}

export function ProfileEditor({editor,sections,entries,onClose,onSave,busy,error}:{
  editor:Editing; sections:Section[]; entries:ProfileItem[]; onClose:()=>void
  onSave:(fact:Fact, target?:number)=>void; busy:boolean; error:string
}) {
  const [fact,setFact] = useState(editor.initial)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {dialog.current?.showModal()},[])
  const spec = sections.find(s => s.key === fact.section)
  const previous = spec && !spec.multiple ? entries.find(i => i.section === spec.key) : undefined
  const replacing = previous && editor.mode !== "edit"
  return <dialog ref={dialog} onCancel={e=>{e.preventDefault(); if (!busy) onClose()}} aria-labelledby="editor-title" className="profile-dialog">
    <form onSubmit={e=>{e.preventDefault(); onSave({...fact,value:fact.value.trim(),
      fields:Object.fromEntries(Object.entries(fact.fields).filter(([,v])=>v.trim()))},
      editor.mode === "edit" ? editor.id : previous?.id)}}>
      <h2 id="editor-title">{editor.mode === "review" ? "Review imported information" : editor.mode === "edit" ? "Edit verified entry" : "Add verified entry"}</h2>
      <label>Profile field<select value={fact.section} disabled={editor.mode==="edit"} required onChange={e=>setFact({...fact,section:e.target.value,fields:{}})}>
        {!spec && <option value="unassigned">Choose a field</option>}
        {sections.map(s=><option key={s.key} value={s.key}>{s.label}</option>)}</select></label>
      <label>{spec?.label ?? "Extracted text"}<textarea required maxLength={6000} value={fact.value} onChange={e=>setFact({...fact,value:e.target.value})}/></label>
      {Object.entries(spec?.fields ?? {}).map(([key,label])=><label key={key}>{label}<textarea maxLength={6000} required={key==="answer"} value={fact.fields[key] ?? ""} onChange={e=>setFact({...fact,fields:{...fact.fields,[key]:e.target.value}})}/></label>)}
      {replacing && <p>Saving will replace the current value “{previous.value}”.</p>}
      {error && <p role="alert">{error}</p>}
      <div className="profile-actions"><button type="button" disabled={busy} onClick={onClose}>Cancel</button>
        <button className="primary" disabled={busy || !spec || !fact.value.trim()}>{replacing ? "Confirm replacement" : "Save as verified"}</button></div>
    </form>
  </dialog>
}

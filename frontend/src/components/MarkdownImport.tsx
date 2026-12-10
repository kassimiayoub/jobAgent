import { FileText } from "lucide-react"
import { Card } from "@/components/ui/card"
import { downloadProfileFile, profileRequest } from "@/lib/profile"

type Props = {
  busy:boolean
  perform:(work:()=>Promise<void|string>,message:string)=>Promise<void>
}

export function MarkdownImport({busy,perform}:Props) {
  return <Card className="panel">
    <FileText/><h2>Import Markdown</h2>
    <p>Fill the template’s Value and detail fields. Repeat Value for additional entries. Upload a UTF-8 .md or .txt file up to 2 MiB.</p>
    <label>Choose Markdown or text file<input type="file" accept=".md,.txt" disabled={busy} onChange={event=>{
      const file = event.target.files?.[0]
      event.target.value = ""
      if (!file) return
      void perform(async()=>{
        if (file.size > 2*1024*1024) throw new Error("Maximum Markdown size is 2 MiB")
        const result = await profileRequest("/imports/markdown", {
          method:"POST", headers:{"Content-Type":"text/markdown","X-Profile-Name":encodeURIComponent(file.name)},body:file,
        })
        const counts = await result.json()
        return `${counts.proposals} staged for review · ${counts.duplicates} duplicates skipped`
      },"")
    }}/></label>
    <button disabled={busy} onClick={()=>void perform(()=>downloadProfileFile("/markdown/template","PROFILE.md"),"Template downloaded")}>Download PROFILE.md template</button>
  </Card>
}

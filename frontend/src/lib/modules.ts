import { LayoutDashboard, Compass, Layers3, FileText, Contact, Inbox, CalendarDays, Bot, Activity, SlidersHorizontal } from "lucide-react"
export const modules = [
  {path:"/", title:"Overview", icon:LayoutDashboard, group:"Workspace", phase:1, detail:"Your internship search at a glance."},
  {path:"/discovery", title:"Internship discovery", icon:Compass, group:"Workspace", phase:3, detail:"Search results will appear here after a permitted discovery source is configured."},
  {path:"/applications", title:"Applications", icon:Layers3, group:"Workspace", phase:6, detail:"Prepared applications and their status history will appear here."},
  {path:"/cv-studio", title:"CV studio", icon:FileText, group:"Workspace", phase:5, detail:"Generate and compare French and English CVs using your verified profile."},
  {path:"/profile", title:"My profile", icon:Contact, group:"Workspace", phase:2, detail:"Your verified experience, skills and application answers will be managed here."},
  {path:"/inbox", title:"Inbox", icon:Inbox, group:"Communications", phase:7, detail:"Recruiter conversations will appear here once Gmail is connected."},
  {path:"/interviews", title:"Interviews", icon:CalendarDays, group:"Communications", phase:8, detail:"Confirmed interviews and meeting details will appear here."},
  {path:"/agent", title:"AI agent", icon:Bot, group:"System", phase:9, detail:"Scheduling and agent controls are planned for the orchestration phase."},
  {path:"/activity", title:"Activity logs", icon:Activity, group:"System", phase:1, detail:"A chronological journal of workspace events."},
  {path:"/settings", title:"Settings & integrations", icon:SlidersHorizontal, group:"System", phase:7, detail:"Account connections will become available with Gmail, Calendar and Telegram in phases 7–9."}
]

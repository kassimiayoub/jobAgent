import { LayoutDashboard, Compass, Layers3, FileText, Contact, Inbox, CalendarDays, Bot, Activity, SlidersHorizontal } from "lucide-react"
export const modules = [
  {path:"/", title:"Overview", icon:LayoutDashboard, group:"Workspace", phase:1, detail:"Your internship search at a glance."},
  {path:"/discovery", title:"Internship discovery", icon:Compass, group:"Workspace", phase:3, detail:"Find internships using your verified preferences and permitted job sources."},
  {path:"/applications", title:"Applications", icon:Layers3, group:"Workspace", phase:6, detail:"Prepare packages, approve versions and track submissions."},
  {path:"/cv-studio", title:"CV studio", icon:FileText, group:"Workspace", phase:5, detail:"Generate and compare French and English CVs using your verified profile."},
  {path:"/profile", title:"My profile", icon:Contact, group:"Workspace", phase:2, detail:"Manage your verified experience, preferences and application answers."},
  {path:"/inbox", title:"Inbox", icon:Inbox, group:"Communications", phase:7, detail:"Review recruitment messages, prepare replies and approve email sends."},
  {path:"/interviews", title:"Interviews", icon:CalendarDays, group:"Communications", phase:8, detail:"Review interview plans, recruiter invitations and technical test deadlines."},
  {path:"/agent", title:"AI agent", icon:Bot, group:"System", phase:9, detail:"Manage automation schedules, review workflow runs and monitor local inference."},
  {path:"/activity", title:"Activity logs", icon:Activity, group:"System", phase:1, detail:"A chronological journal of workspace events."},
  {path:"/settings", title:"Settings & integrations", icon:SlidersHorizontal, group:"System", phase:7, detail:"Manage Gmail, Google Calendar and Telegram."}
]

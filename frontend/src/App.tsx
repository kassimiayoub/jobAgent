import { TelegramSettingsCard } from "@/pages/TelegramSettings"
import { CalendarSettingsCard, Interviews } from "@/pages/Interviews"
import { Inbox, GmailSettings } from "@/pages/Inbox"
import { Applications, ApplicationDetails } from "@/pages/Applications"
import { CVStudio } from "@/pages/CVStudio"
import { useEffect, useRef, useState } from "react"
import { Link, NavLink, useLocation } from "react-router-dom"
import { ChevronRight, PanelLeft, Moon, Sun, Monitor, Server, ChevronsUp, Menu, X, CircleHelp } from "lucide-react"
import { Card } from "@/components/ui/card"
import { modules } from "@/lib/modules"
import { useWorkspace } from "@/lib/workspace"
import { Dashboard } from "@/pages/Dashboard"
import { AgentControl } from "@/pages/AgentControl"
import { Agent, Discovery, JobDetails } from "@/pages/Discovery"
import { Profile } from "@/pages/Profile"
import { Journal } from "@/pages/Journal"

export default function App() {
  const {pathname, search} = useLocation()
  const page = modules.find(item => item.path === pathname) ?? (/^\/jobs\/[^/]+$/.test(pathname)
    ? {...modules[1], title:"Job details"} : /^\/applications\/\d+$/.test(pathname) ? {...modules[2], title:"Application details"} : undefined)
  const {health,journal} = useWorkspace()
  const [collapsed,setCollapsed] = useState(false)
  const [mobile,setMobile] = useState(false)
  const menu = useRef<HTMLButtonElement>(null)
  const sidebar = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!mobile) return
    sidebar.current?.querySelector<HTMLElement>("a")?.focus()
    function keydown(event: KeyboardEvent) {
      if (event.key === "Tab") {
        const links = sidebar.current?.querySelectorAll<HTMLAnchorElement>("a")
        const first = links?.[0]
        const last = links?.[links.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          menu.current?.focus()
        } else if (event.shiftKey && document.activeElement === menu.current) {
          event.preventDefault()
          last?.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          menu.current?.focus()
        } else if (!event.shiftKey && document.activeElement === menu.current) {
          event.preventDefault()
          first?.focus()
        }
      }
      if (event.key === "Escape") {
        setMobile(false)
        menu.current?.focus()
      }
    }
    window.addEventListener("keydown", keydown)
    return () => window.removeEventListener("keydown", keydown)
  }, [mobile])
  const [dark,setDark] = useState(() => (localStorage.getItem("theme") ?? (window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark")
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light"
    localStorage.setItem("theme", dark ? "dark" : "light")
  }, [dark])
  useEffect(() => { document.title = (page?.title ?? "Page unavailable") + " · JobAgent" }, [page?.title])
  const connected = health.isSuccess && health.data.status === "ready"
  const status = connected ? "Backend connected" : health.isPending ? "Checking connection" : "Backend unavailable"
  return <div className={'shell '+(collapsed ? 'compact ' : '')+(mobile ? 'open' : '')}>
    <a className="skip" href="#main">Skip navigation</a>
    {mobile && <button className="overlay" tabIndex={-1} aria-label="Close navigation" onClick={() => {setMobile(false); menu.current?.focus()}}/>}
    <aside ref={sidebar} id="workspace-navigation"><Link to="/" className="brand" aria-label="JobAgent overview" onClick={() => setMobile(false)}><span className="logo"><ChevronsUp size={27}/></span><b>JobAgent</b></Link>
      <nav aria-label="Main navigation">{["Workspace","Communications","System"].map(group => <section key={group}><h2>{group}</h2>{modules.filter(m => m.group === group).map(m => <NavLink key={m.path} to={m.path} end title={m.title} aria-label={m.title} onClick={() => setMobile(false)}><m.icon size={18}/><span>{m.title}</span></NavLink>)}</section>)}</nav>
      <div className="local"><Monitor size={18}/><div><b>Local workspace</b><small>Personal environment</small></div></div>
    </aside>
    <div className="body"><div className="bar"><button className="desktop" aria-label="Toggle sidebar" aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}><PanelLeft size={18}/></button>
      <button ref={menu} className="mobile" aria-controls="workspace-navigation" aria-label="Toggle navigation" aria-expanded={mobile} onClick={() => setMobile(!mobile)}>{mobile ? <X/> : <Menu/>}</button><span>Workspace</span><ChevronRight size={14}/><strong>{page?.title ?? "Page unavailable"}</strong><button className="theme" disabled={mobile} onClick={() => setDark(!dark)} aria-label={'Use '+(dark?'light':'dark')+' theme'}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button></div>
    <main id="main" tabIndex={-1} inert={mobile}><div className={pathname === "/" ? "heading overview-heading" : "heading"}><div>{pathname !== "/" && !/^\/jobs\/\d+$/.test(pathname) && <><h1>{page?.title ?? "Page unavailable"}</h1><p>{page?.detail ?? "This workspace route could not be found."}</p></>}</div><span role="status" className={'connection '+(connected?'online':'')}><i/>{status}</span></div>
    {pathname === "/" ? <Dashboard entries={journal.data ?? []} loading={journal.isPending} error={journal.isError} connected={connected}/> : pathname === "/inbox" ? <Inbox/> : pathname === "/settings" ? <div className="settings-grid profile"><GmailSettings/><CalendarSettingsCard/><TelegramSettingsCard/><Agent settings/></div> : pathname === "/interviews" ? <Interviews/> : pathname === "/applications" ? <Applications/> : /^\/applications\/\d+$/.test(pathname) ? <ApplicationDetails key={pathname} id={pathname.split("/")[2]}/> : pathname === "/cv-studio" ? <CVStudio key={search}/> : pathname === "/agent" ? <AgentControl inference={<Agent/>}/> : pathname === "/discovery" ? <Discovery/> : /^\/jobs\/\d+$/.test(pathname) ? <JobDetails key={pathname} id={pathname.split("/")[2]}/> : pathname === "/activity" ? <Journal/> : pathname === "/profile" ? <Profile/> :
      <Card className="panel placeholder">{page ? <page.icon size={32}/> : <CircleHelp/>}<h2>{page ? "Planned for Phase "+page.phase : "Unknown route"}</h2><Link to="/">Return to overview →</Link></Card>}
    <footer><Server size={14}/> Local workspace <span>JobAgent · v0.1</span></footer></main></div>
  </div>
}

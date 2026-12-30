import { NavLink } from 'react-router-dom'
import { AudioLines } from 'lucide-react'
import { destinations } from './destinations'

export function Brand() {
  return <NavLink aria-label="InterviewOS home" to="/" className="flex gap-2.5 items-center font-bold tracking-tight text-lg text-zinc-100">
    <span className="grid size-9 place-items-center rounded-xl bg-indigo-600 text-white"><AudioLines size={22}/></span>
    <span className="hidden min-[370px]:inline">InterviewOS</span>
  </NavLink>
}

export function Navigation() {
  return <nav aria-label="Workspace" className="flex md:flex-col md:gap-1 justify-around">
    {destinations.map(({ name, to, icon: Icon }) =>
      <NavLink key={to} end to={to} className="workspace-link">
        <Icon size={18} strokeWidth={1.8}/>{name}
      </NavLink>)}
  </nav>
}

export function Sidebar() {
  return <aside className="hidden md:flex flex-col w-52 lg:w-60 bg-zinc-900 border-r border-zinc-800 px-4">
    <div className="flex h-20 items-center px-2"><Brand/></div>
    <p className="px-3 mt-7 mb-3 text-[10px] font-bold uppercase tracking-[.16em] text-zinc-500">Workspace</p>
    <Navigation/>
  </aside>
}

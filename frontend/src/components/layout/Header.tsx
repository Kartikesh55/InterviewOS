import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Monitor, Moon, Search, Sun, X } from 'lucide-react'
import { Brand } from './Sidebar'
import { destinations } from './destinations'
import { useHealthCheck } from '../../hooks/useHealthCheck'

const modes = ['system', 'light', 'dark']
export function Header() {
  const { pathname } = useLocation()
  const { health, refresh, loading } = useHealthCheck(30000)
  const [mode, setMode] = useState(document.documentElement.dataset.mode || 'system')
  const dialog = useRef<HTMLDialogElement>(null)
  const [query, setQuery] = useState('')
  const matches = destinations.filter(item => item.name.toLowerCase().includes(query.trim().toLowerCase()))
  const current = destinations.find(d => d.to === pathname)?.name ??
    (pathname.endsWith('/room') ? 'Interview room' : pathname.endsWith('/report') ? 'Report' : 'Workspace')

  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: dark)')
    const apply = () => {
      document.documentElement.dataset.theme = mode === 'system' ? (media.matches ? 'dark' : 'light') : mode
      document.documentElement.dataset.mode = mode
    }
    apply()
    try { localStorage.setItem('interviewos.theme', mode) } catch { /* Private browsing */ }
    media.addEventListener('change', apply)
    return () => media.removeEventListener('change', apply)
  }, [mode])

  useEffect(() => {
    function open(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        dialog.current?.showModal()
      }
    }
    window.addEventListener('keydown', open)
    return () => window.removeEventListener('keydown', open)
  }, [])

  return <header className="flex items-center gap-3 sm:gap-5 justify-between border-b border-zinc-800 bg-zinc-900 px-4 sm:px-7 h-16 md:h-18 shrink-0">
    <div className="md:hidden"><Brand/></div>
    <div className="hidden md:block text-sm font-semibold">{current}</div>
    <div className="flex items-center gap-2 sm:gap-4">
      <button onClick={refresh} title="Refresh connection" className="hidden sm:flex items-center gap-2 text-xs text-zinc-400">
        <span className={health?.status === 'UP' ? 'size-2 rounded-full bg-emerald-500' : 'size-2 rounded-full bg-rose-400'}/>
        {loading ? 'Checking' : health?.status === 'UP' ? 'Connected' : 'Offline'}
      </button>
      <button onClick={() => dialog.current?.showModal()} aria-label="Quick navigation" className="flex items-center gap-2 p-2 text-zinc-400 hover:text-zinc-100">
        <Search size={17}/><kbd className="hidden lg:inline text-xs border border-zinc-800 rounded px-1.5">Ctrl K</kbd>
      </button>
      <div role="group" aria-label="Appearance" className="flex rounded-xl p-1 bg-zinc-950 border border-zinc-800">
        {[Monitor, Sun, Moon].map((Icon, i) => <button key={modes[i]} title={modes[i] + ' theme'} aria-label={modes[i] + ' theme'}
          aria-pressed={mode === modes[i]} onClick={() => setMode(modes[i])}
          className="p-2 rounded-lg text-zinc-400 hover:text-zinc-100 aria-pressed:bg-zinc-900 aria-pressed:text-indigo-300 aria-pressed:shadow-sm"><Icon size={15}/></button>)}
      </div>
    </div>
    <dialog ref={dialog} onClose={() => setQuery('')} aria-label="Quick navigation" className="m-auto w-[min(92vw,440px)] rounded-2xl border border-zinc-800 bg-zinc-900 text-zinc-100 p-4 backdrop:bg-black/50">
      <div className="flex gap-3 items-center border-b border-zinc-800 pb-3 mb-2">
        <Search size={17}/>
        <input aria-label="Find a page" placeholder="Find a page…" className="min-w-0 flex-1 p-2 text-sm" value={query} onChange={e => setQuery(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); dialog.current?.querySelector('a')?.click() } }}/>
        <button aria-label="Close" onClick={() => dialog.current?.close()}><X size={18}/></button>
      </div>
      {matches.map(({name,to,icon:Icon}) => <Link key={to} to={to} onClick={() => dialog.current?.close()} className="flex gap-3 p-3 text-sm rounded-lg hover:bg-zinc-800"><Icon size={18}/>{name}</Link>)}
      {!matches.length && <p className="p-3 text-sm">No pages found.</p>}
    </dialog>
  </header>
}

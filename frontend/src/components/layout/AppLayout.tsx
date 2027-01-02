import { Outlet, useLocation } from 'react-router-dom'
import { Sidebar, Navigation } from './Sidebar'
import { Header } from './Header'

export function AppLayout() {
  const { pathname } = useLocation()
  return <div className="flex h-dvh text-zinc-100">
    <Sidebar />
    <div className="flex-1 flex flex-col min-w-0">
      <Header />
      <main key={pathname} className="flex-1 overflow-y-auto p-4 sm:p-7 lg:p-10">
        <div className={pathname.endsWith("/room") ? "max-w-screen-2xl mx-auto" : "max-w-6xl mx-auto"}><Outlet /></div>
      </main>
      <div className="md:hidden bg-zinc-900 border-t border-zinc-800 pt-1 pb-[max(.35rem,env(safe-area-inset-bottom))]"><Navigation/></div>
    </div>
  </div>
}

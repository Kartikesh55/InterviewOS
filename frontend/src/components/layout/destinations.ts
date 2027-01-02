import { CodeXml, ChartNoAxesCombined, History, LayoutGrid, Plus } from 'lucide-react'

export const destinations = [
  { name: 'Overview', to: '/', icon: LayoutGrid },
  { name: 'New interview', to: '/interviews/new', icon: Plus },
  { name: 'Coding', to: '/coding', icon: CodeXml },
  { name: 'History', to: '/interviews', icon: History },
  { name: 'Analytics', to: '/analytics', icon: ChartNoAxesCombined },
]

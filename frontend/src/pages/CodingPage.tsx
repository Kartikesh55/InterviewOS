import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ProblemExamples } from '../components/ProblemExamples'
import { CodeXml, ArrowRight } from 'lucide-react'
import { catalog, type Problem } from '../services/coding'
import api from '../services/api'
import { extractApiError } from '../services/interviewApi'

export function CodingPage() {
  const navigate = useNavigate()
  const [items, setItems] = useState<Problem[]>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    catalog().then(setItems).catch(e => setError(extractApiError(e)))
  }, [])
  async function start(key: string) {
    setBusy(true)
    try {
      const { data } = await api.post('/api/coding/' + key + '/start')
      navigate('/interviews/' + data.id + '/room')
    } catch (e) {
      setBusy(false)
      setError(extractApiError(e))
    }
  }
  return <div className="space-y-6">
    <h1 className="text-3xl font-bold tracking-tight">Live coding</h1>
    <p className="max-w-2xl text-sm leading-6 text-zinc-400">Solve a problem in Java, C, C++, Python, Go, Rust, Ruby, JavaScript or TypeScript. Submit code only and get efficiency tips. Aim for 30 minutes. You can keep working after the timer ends.</p>
    {error && <p role="alert" className="text-rose-400">{error}</p>}
    {!items && !error && <p>Loading problems…</p>}
    <div className="grid gap-4 lg:grid-cols-3">
      {items?.map(item => <section key={item.key} className="rounded-2xl border border-zinc-800 bg-zinc-900 p-6 flex flex-col gap-4">
        <div className="flex justify-between text-indigo-300 text-xs font-semibold"><CodeXml/>{item.difficulty}</div>
        <h2 className="font-bold text-lg">{item.title}</h2>
        <p className="flex-1 text-sm leading-6 text-zinc-400">{item.prompt.slice(item.title.length + 2)}</p>
        <ProblemExamples examples={item.examples.slice(0, 1)} />
        <button disabled={busy} onClick={() => start(item.key)} className="flex items-center justify-between rounded-xl bg-indigo-600 p-3 text-sm font-semibold text-white disabled:opacity-60">Start interview <ArrowRight size={16}/></button>
      </section>)}
    </div>
  </div>
}

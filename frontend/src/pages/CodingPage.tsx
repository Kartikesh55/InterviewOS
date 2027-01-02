import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, CodeXml } from 'lucide-react'
import api from '../services/api'
import { extractApiError } from '../services/interviewApi'

const stages = [
  ['Beginner', 'Work through a short problem and check boundary cases.'],
  ['Intermediate', 'Recognize a pattern and avoid unnecessary work.'],
  ['Advanced', 'Choose an efficient algorithm for a more complex problem.'],
]

export function CodingPage() {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function start() {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/api/coding/start')
      navigate('/interviews/' + data.id + '/room')
    } catch (e) {
      setBusy(false)
      setError(extractApiError(e))
    }
  }

  return <section className="mx-auto max-w-3xl space-y-6 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6 sm:p-9">
    <CodeXml className="text-indigo-300" size={32}/>
    <h1 className="text-3xl font-bold tracking-tight">Live coding interview</h1>
    <p className="text-sm leading-6 text-zinc-300">Three randomly selected questions, one at a time. Aim for 30 minutes across the round. You can keep working after the timer ends.</p>
    <ol className="divide-y divide-zinc-800 rounded-xl border border-zinc-800">
      {stages.map(([title, detail], index) => <li key={title} className="flex gap-4 p-4">
        <span className="font-mono text-sm text-indigo-300">0{index + 1}</span>
        <div><h2 className="font-semibold">{title}</h2>
          <p className="mt-1 text-sm text-zinc-400">{detail}</p></div>
      </li>)}
    </ol>
    <p className="text-sm leading-6 text-zinc-400">Run tests and submit code only. Each submission gets a correctness score and efficiency feedback before you move on.</p>
    {error && <p role="alert" className="text-rose-400">{error}</p>}
    <button type="button" disabled={busy} onClick={start} className="inline-flex items-center gap-3 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-60">
      {busy ? 'Preparing questions...' : 'Start interview'} <ArrowRight size={16}/>
    </button>
  </section>
}

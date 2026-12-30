import React from 'react'
import { Link } from 'react-router-dom'
import { Play } from 'lucide-react'
import { StatusBadge } from '../components/common/StatusBadge'
import { useHealthCheck } from '../hooks/useHealthCheck'
import { useNavigate } from 'react-router-dom'
import { extractApiError, generateInterviewQuestions, listInterviews, type InterviewPage } from '../services/interviewApi'

export function DashboardPage({ history = false }: { history?: boolean }) {
  const { health, loading } = useHealthCheck()
  const navigate = useNavigate()
  const [offset, setOffset] = React.useState(0)
  const [retry, setRetry] = React.useState(0)
  const [page, setPage] = React.useState<InterviewPage>()
  const [error, setError] = React.useState('')
  const [busy, setBusy] = React.useState('')
  const limit = history ? 10 : 5

  React.useEffect(() => {
    let active = true
    listInterviews(offset, limit).then(
      result => { if (active) setPage(result) },
      reason => { if (active) setError(extractApiError(reason)) },
    )
    return () => { active = false }
  }, [offset, limit, retry])

  function reload(next: number) {
    setPage(undefined)
    setError('')
    setOffset(next)
    setRetry(value => value + 1)
  }

  async function prepare(id: string) {
    setBusy(id)
    setError('')
    try {
      await generateInterviewQuestions(id)
      navigate('/interviews/' + id + '/room')
    } catch (reason) {
      setError(extractApiError(reason))
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Welcome & Action Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-100 flex items-center gap-2.5">
            {history ? 'Interview history' : 'Technical Interview Dashboard'}
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Continue a practice session or review feedback from a completed interview.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            to="/interviews/new"
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-lg shadow-indigo-600/20 transition-all duration-150 active:scale-95"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            <span>Start New Interview</span>
          </Link>
        </div>
      </div>


      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {[
          ['Total sessions', page?.total],
          ['In progress', page?.inProgress],
          ['Completed', page?.completed],
          ['Backend', loading ? '...' : health?.status === 'UP' ? 'Online' : 'Offline'],
        ].map(([label, value]) => (
          <div key={label} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
            <div className="text-xs text-zinc-400">{label}</div>
            <div className="mt-2 text-xl font-semibold text-zinc-100">{value ?? '—'}</div>
          </div>
        ))}
      </div>
      <section className="rounded-xl border border-zinc-800 bg-zinc-900/60 text-sm text-zinc-200">
        <header className="flex justify-between p-5">
          <h2 className="font-semibold">{history ? 'All sessions' : 'Recent sessions'}</h2>
          {!history && <Link className="text-indigo-300" to="/interviews">View all</Link>}
        </header>
        {error && <div role="alert" className="p-5 text-rose-300">{error}
          <button className="ml-3 underline" onClick={() => reload(offset)}>Refresh</button>
        </div>}
        {!page && !error && <p role="status" className="p-5">Loading sessions...</p>}
        {page?.total === 0 && <p className="p-5 text-zinc-400">Your first interview will appear here once you create it.</p>}
        {page?.items.map(item => {
          const done = item.status === 'COMPLETED'
          return (
            <div key={item.id} className="flex flex-wrap items-center gap-4 border-t border-zinc-800 p-5">
              <div className="min-w-0 flex-auto">
                <h3 className="break-words font-medium">{item.targetRole}</h3>
                <p className="mt-1 text-xs text-zinc-400">{item.difficulty} · {new Date(item.createdAt).toLocaleString()}</p>
              </div>
              <StatusBadge status={item.status} />
              {item.status === 'CREATED' && !item.hasQuestions ? (
                <button className="text-indigo-300 disabled:opacity-60" disabled={!!busy} onClick={() => prepare(item.id)}>
                  {busy === item.id ? 'Generating...' : 'Generate questions'}
                </button>
              ) : (
                <Link className="text-indigo-300 hover:underline" to={'/interviews/' + item.id + (done ? '/report' : '/room')}>
                  {done ? 'View report' : item.status === 'CREATED' ? 'Start' : 'Resume'}
                </Link>
              )}
            </div>
          )
        })}
        {history && page && page.total > limit && (
          <footer className="flex justify-between border-t border-zinc-800 p-5">
            <button disabled={!offset || !!busy} className="disabled:opacity-40" onClick={() => reload(offset - limit)}>Previous</button>
            <span>{offset + 1}–{offset + page.items.length} of {page.total}</span>
            <button disabled={offset + limit >= page.total || !!busy} className="disabled:opacity-40" onClick={() => reload(offset + limit)}>Next</button>
          </footer>
        )}
      </section>
    </div>
  )
}

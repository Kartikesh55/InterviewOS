import React from 'react'
import { Link } from 'react-router-dom'
import { CodeXml, ArrowRight, Layers, Clock3, CircleCheck, Plus, BriefcaseBusiness } from 'lucide-react'
import { StatusBadge } from '../components/common/StatusBadge'
import { useNavigate } from 'react-router-dom'
import { extractApiError, generateInterviewQuestions, listInterviews, type InterviewPage } from '../services/interviewApi'

export function DashboardPage({ history = false }: { history?: boolean }) {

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
    <div className="space-y-5 sm:space-y-6">
      <section className="relative isolate overflow-hidden rounded-2xl bg-[#252558] px-6 py-7 text-white sm:px-9 sm:py-9">
        <svg aria-hidden="true" viewBox="0 0 600 240" preserveAspectRatio="xMaxYMid slice" className="absolute inset-y-0 right-0 -z-10 h-full w-full max-w-[600px] opacity-30 lg:opacity-100 [mask-image:linear-gradient(to_right,transparent,black_20%)]">
          <defs>
            <linearGradient id="sky" x2="0" y2="1"><stop stopColor="#5147bb"/><stop offset="1" stopColor="#f0aab6"/></linearGradient>
            <linearGradient id="fade"><stop stopColor="#252558"/><stop offset=".8" stopColor="#252558" stopOpacity="0"/></linearGradient>
          </defs>
          <path fill="url(#sky)" d="M0 0H600V240H0Z"/>
          <circle cx="454" cy="103" r="61" fill="#ffd6ad"/>
          <path fill="#8b78d6" d="M0 200L190 134 240 150 360 70 438 138 520 91 600 132V240H0Z"/>
          <path fill="#6059bd" d="M0 214L246 128 337 164 404 121 460 156 555 72 600 103V240H0Z"/>
          <path fill="#423d93" d="M0 201L217 103 410 190 520 143 600 157V240H0Z"/>
          <path fill="#292963" d="M0 240L264 166 378 205 488 182 600 115V240Z"/>
          <path fill="url(#fade)" d="M0 0H600V240H0Z"/>
        </svg>
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">{history ? 'Interview history' : 'Practice dashboard'}</h1>
        <p className="mt-2 max-w-xs text-sm leading-6 text-[#e0e1ff]">{history ? 'Resume a session or revisit your feedback.' : 'Answer technical questions about a role or your resume, or start a live coding round.'}</p>
        <div className="mt-5 flex flex-wrap gap-2">
        <Link to="/interviews/new" className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2.5 text-sm font-bold text-[#29265e] hover:bg-[#eeecff]">
          <Plus size={17}/>Technical interview
        </Link>
        {!history && <Link to="/coding" className="inline-flex items-center gap-2 rounded-lg border border-white/40 bg-black/15 px-4 py-2.5 text-sm font-bold text-white hover:bg-black/25">
          <CodeXml size={18}/>Live coding interview
        </Link>}
        </div>
      </section>
      <div className="grid grid-cols-3 gap-2 sm:gap-5">
        {([
          ['Sessions', page?.total, Layers, 'text-indigo-400 bg-indigo-500/10'],
          ['In progress', page?.inProgress, Clock3, 'text-amber-400 bg-amber-500/10'],
          ['Completed', page?.completed, CircleCheck, 'text-emerald-400 bg-emerald-500/10'],
        ] as const).map(([label,value,Icon,color]) => (
          <div key={label} className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-4 rounded-xl border border-zinc-800 bg-zinc-900/60 p-3 sm:p-5">
            <span className={'w-fit rounded-xl p-2 sm:p-3 ' + color}><Icon size={19}/></span>
            <div><div className="text-[11px] sm:text-sm font-medium text-zinc-400">{label}</div>
              <div className="text-2xl font-bold tabular-nums">{value ?? '—'}</div></div>
          </div>
        ))}
      </div>
      <section className="rounded-xl border border-zinc-800 bg-zinc-900/60 text-sm text-zinc-200">
        <header className="flex justify-between p-5">
          <h2 className="font-semibold">{history ? 'All sessions' : 'Recent sessions'}</h2>
          {!history && <Link className="flex items-center gap-2 font-semibold text-indigo-300" to="/interviews">View all <ArrowRight size={15}/></Link>}
        </header>
        {error && <div role="alert" className="p-5 text-rose-300">{error}
          <button className="ml-3 underline" onClick={() => reload(offset)}>Refresh</button>
        </div>}
        {!page && !error && <p role="status" className="p-5">Loading sessions...</p>}
        {page?.total === 0 && <p className="p-5 text-zinc-400">Your first interview will appear here once you create it.</p>}
        {page?.items.map(item => {
          const done = item.status === 'COMPLETED'
          return (
            <div key={item.id} className="flex flex-wrap items-center gap-3 border-t border-zinc-800 p-5 hover:bg-zinc-950">
              <BriefcaseBusiness size={18} className="hidden sm:block text-zinc-400"/>
              <div className="min-w-0 basis-full sm:basis-0 grow">
                <h3 className="break-words font-medium">{item.targetRole}</h3>
                <p className="mt-1 text-xs text-zinc-400"><span className="capitalize">{item.targetRole === 'Live coding - progressive round' ? 'Mixed' : item.difficulty.toLowerCase()}</span> · {item.numberOfQuestions} {item.numberOfQuestions === 1 ? 'question' : 'questions'} · {new Date(item.createdAt).toLocaleString(undefined, {month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'})}</p>
              </div>
              <StatusBadge status={item.status} label={done ? 'Completed' : item.status === 'CREATED' ? 'Created' : 'In progress'} />
              {item.status === 'CREATED' && !item.hasQuestions ? (
                <button className="text-indigo-300 disabled:opacity-60" disabled={!!busy} onClick={() => prepare(item.id)}>
                  {busy === item.id ? 'Generating...' : 'Generate questions'}
                </button>
              ) : (
                <Link className="ml-auto text-indigo-300 font-semibold hover:underline" to={'/interviews/' + item.id + (done ? '/report' : '/room')}>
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

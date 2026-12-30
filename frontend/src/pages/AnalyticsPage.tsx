import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Target } from 'lucide-react'
import { apiClient } from '../services/api'
import type { Difficulty } from '../types'

interface Summary {
  average: number | null
  technicalAccuracy: number | null
  clarity: number | null
  completeness: number | null
  depth: number | null
  sessions: {
    id: string
    targetRole: string
    difficulty: Difficulty
    createdAt: string
    score: number
    answers: number
  }[]
  topics: { concept: string; sessions: number; interviewId: string }[]
}

const skills = [
  ['technicalAccuracy', 'Technical accuracy', 'Check each technical claim against a concrete example.'],
  ['completeness', 'Completeness', 'Break the question into parts and explicitly address each one.'],
  ['clarity', 'Clarity', 'Lead with a one-sentence answer, then walk through an example.'],
  ['depth', 'Depth', 'Explain a trade-off and describe what happens in a failure case.'],
] as const

const panel = 'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5 sm:p-6'
const report = (id: string) => '/interviews/' + id + '/report'
const date = (value: string) => new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })

export function AnalyticsPage() {
  const [difficulty, setDifficulty] = useState('')
  return (
    <div className="space-y-6 text-sm text-zinc-400">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-100">Performance analytics</h1>
          <p className="mt-1">Your 10 most recent completed interviews with scored answers.</p>
        </div>
        <select aria-label="Difficulty" value={difficulty} onChange={e => setDifficulty(e.target.value)}
          className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-zinc-200">
          <option value="">All difficulties</option>
          <option value="BEGINNER">Beginner</option>
          <option value="INTERMEDIATE">Intermediate</option>
          <option value="ADVANCED">Advanced</option>
        </select>
      </div>
      <Results key={difficulty} difficulty={difficulty} />
    </div>
  )
}

function Results({ difficulty }: { difficulty: string }) {
  const [data, setData] = useState<Summary>()
  const [failed, setFailed] = useState(false)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    apiClient.get<Summary>('/api/interviews/analytics', {
      params: { difficulty: difficulty || undefined }, signal: controller.signal,
    }).then(response => setData(response.data)).catch(() => {
      if (!controller.signal.aborted) setFailed(true)
    })
    return () => controller.abort()
  }, [difficulty, attempt])

  if (failed) return <div role="alert" className={panel}>Couldn’t load scores. <button className="text-indigo-300" onClick={() => { setFailed(false); retry(attempt + 1) }}>Try again</button></div>
  if (!data) return <p role="status">Loading scores…</p>
  const { sessions, topics } = data
  if (!sessions.length) return (
    <section className={panel}>
      <h2 className="mb-2 font-semibold text-zinc-100">No scored interviews yet{difficulty && ' at this difficulty'}</h2>
      <p>Complete an interview with an evaluated answer to see your results.</p>
      <Link to="/interviews/new" className="mt-4 inline-block text-indigo-300">Start an interview →</Link>
    </section>
  )

  const count = sessions.reduce((sum, item) => sum + item.answers, 0)
  const focus = skills.filter(([key]) => data[key] != null)
    .sort(([a], [b]) => Number(data[a]) - Number(data[b]))[0]
  const delta = sessions.length > 1 ? Math.round((sessions[0].score - sessions[1].score) * 100) / 100 : null
  return (
    <>
      <div className="grid gap-5 lg:grid-cols-2">
        <section className={panel + ' bg-gradient-to-br from-indigo-950/40 to-transparent'}>
          <h2 className="font-semibold text-zinc-200">Average answer score</h2>
          <div className="my-3 flex items-baseline gap-2">
            <strong className="text-4xl tracking-tight text-zinc-100">{data.average?.toFixed(2)}</strong> / 10
          </div>
          <p>{count} scored {count === 1 ? 'answer' : 'answers'} across {sessions.length} {sessions.length === 1 ? 'interview' : 'interviews'}</p>
          <div className="mt-5 flex h-32 items-end gap-2 border-b border-zinc-700 bg-[linear-gradient(to_top,transparent_49%,#ffffff0d_50%,transparent_51%)]">
            {[...sessions].reverse().map(item => (
              <Link key={item.id} to={report(item.id)} title={item.targetRole + ' · ' + date(item.createdAt)}
                aria-label={item.targetRole + ' ' + date(item.createdAt) + ' score ' + item.score}
                className="group flex h-full min-w-0 flex-1 flex-col justify-end items-center">
                <span className="text-[10px] tabular-nums text-indigo-200 sm:text-xs">{item.score.toFixed(2)}</span>
                <div className="mt-1 min-h-px w-full max-w-14 rounded-t-md bg-gradient-to-t from-indigo-700 to-indigo-400 group-hover:brightness-125"
                  style={{ height: item.score * 10 + 'px' }} />
              </Link>
            ))}
          </div>
          <div className="mt-2 flex justify-between text-xs">
            <span>{date(sessions[sessions.length - 1].createdAt)}</span>
            {delta !== null && <span>{date(sessions[0].createdAt)}</span>}
          </div>
          <p className="mt-3 text-xs">{delta === null ? 'Complete another interview to compare scores.' :
            'Latest interview vs previous: ' + (delta > 0 ? '+' : '') + delta.toFixed(2) + ' points'}</p>
        </section>
        <section className={panel}>
          <h2 className="font-semibold text-zinc-100">Competency breakdown</h2>
          <p className="mt-1 text-xs">Average per scored answer, out of 10</p>
          {skills.map(([key, label]) => (
            <div className="mt-5" key={key}>
              <div className="mb-2 flex justify-between text-zinc-300">
                {label}<span className="font-mono">{data[key]?.toFixed(2) ?? '—'}</span>
              </div>
              <div className="h-2 rounded-full bg-zinc-800">
                <div className="h-full rounded-full bg-teal-400" style={{ width: (data[key] ?? 0) * 10 + '%' }} />
              </div>
            </div>
          ))}
        </section>
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <section className={panel}>
          <h2 className="flex items-center gap-2 font-semibold text-zinc-100"><Target size={17} className="text-indigo-300" />Practice priorities</h2>
          {focus && <p className="my-4 rounded-lg bg-indigo-400/10 p-3 leading-relaxed text-indigo-100"><strong>{focus[1]}</strong> · {focus[2]}</p>}
          <p className="mb-2 text-xs">Missed concepts by interview count · Open the latest example</p>
          {!topics.length && <p className="mt-4">No missed concepts recorded.</p>}
          {topics.map(topic => (
            <Link key={topic.concept} to={report(topic.interviewId)} className="flex items-center gap-3 border-t border-zinc-800 py-3 text-zinc-300 hover:text-indigo-300">
              <span className="min-w-0 flex-1 break-words">{topic.concept}</span>
              <span className={topic.sessions > 1 ? 'text-amber-300' : 'text-zinc-400'}>{topic.sessions}×</span>
              <ArrowUpRight size={15} />
            </Link>
          ))}
        </section>
        <section className={panel}>
          <h2 className="font-semibold text-zinc-100">Interview scores</h2>
          <p className="mb-4 mt-1 text-xs">Newest first · Select a session to review its answers</p>
          {sessions.map(item => (
            <Link key={item.id} to={report(item.id)} className="flex items-center gap-3 border-t border-zinc-800 py-4 text-zinc-200 hover:text-indigo-300">
              <div className="min-w-0 flex-1 break-words">{item.targetRole}
                <div className="mt-1 text-xs text-zinc-400">{date(item.createdAt)} · {item.difficulty.toLowerCase()}</div>
              </div>
              <span className="font-mono">{item.score.toFixed(2)}</span><ArrowUpRight size={16} />
            </Link>
          ))}
        </section>
      </div>
    </>
  )
}

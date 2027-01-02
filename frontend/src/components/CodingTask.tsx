import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { catalog, checkSolution, type Problem } from '../services/coding'

const Editor = lazy(() => import('./CodeEditor'))
const starters = {
  javascript: 'function solve(nums) {\n  // Write your solution here\n  return 0\n}',
  typescript: 'function solve(nums: number[]): number {\n  // Write your solution here\n  return 0\n}',
}
const button = 'rounded-lg border border-zinc-700 px-3 py-2 text-sm disabled:opacity-50'
type Language = keyof typeof starters

function Timer({ start }: { start: string }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])
  const left = Math.ceil((Date.parse(start) + 1800000 - now) / 1000)
  return <span className="font-mono text-sm text-indigo-300">{left > 0 ?
    Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0') + ' left' : 'Overtime · keep going'}</span>
}

export function CodingTask({ problemKey, start, draftKey, disabled, onReady }: {
  problemKey: string; start: string; draftKey: string; disabled: boolean; onReady: (value: string) => void
}) {
  const [problem, setProblem] = useState<Problem>()
  const [draft, setDraft] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(draftKey) || 'null') ?? {} } catch { return {} }
  })
  const language: Language = draft.language === 'typescript' ? 'typescript' : 'javascript'
  const code: string = draft[language] ?? starters[language]
  const hints: number = draft.hints ?? 0
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState<Awaited<ReturnType<typeof checkSolution>>>()
  const controller = useRef<AbortController | null>(null)
  useEffect(() => {
    catalog().then(items => {
      const match = items.find(item => item.key === problemKey)
      if (match) setProblem(match)
      else setError('This problem is no longer available.')
    }).catch(() => setError('Cannot load test cases. Refresh to try again.'))
    return () => controller.current?.abort()
  }, [problemKey])
  useEffect(() => {
    try { sessionStorage.setItem(draftKey, JSON.stringify(draft)) } catch { /* Optional cache */ }
  }, [draft, draftKey])

  function update(patch: Record<string, string | number>) {
    setDraft((old: object) => ({ ...old, ...patch }))
    controller.current?.abort()
    setRunning(false)
    setResults(undefined)
    onReady('')
    if (problem) setError('')
  }

  async function run() {
    if (!problem) return
    setError('')
    setRunning(true)
    setResults(undefined)
    onReady('')
    const request = new AbortController()
    controller.current = request
    try {
      const result = await checkSolution(problem, code, language, request.signal)
      if (request.signal.aborted) return
      setResults(result)
      onReady([language, code, 'Practice results: ' + result.summary, 'Hints used: ' + hints].join('\n'))
    } catch (e) {
      if (!request.signal.aborted) setError(e instanceof Error ? e.message : 'Execution failed.')
    } finally {
      if (!request.signal.aborted) setRunning(false)
    }
  }
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <select aria-label="Programming language" className={button + ' bg-zinc-900'} value={language} disabled={disabled || running}
        onChange={e => update({language: e.target.value})}>
        <option value="javascript">JavaScript</option><option value="typescript">TypeScript</option>
      </select>
      <Timer start={start}/>
      <button type="button" className={button} disabled={!problem || disabled || running || hints >= problem.hints.length}
        onClick={() => update({ hints: hints + 1 })}>Hint {hints}/{problem?.hints.length ?? 2}</button>
    </div>
    {problem?.hints.slice(0, hints).map(h => <p key={h} className="text-sm text-amber-300">{h}</p>)}
    <div className="overflow-hidden rounded-xl border border-zinc-700">
      <Suspense fallback={<p>Loading editor…</p>}>
        <Editor language={language} value={code} disabled={disabled || running} change={value => update({ [language]: value })}/>
      </Suspense>
    </div>
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" disabled={!problem || running || disabled || !code.trim()} onClick={run}
        className={button + ' font-semibold text-indigo-300'}>{running ? 'Running…' : 'Run tests'}</button>
      <span role="status" className="text-sm text-zinc-300">{results?.summary ?? 'Run your solution before submitting.'}</span>
    </div>
    {error && <p role="alert" className="break-words text-rose-400">{error}</p>}
    {problem?.examples.map(([input,expected], i) => <p key={i} className="font-mono text-xs text-zinc-400">
      solve({JSON.stringify(input)}) → {expected}
      {results && <span className={results.examples[i] === expected ? 'text-emerald-400' : 'text-rose-400'}> · Got {results.examples[i] ?? 'invalid return value'}</span>}
    </p>)}
    <p className="text-xs leading-relaxed text-zinc-400">Return an integer. TypeScript types are stripped without type checking. Tests run locally. Submitting saves your code and explanation and sends them to the configured AI provider.</p>
  </div>
}

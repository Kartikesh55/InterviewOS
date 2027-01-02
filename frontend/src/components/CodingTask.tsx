import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { ProblemExamples } from './ProblemExamples'
import { catalog, checkSolution, type Problem, type Solution } from '../services/coding'

const Editor = lazy(() => import('./CodeEditor'))
const starters = {
  java: 'static int solve(int[] nums) {\n    return 0;\n}',
  c: 'int solve(int nums[], int n) {\n    return 0;\n}',
  cpp: 'int solve(vector<int>& nums) {\n    return 0;\n}',
  python: 'def solve(nums):\n    return 0',
  go: 'func solve(nums []int) int {\n    return 0\n}',
  rust: 'fn solve(nums: Vec<i32>) -> i32 {\n    0\n}',
  ruby: 'def solve(nums)\n  0\nend',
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

export function CodingTask({ problemKey, start, questionId, disabled, onReady }: {
  problemKey: string; start: string; questionId: string; disabled: boolean; onReady: (value: Solution | null) => void
}) {
  const draftKey = 'coding-' + questionId
  const [problem, setProblem] = useState<Problem>()
  const [draft, setDraft] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(draftKey) || 'null') ?? {} } catch { return {} }
  })
  const language: Language = Object.hasOwn(starters, draft.language) ? draft.language : 'javascript'
  const remote = language !== 'javascript' && language !== 'typescript'
  const [consent, setConsent] = useState(false)
  const code: string = draft[language] ?? starters[language]
  const hints: number = draft.hints ?? 0
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState<Awaited<ReturnType<typeof checkSolution>>>()
  const last = useRef<{ code: string; language: Language; result: NonNullable<typeof results> } | null>(null)
  const [timing, setTiming] = useState('')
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
    onReady(null)
    if (problem) setError('')
  }

  async function run() {
    if (!problem) return
    setError('')
    setRunning(true)
    setResults(undefined)
    onReady(null)
    const request = new AbortController()
    controller.current = request
    try {
      const started = performance.now()
      const cached = last.current?.code === code && last.current.language === language ? last.current.result : null
      const result = cached ?? await checkSolution(problem, code, language, request.signal, consent, questionId)
      if (request.signal.aborted) return
      last.current = { code, language, result }
      setTiming(cached ? 'Cached result' : ((performance.now() - started) / 1000).toFixed(2) + ' s total')
      setResults(result)
      onReady({ text: [language, code, 'Hints used: ' + hints].join('\n'), outputs: result.results })
    } catch (e) {
      if (!request.signal.aborted) setError(e instanceof Error ? e.message : 'Execution failed.')
    } finally {
      if (!request.signal.aborted) setRunning(false)
    }
  }
  return <div className="grid items-start gap-4 @min-[800px]:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
    <section className="min-w-0 space-y-5 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5">
      {problem ? <>
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-300">Description</span>
          <span className="rounded-full bg-indigo-500/10 px-3 py-1 text-xs font-semibold text-indigo-300">{problem.difficulty}</span>
        </div>
        <h1 className="text-2xl font-bold tracking-tight">{problem.title}</h1>
        <p className="text-sm leading-6 text-zinc-300">{problem.prompt.slice(problem.title.length + 2)}</p>
        <ProblemExamples examples={problem.examples} />
        <div>
          <h2 className="mb-2 text-sm font-semibold">Constraints</h2>
          <ul className="list-inside list-disc space-y-1 font-mono text-sm text-zinc-300">
            {problem.constraints?.map(rule => <li key={rule}>{rule}</li>)}
          </ul>
          {!problem.constraints && <p role="alert">Restart the backend for updated tests and constraints.</p>}
        </div>
        <p className="text-xs leading-5 text-zinc-400">Return one integer from solve. The runner supplies the entry point. Do not print the result.</p>
      </> : <p>{error || 'Loading problem...'}</p>}
    </section>
    <section aria-label="Code workspace" className="min-w-0 space-y-3 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <select aria-label="Programming language" className={button + ' bg-zinc-900'} value={language} disabled={disabled || running}
        onChange={e => { setConsent(false); update({language: e.target.value}) }}>
        <option value="java">Java</option><option value="c">C</option><option value="cpp">C++</option>
        <option value="python">Python</option><option value="go">Go</option>
        <option value="rust">Rust</option><option value="ruby">Ruby</option>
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
    {remote && <label className="flex gap-2 text-xs text-zinc-300">
      <input type="checkbox" checked={consent} disabled={disabled || running} onChange={e => setConsent(e.target.checked)}/>
      Allow Run tests to send this solution and test inputs to Wandbox for execution. Do not include secrets or private code.
    </label>}
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" disabled={!problem?.constraints || running || disabled || !code.trim() || (remote && !consent)} onClick={run}
        className={button + ' bg-indigo-600 font-semibold text-white'}>{running ? 'Running…' : 'Run tests'}</button>
      <span className="text-xs text-zinc-400">{results ? timing : running ? 'Executing test cases...' : 'Run before submitting'}</span>
    </div>
    <div className="space-y-3 border-t border-zinc-800 pt-3">
      <h2 className="text-sm font-semibold">Test results</h2>
      <p role="status" className="text-sm text-zinc-300">{results?.summary ?? (problem ? problem.examples.length + ' examples / ' + problem.hiddenCount + ' hidden cases' : '')}</p>
      {results && problem && <progress aria-label="Tests passed" className="block h-1.5 w-full accent-emerald-500" max={results.results.length} value={results.passed + results.hiddenPassed} />}
    {error && <p role="alert" className="break-words text-rose-400">{error}</p>}
    {results && problem?.examples.map(([, expected], i) => <p key={i} className="font-mono text-xs text-zinc-400">
      Example {i + 1} · Expected {expected} · Got {results.examples[i] ?? 'invalid return value'}{' '}
      {results.examples[i] === expected ? <span className="text-emerald-400">Passed</span> : <span className="text-rose-400">Failed</span>}
    </p>)}
    </div>
    <p className="text-xs leading-relaxed text-zinc-400">Only tests count toward your score. Submitting sends your code to the AI interviewer for efficiency feedback.</p>
    </section>
  </div>
}

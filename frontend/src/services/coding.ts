import api from './api'
import type { Difficulty } from '../types'

export interface Problem {
  key: string
  title: string
  prompt: string
  difficulty: Difficulty
  examples: [number[], number][]
  constraints: string[]
  hiddenCount: number
  hints: string[]
}

export async function catalog() {
  return (await api.get<Problem[]>('/api/coding')).data
}

function execute(code: string, language: string, inputs: number[][], signal: AbortSignal) {
  return new Promise<(number | null)[]>((resolve, reject) => {
    signal.throwIfAborted()
    const worker = new Worker(new URL('./runner.worker.ts', import.meta.url), { type: 'module' })
    const timer = setTimeout(() => fail('Execution timed out.'), 10000)
    function cleanup() {
      worker.terminate()
      clearTimeout(timer)
      signal.removeEventListener('abort', abort)
    }
    function fail(message: string) { cleanup(); reject(new Error(message)) }
    function abort() { fail('Cancelled') }
    signal.addEventListener('abort', abort)
    worker.onerror = () => fail('Runner could not load. Refresh and try again.')
    worker.onmessage = ({ data }) => {
      cleanup()
      if (data.error) reject(new Error(data.error))
      else resolve(data.outputs)
    }
    worker.postMessage({ code, language, inputs })
  })
}

export interface Solution { text: string; outputs: (number | null)[] }

export async function checkSolution(problem: Problem, code: string, language: string, signal: AbortSignal, consent: boolean, questionId: string) {
  const base = '/api/coding/' + problem.key
  const n = problem.examples.length
  const params = { question_id: questionId }
  let hiddenPassed: number
  let results: (number | null)[]
  if (language === 'javascript' || language === 'typescript') {
    const hidden = (await api.get<number[][]>(base + '/inputs', { signal, params })).data
    results = await execute(code, language, [...problem.examples.map(([input]) => input), ...hidden], signal)
    const { data } = await api.post(base + '/check', { outputs: results.slice(n) }, { signal, params })
    hiddenPassed = data.passed
  } else {
    if (!consent) throw new Error('Approve remote execution before running.')
    const { data } = await api.post(base + '/run', { code, language, allow_remote: true }, { signal, params, timeout: 100000 })
    if (data.error) throw new Error(data.error)
    results = data.outputs
    hiddenPassed = data.passed
    if (hiddenPassed === undefined) throw new Error('Restart the InterviewOS backend to load the updated test runner.')
  }
  const examples = results.slice(0, n)
  const passed = examples.filter((v, i) => v === problem.examples[i][1]).length
  return { examples, results, hiddenPassed, passed, summary: passed + '/' + n + ' examples · ' + hiddenPassed + '/' + problem.hiddenCount + ' hidden tests passed' }
}

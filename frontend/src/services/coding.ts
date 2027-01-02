import api from './api'
import type { Difficulty } from '../types'

export interface Problem {
  key: string
  title: string
  prompt: string
  difficulty: Difficulty
  examples: [number[], number][]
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

export async function checkSolution(problem: Problem, code: string, language: string, signal: AbortSignal) {
  const base = '/api/coding/' + problem.key
  const hidden = (await api.get<number[][]>(base + '/inputs', { signal })).data
  const n = problem.examples.length
  const results = await execute(code, language, [...problem.examples.map(([input]) => input), ...hidden], signal)
  const outputs = results.slice(n)
  const { data } = await api.post<{ passed: number }>(base + '/check', { outputs }, { signal })
  const examples = results.slice(0, n)
  const passed = examples.filter((v, i) => v === problem.examples[i][1]).length
  return { examples, summary: passed + '/' + n + ' examples · ' + data.passed + '/' + hidden.length + ' hidden tests passed' }
}

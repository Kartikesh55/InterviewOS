import type { Problem } from '../services/coding'

export function ProblemExamples({ examples }: Pick<Problem, 'examples'>) {
  return (
    <ol aria-label="Sample cases" className="grid gap-3 grid-cols-[repeat(auto-fit,minmax(min(100%,16rem),1fr))]">
      {examples.map(([nums, expected], index) => (
        <li key={index} className="min-w-0 rounded-xl border border-zinc-800 bg-zinc-950/60 px-4 py-3">
          <h3 className="mb-2 text-sm font-semibold text-indigo-300">Example {index + 1}</h3>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 font-mono text-sm text-zinc-100">
            <dt className="text-zinc-400">Input</dt>
            <dd className="min-w-0 break-words">nums = [{nums.join(', ')}]</dd>
            <dt className="text-zinc-400">Output</dt>
            <dd>{expected}</dd>
          </dl>
        </li>
      ))}
    </ol>
  )
}

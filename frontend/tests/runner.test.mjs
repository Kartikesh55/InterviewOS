import test from 'node:test'
import assert from 'node:assert/strict'
import { runCases } from '../src/services/runner.ts'

test('runs TypeScript and isolates globals between cases', async () => {
  const code = 'let n = 0; function solve(nums: number[]): number { return nums.length + n++ }'
  assert.deepEqual(await runCases(code, 'typescript', [[], [2], [5, 6]]), [0, 1, 2])
})

test('no host APIs available and wrong return types fail', async () => {
  const code = 'function solve(){return typeof fetch === "undefined" && typeof process === "undefined" && typeof document === "undefined" ? 1 : 0}'
  assert.deepEqual(await runCases(code, 'javascript', [[]]), [1])
  assert.deepEqual(await runCases('function solve(){return "0"}', 'javascript', [[]]), [null])
})

test('syntax errors and infinite loops do not prevent a fresh run', async () => {
  await assert.rejects(runCases('function solve(', 'javascript', [[]]))
  await assert.rejects(runCases('function solve(){while(true){}}', 'javascript', [[]]), /interrupt/i)
  assert.deepEqual(await runCases('function solve(){return -1}', 'javascript', [[]]), [-1])
})

test('both local languages run a full 42-case batch', async () => {
  const rows = Array.from({ length: 42 }, (_, n) => Array(n === 41 ? 128 : n).fill(-10000))
  for (const lang of ['javascript', 'typescript']) {
    assert.deepEqual(await runCases('function solve(a){return a.length}', lang, rows), rows.map(a => a.length))
  }
})

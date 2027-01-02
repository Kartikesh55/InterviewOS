import { getQuickJS } from 'quickjs-emscripten'
import { transform } from 'sucrase'

export async function runCases(code: string, language: string, inputs: number[][]) {
  if (code.length > 20000) throw new Error('Keep the solution under 20,000 characters.')
  const source = language === 'typescript' ? transform(code, { transforms: ['typescript'] }).code : code
  const engine = await getQuickJS()
  const deadline = Date.now() + 1500
  return inputs.map(input => {
    const context = engine.newContext()
    try {
      context.runtime.setMemoryLimit(16 * 1024 * 1024)
      context.runtime.setMaxStackSize(512 * 1024)
      context.runtime.setInterruptHandler(() => Date.now() > deadline)
      const result = context.evalCode(source + '\n;solve(' + JSON.stringify(input) + ')')
      if (result.error) {
        const message = context.getString(result.error)
        result.error.dispose()
        throw new Error(message.slice(0, 220))
      }
      const value = context.typeof(result.value) === 'number' ? context.getNumber(result.value) : null
      result.value.dispose()
      return Number.isSafeInteger(value) ? value : null
    } finally {
      context.dispose()
    }
  })
}

import { runCases } from './runner'

self.onmessage = async ({ data }) => {
  try {
    const outputs = await runCases(data.code, data.language, data.inputs)
    self.postMessage({ outputs })
  } catch (error) {
    self.postMessage({ error: error instanceof Error ? error.message : 'Execution failed' })
  }
}

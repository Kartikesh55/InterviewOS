import 'monaco-editor/languages/definitions/ruby/register.js'
import 'monaco-editor/languages/definitions/rust/register.js'
import 'monaco-editor/languages/definitions/go/register.js'
import 'monaco-editor/languages/definitions/python/register.js'
import 'monaco-editor/languages/definitions/java/register.js'
import 'monaco-editor/languages/definitions/cpp/register.js'
import Editor, { loader } from '@monaco-editor/react'
import * as monaco from 'monaco-editor/editor'
import 'monaco-editor/languages/definitions/javascript/register.js'
import 'monaco-editor/languages/definitions/typescript/register.js'
import EditorWorker from 'monaco-editor/editor/editor.worker.js?worker'
import { useEffect, useState } from 'react'

Object.assign(self, { MonacoEnvironment: { getWorker: () => new EditorWorker() } })
loader.config({ monaco })

export default function CodeEditor(props: {
  value: string; language: string; disabled: boolean; change: (text: string) => void
}) {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  useEffect(() => {
    const observer = new MutationObserver(() => setTheme(document.documentElement.dataset.theme))
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => observer.disconnect()
  }, [])
  return <Editor height="clamp(320px, 44vh, 640px)" language={props.language} value={props.value}
    theme={theme === 'dark' ? 'vs-dark' : 'vs'} onChange={v => props.change(v ?? '')}
    options={{ readOnly: props.disabled, minimap: { enabled: false }, fontSize: 14, wordWrap: 'on',
      ariaLabel: 'Solution editor', scrollBeyondLastLine: false, automaticLayout: true, padding: { top: 14 } }}/>
}

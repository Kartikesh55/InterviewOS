import { useState } from 'react'
import { FileText } from 'lucide-react'

async function extract(file: File) {
  if (file.size > 5 * 1024 * 1024) throw new Error('Choose a file under 5 MB.')
  if (/\.txt$/i.test(file.name)) return file.text()
  if (!/\.pdf$/i.test(file.name)) throw new Error('Choose a PDF or TXT file.')
  const pdf = await import('pdfjs-dist')
  pdf.GlobalWorkerOptions.workerSrc = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
  const task = pdf.getDocument({ data: await file.arrayBuffer() })
  try {
    const doc = await task.promise
    if (doc.numPages > 10) throw new Error('Use up to 10 pages or paste selected sections.')
    const pages = []
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i)
      const { items } = await page.getTextContent()
      pages.push(items.map(item => 'str' in item ? item.str + (item.hasEOL ? '\n' : ' ') : '').join(''))
    }
    return pages.join('\n')
  } finally {
    await task.destroy()
  }
}

interface Props {
  text: string
  approved: boolean
  reading: boolean
  disabled: boolean
  onChange: (value: string) => void
  onReading: (value: boolean) => void
  onApprove: (value: boolean) => void
}

export function ResumeInput({ text, approved, reading, disabled, onChange, onReading, onApprove }: Props) {
  const [error, setError] = useState('')
  async function load(file: File) {
    setError('')
    onReading(true)
    onApprove(false)
    try {
      const value = (await extract(file)).trim()
      if (!value) throw new Error('No selectable text found. Paste your skills and projects below.')
      onChange(value)
    } catch (err) {
      const message = err instanceof Error ? err.message : ''
      setError(/^(Choose |Use up|No selectable)/.test(message) ? message : 'Cannot read this file. Paste the relevant text instead.')
    } finally {
      onReading(false)
    }
  }
  return (
    <fieldset disabled={disabled || reading} className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/60 p-6 text-sm text-zinc-400">
      <div className="flex items-center gap-2">
        <FileText size={17} className="text-indigo-400" />
        <label htmlFor="resume" className="font-semibold text-zinc-200">Résumé</label>
        <span className="text-xs">Optional</span>
      </div>
      <p>Upload a text-based PDF or TXT file up to 5 MB, or paste your skills and projects for tailored questions.</p>
      <input type="file" accept=".pdf,.txt" aria-label="Upload résumé" className="w-full text-xs file:mr-3 file:rounded-lg file:bg-indigo-500/15 file:px-3 file:py-2 file:text-indigo-200"
        onChange={e => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (file) void load(file)
        }} />
      {reading && <p role="status">Reading on this device…</p>}
      {error && <p role="alert" className="text-amber-300">{error}</p>}
      <textarea id="resume" rows={text ? 7 : 3} value={text}
        onChange={e => { setError(''); onChange(e.target.value) }}
        placeholder="Example: Built a Redis cache for product searches and measured latency under load."
        className="w-full rounded-xl border border-zinc-700 bg-zinc-950/70 p-3 text-zinc-200 focus:outline-indigo-400" />
      {text && <div className="flex justify-between gap-2 text-xs">
        <span className={text.length > 8000 ? 'text-amber-300' : ''}>{text.length} / 8000 characters {text.length > 8000 && '· Shorten the text to continue'}</span>
        <button type="button" className="text-indigo-300" onClick={() => { setError(''); onChange('') }}>Clear</button>
      </div>}
      <p className="text-xs leading-relaxed">The file stays on this device. Remove contact details and confidential information. InterviewOS saves generated questions, which can include project details. Leaving this page clears the excerpt.</p>
      {text.trim() && <label className="flex items-start gap-2 text-zinc-200">
        <input type="checkbox" className="mt-1 accent-indigo-500" checked={approved} onChange={e => onApprove(e.target.checked)} />
        Send the reviewed text above to the configured AI provider (Google for Gemini) when generating questions.
      </label>}
    </fieldset>
  )
}

import { useEffect, useRef, useState } from 'react'
import { Mic, Square, Volume2 } from 'lucide-react'
import { playQuestion, preferredVoice } from '../services/playback'
import { createDictation, getRecognizer, type Phase } from '../services/dictation'

interface Props {
  question: string
  disabled: boolean
  onAppend: (text: string) => void
  onActive: (active: boolean) => void
}

const control = 'inline-flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm font-medium text-zinc-200 hover:border-indigo-400 disabled:opacity-50'

export function InterviewVoice({ question, disabled, onAppend, onActive }: Props) {
  const [phase, setPhase] = useState<Phase>('idle')
  const [preview, setPreview] = useState('')
  const [notice, setNotice] = useState('')
  const [speaking, setSpeaking] = useState(false)
  const [language, setLanguage] = useState('en-IN')
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [voiceId, setVoiceId] = useState(() => {
    try { return localStorage.getItem('interviewos.voice') || '' } catch { return '' }
  })
  const [rate, setRate] = useState(0.95)
  const selected = voices.find(v => v.voiceURI === voiceId) ?? preferredVoice(voices)
  const [seconds, setSeconds] = useState(0)
  const session = useRef<ReturnType<typeof createDictation> | null>(null)
  const utterance = useRef<SpeechSynthesisUtterance | null>(null)
  const Recognition = getRecognizer(window)
  const canRead = !!window.speechSynthesis && !!window.SpeechSynthesisUtterance
  const active = phase !== 'idle'

  useEffect(() => {
    if (!canRead) return
    const synth = window.speechSynthesis
    const load = () => setVoices(synth.getVoices().filter(v => /^en(-|_|$)/i.test(v.lang)))
    load()
    synth.addEventListener('voiceschanged', load)
    return () => synth.removeEventListener('voiceschanged', load)
  }, [canRead])

  useEffect(() => {
    if (phase !== 'listening') return
    const interval = window.setInterval(() => setSeconds(s => s + 1), 1000)
    return () => window.clearInterval(interval)
  }, [phase])

  useEffect(() => {
    function release() {
      session.current?.cancel()
      if (utterance.current) {
        utterance.current = null
        window.speechSynthesis.cancel()
        setSpeaking(false)
      }
    }
    function visibility() {
      if (document.hidden) release()
    }
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('pagehide', release)
    return () => {
      document.removeEventListener('visibilitychange', visibility)
      window.removeEventListener('pagehide', release)
      release()
    }
  }, [])

  function read() {
    setNotice('')
    if (utterance.current) {
      utterance.current = null
      window.speechSynthesis.cancel()
      setSpeaking(false)
      return
    }
    setSpeaking(true)
    playQuestion(window, question, language, utterance, failed => {
      setSpeaking(false)
      if (failed) setNotice('Playback unavailable. Try another English voice or read the question above.')
    }, selected, rate)
  }

  function dictate() {
    if (!Recognition) return
    if (active) {
      if (phase === 'starting') session.current?.cancel()
      else session.current?.stop()
      return
    }
    setNotice('')
    setSeconds(0)
    try {
      session.current = createDictation(new Recognition(), language, value => {
        setPhase(value)
        onActive(value !== 'idle')
      }, setPreview, onAppend, setNotice)
      session.current.start()
    } catch {
      setNotice('Dictation is unavailable in this browser. You can type below.')
    }
  }

  return <section aria-label="Voice controls" className="space-y-3">
    <div className="flex flex-wrap items-center gap-2">
      {canRead && <button type="button" className={control} onClick={read} disabled={disabled || active}>
        {speaking ? <Square size={15}/> : <Volume2 size={16}/>}
        {speaking ? 'Stop playback' : 'Read question aloud'}
      </button>}
      {Recognition && <button type="button" className={control} onClick={dictate}
        disabled={disabled || speaking || phase === 'stopping'}>
        {active ? <Square size={14} className="text-rose-400"/> : <Mic size={16}/>}
        {phase === 'idle' ? 'Dictate answer' : phase === 'starting' ? 'Cancel microphone' :
          phase === 'stopping' ? 'Finishing…' : 'Stop dictation'}
      </button>}
      </div>
    <div className="flex flex-wrap gap-3 text-xs text-zinc-400">
      {canRead && <label className="grid min-w-0 gap-1">Interviewer voice
        <select className={control + ' w-full max-w-72'} disabled={speaking || active || disabled}
          value={voices.some(v => v.voiceURI === voiceId) ? voiceId : ''}
          onChange={e => {
            setVoiceId(e.target.value)
            try { localStorage.setItem('interviewos.voice', e.target.value) } catch { /* Session only */ }
          }}>
          <option value="">Auto · {preferredVoice(voices)?.name ?? 'Browser default'}</option>
          {voices.map(v => <option key={v.voiceURI} value={v.voiceURI}>{v.name} ({v.lang})</option>)}
        </select>
      </label>}
      {canRead && <label className="grid gap-1">Speed
        <select className={control} disabled={speaking || active || disabled} value={rate}
          onChange={e => setRate(Number(e.target.value))}>
          {[0.85, 0.95, 1, 1.1, 1.2].map(speed => <option key={speed} value={speed}>{speed}×</option>)}
        </select>
      </label>}
      {Recognition && <label className="grid gap-1">Dictation language<select aria-label="Dictation language" className={control}
        disabled={active || speaking || disabled} value={language} onChange={e => setLanguage(e.target.value)}>
        <option value="en-IN">English (India)</option>
        <option value="en-US">English (US)</option>
        <option value="en-GB">English (UK)</option>
      </select></label>}
    </div>
    <div className="text-xs leading-relaxed text-zinc-400">
      {!canRead && <p>Question playback is unavailable in this browser.</p>}
      {Recognition ? <p>Your browser may send audio to a speech service. Dictation adds text to your draft. Stop and review it before submitting.</p>
        : <p>Voice dictation is unavailable in this browser. Type your answer below.</p>}
      <p role="status" className="font-medium text-indigo-300">{active ?
        phase === 'starting' ? 'Waiting for microphone access…' : phase === 'stopping' ? 'Finishing transcript…' :
          'Listening · ' + Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0') : notice}</p>
    </div>
    {preview && <p className="rounded-lg bg-indigo-500/10 p-3 text-sm italic text-zinc-300">{preview}</p>}
  </section>
}

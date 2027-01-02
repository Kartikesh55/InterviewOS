// The recognition API is not included in every version of lib.dom.
export interface Recognizer {
  lang: string
  continuous: boolean
  interimResults: boolean
  onstart: (() => void) | null
  onend: (() => void) | null
  onerror: ((event: { error: string }) => void) | null
  onresult: ((event: { results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null
  start(): void
  stop(): void
  abort(): void
}

type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognizer
  webkitSpeechRecognition?: new () => Recognizer
}

export function getRecognizer(browser: SpeechWindow) {
  return browser.SpeechRecognition ?? browser.webkitSpeechRecognition
}

export type Phase = 'starting' | 'listening' | 'stopping' | 'idle'

const messages: Record<string, string> = {
  'not-allowed': 'Microphone access was denied. Allow it in site settings or type your answer.',
  'service-not-allowed': 'Speech recognition is blocked in this browser. You can still type.',
  'audio-capture': 'No microphone was available. Check your input device.',
  'no-speech': 'No speech detected. Try again or type your answer.',
  network: 'The speech service is unreachable. Check your connection or type your answer.',
}

export function createDictation(
  mic: Recognizer, language: string,
  phase: (value: Phase) => void, preview: (text: string) => void,
  append: (text: string) => void, notify: (message: string) => void,
) {
  let active = true
  let stopping = false
  let committed = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  function finish(message: string, abort = false) {
    if (!active) return
    active = false
    clearTimeout(timer)
    mic.onresult = mic.onstart = mic.onend = mic.onerror = null
    if (abort) {
      try { mic.abort() } catch { /* Already closed. */ }
    }
    preview('')
    phase('idle')
    notify(message)
  }
  mic.lang = language
  mic.continuous = true
  mic.interimResults = true
  mic.onstart = () => {
    if (active && !stopping) phase('listening')
  }
  mic.onresult = ({ results }) => {
    if (!active) return
    // Each event includes earlier final results and a replaceable interim tail.
    const pending: string[] = []
    for (let i = committed; i < results.length; i++) {
      const text = results[i][0].transcript.trim()
      if (results[i].isFinal) {
        committed = i + 1
        if (text) append(text)
      } else pending.push(text)
    }
    preview(pending.join(' '))
  }
  mic.onerror = ({ error }) => finish(messages[error] ?? 'Dictation stopped. You can retry or type.', true)
  mic.onend = () => finish(committed ? 'Review your transcript before submitting.' : 'No speech captured. Try again or type.')
  return {
    start() {
      phase('starting')
      try { mic.start() } catch { finish('Could not start dictation. Check microphone permissions.', true) }
    },
    stop() {
      if (!active || stopping) return
      stopping = true
      phase('stopping')
      timer = setTimeout(() => finish('Stopped. Check the last few words before submitting.', true), 5000)
      try { mic.stop() } catch { finish('Dictation stopped. Review your answer.', true) }
    },
    cancel() { finish('Dictation cancelled. Confirmed text was kept.', true) },
  }
}

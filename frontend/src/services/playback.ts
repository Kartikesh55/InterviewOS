const terms: Record<string, string> = {
  AI: 'ay eye', QuoteFlow: 'Quote Flow', LangGraph: 'Lang Graph',
  InterviewOS: 'Interview O S', ResolveRAG: 'Resolve rag',
  FastAPI: 'Fast A P I', PostgreSQL: 'Postgres Q L', SQLite: 'S Q L lite',
  SQLAlchemy: 'S Q L Alchemy', OpenAI: 'Open ay eye', GitHub: 'Git Hub',
  'Node.js': 'Node J S', 'React.js': 'React J S',
}

export function spokenQuestion(text: string, locale = 'en-GB') {
  return text.replace(/\b(?:QuoteFlow|LangGraph|InterviewOS|ResolveRAG|FastAPI|PostgreSQL|SQLite|SQLAlchemy|OpenAI|GitHub|Node\.js|React\.js|AI|API|LLM|SQL|HTTP|HTTPS|CSS|HTML|CPU|GPU|UI|UX|PDF|DBMS|MVCC|JWT|SDK|AWS|URL|TCP|DNS|CI|CD|OS)(s?)\b/g,
    (word, plural) => {
      const base = plural ? word.slice(0, -1) : word
      if (locale !== 'en-GB' && (base === 'OpenAI' || base === 'AI')) {
        return (base === 'OpenAI' ? 'Open ' : '') + 'A.I.' + plural
      }
      return (terms[base] ?? base.split('').join(' ')) + plural
    })
}

export function preferredVoice(voices: SpeechSynthesisVoice[]) {
  function rank(voice: SpeechSynthesisVoice) {
    const name = voice.name
    if (/natural|neural|premium|enhanced/i.test(name)) return 3
    if (/Google US English|Google UK English/i.test(name)) return 2
    if (/Susan|Samantha/i.test(name)) return 1
    return 0
  }
  return [...voices].sort((a,b) => rank(b) - rank(a))[0]
}

export function playQuestion(
  browser: { speechSynthesis: SpeechSynthesis; SpeechSynthesisUtterance: typeof SpeechSynthesisUtterance },
  text: string,
  language: string,
  current: { current: SpeechSynthesisUtterance | null },
  complete: (failed: boolean) => void,
  voice?: SpeechSynthesisVoice,
  rate = 0.95,
) {
  try {
    const speech = new browser.SpeechSynthesisUtterance(spokenQuestion(text, voice?.lang ?? language))
    current.current = speech
    speech.lang = voice?.lang ?? language
    if (voice) speech.voice = voice
    speech.rate = rate
    function finish(failed: boolean) {
      if (current.current !== speech) return
      current.current = null
      complete(failed)
    }
    speech.onend = () => finish(false)
    speech.onerror = () => finish(true)
    browser.speechSynthesis.speak(speech)
  } catch {
    current.current = null
    complete(true)
  }
}

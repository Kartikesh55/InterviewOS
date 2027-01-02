export function playQuestion(
  browser: { speechSynthesis: SpeechSynthesis; SpeechSynthesisUtterance: typeof SpeechSynthesisUtterance },
  text: string,
  language: string,
  current: { current: SpeechSynthesisUtterance | null },
  complete: (failed: boolean) => void,
) {
  try {
    const speech = new browser.SpeechSynthesisUtterance(text)
    current.current = speech
    speech.lang = language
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

import { playQuestion, spokenQuestion, preferredVoice } from '../src/services/playback.ts'
import test from 'node:test'
import assert from 'node:assert/strict'
import { createDictation, getRecognizer } from '../src/services/dictation.ts'

function setup() {
  const state = { text: [], phase: 'idle', aborted: false }
  const mic = {
    start() { mic.onstart() },
    stop() {},
    abort() { state.aborted = true },
  }
  const session = createDictation(mic, 'en-IN', phase => state.phase = phase,
    text => state.preview = text, text => state.text.push(text), msg => state.message = msg)
  session.start()
  return { session, mic, state }
}
const result = (transcript, isFinal = true) => ({ 0: { transcript }, isFinal })

test('interim words change without duplicating confirmed text, including during stop', () => {
  const { session, mic, state } = setup()
  assert.equal(state.phase, 'listening')
  assert.equal(mic.lang, 'en-IN')
  mic.onresult({results: [result('First'), result('next', false)]})
  assert.equal(state.preview, 'next')
  assert.deepEqual(state.text, ['First'])
  session.stop()
  assert.equal(state.phase, 'stopping')
  mic.onresult({results: [result('First'), result('second')]})
  mic.onend()
  assert.deepEqual(state.text, ['First', 'second'])
  assert.equal(state.phase, 'idle')
  assert.equal(state.preview, '')
})

test('permission denied releases dictation and explains fallback', () => {
  const { mic, state } = setup()
  mic.onerror({error:'not-allowed'})
  assert.match(state.message, /denied/)
  assert.equal(state.phase, 'idle')
  assert.equal(state.aborted, true)
})

test('leaving a question ignores late events', () => {
  const { mic, state, session } = setup()
  const late = mic.onresult
  session.cancel()
  late({results:[result('wrong question')]})
  assert.deepEqual(state.text, [])
  assert.equal(state.aborted, true)
})

test('detects prefixed, standard and missing browser recognition', () => {
  class Mock {}
  assert.equal(getRecognizer({}), undefined)
  assert.equal(getRecognizer({webkitSpeechRecognition: Mock}), Mock)
  assert.equal(getRecognizer({SpeechRecognition: Mock}), Mock)
})

test('reads just the question with the selected language and ignores stale events', () => {
  const current = { current: null }
  const calls = []
  const done = []
  const browser = {
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text } },
    speechSynthesis: { speak: utterance => calls.push(utterance) },
  }
  playQuestion(browser, 'What is MVCC?', 'en-IN', current, failed => done.push(failed))
  assert.equal(calls[0].text, 'What is M V C C?')
  assert.equal(calls[0].lang, 'en-IN')
  current.current = null
  calls[0].onerror()
  assert.deepEqual(done, [])
  playQuestion(browser, 'Next?', 'en-US', current, failed => done.push(failed))
  calls[1].onend()
  assert.deepEqual(done, [false])
  assert.equal(current.current, null)
})

test('playback failure releases the speech controls', () => {
  const current = { current: null }
  const browser = { SpeechSynthesisUtterance: class {}, speechSynthesis: { speak() { throw Error() } } }
  let error
  playQuestion(browser, 'Test', 'en-GB', current, failed => { error = failed })
  assert.equal(error, true)
  assert.equal(current.current, null)
})

test('speech expands technical terms without touching ordinary words', () => {
  assert.equal(spokenQuestion('QuoteFlow AI uses LangGraph and APIs.'), 'Quote Flow ay eye uses Lang Graph and A P Is.')
  assert.equal(spokenQuestion('Explain FastAPI and SQLite in InterviewOS.'), 'Explain Fast A P I and S Q L lite in Interview O S.')
  assert.equal(spokenQuestion('QuoteFlow AI', 'en-US'), 'Quote Flow A.I.')
  assert.equal(spokenQuestion('OpenAI', 'en-IN'), 'Open A.I.')
  assert.equal(spokenQuestion('PAIR and domain'), 'PAIR and domain')
})

test('automatic selection prefers natural voices', () => {
  assert.equal(preferredVoice([{ name: 'Default' }, { name: 'Aria Natural' }]).name, 'Aria Natural')
})

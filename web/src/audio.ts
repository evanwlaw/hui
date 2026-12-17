// Browser speech for whole words, with a fallback to pinyin only.
//
// Only a mainland Mandarin voice (zh-CN) is used: HUIYI teaches mainland
// pronunciation, and zh-HK voices speak Cantonese. Without one, cards show
// pinyin and no audio button. Which text to speak comes from the data
// (LessonWord.audio): a character with several readings is never spoken on
// its own, because the voice could pick the wrong reading.

import { useEffect, useState } from 'react'

/** Voices in; the mainland Mandarin voice to use out (null if there is none). Local voices first. */
export function pickMandarinVoice(voices: Pick<SpeechSynthesisVoice, 'lang' | 'localService' | 'name'>[]): number | null {
  const normalized = voices.map((voice) => voice.lang.toLowerCase().replace('_', '-'))
  const candidates = voices
    .map((voice, index) => ({ voice, index, lang: normalized[index] }))
    .filter(({ lang }) => lang === 'zh-cn' || lang.startsWith('cmn-hans') || lang === 'cmn-cn')
  if (candidates.length === 0) return null
  candidates.sort((a, b) => Number(b.voice.localService) - Number(a.voice.localService))
  return candidates[0].index
}

/** What to speak for a word and how to label it: the word itself, a stand-in word with the same reading, or nothing. */
export function audioText(word: string, audio: string): { text: string; label: string } | null {
  if (audio === 'word') return { text: word, label: '' }
  if (audio.startsWith('via:')) return { text: audio.slice(4), label: audio.slice(4) }
  return null
}

/** How long to wait for the browser to list its voices before treating it as having none. */
const VOICE_WAIT_MS = 1500

/**
 * The page's Mandarin voice: undefined while the browser is still listing its
 * voices, null if it has none, so "no voice" is only reported once known.
 */
export function useMandarinVoice(): SpeechSynthesisVoice | null | undefined {
  const [voice, setVoice] = useState<SpeechSynthesisVoice | null | undefined>(undefined)
  useEffect(() => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      setVoice(null)
      return
    }
    const update = () => {
      const voices = window.speechSynthesis.getVoices()
      const index = pickMandarinVoice(voices)
      if (index !== null) setVoice(voices[index])
      else if (voices.length > 0) setVoice(null)
    }
    update()
    const timer = window.setTimeout(() => setVoice((current) => (current === undefined ? null : current)), VOICE_WAIT_MS)
    window.speechSynthesis.addEventListener('voiceschanged', update)
    return () => {
      window.clearTimeout(timer)
      window.speechSynthesis.removeEventListener('voiceschanged', update)
    }
  }, [])
  return voice
}

export function speak(text: string, voice: SpeechSynthesisVoice): void {
  window.speechSynthesis.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.voice = voice
  utterance.lang = voice.lang
  utterance.rate = 0.85
  window.speechSynthesis.speak(utterance)
}

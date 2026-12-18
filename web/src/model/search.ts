// Search over the app's words: by characters (simplified or traditional,
// following spelling redirects such as 自已 → 自己), by pinyin with or
// without tones (yinhang, yin hang, yin2 hang2, yínháng), or by English
// meaning. Pure: the page renders what this returns.

import type { AppData, LessonWord } from './types.ts'

export type Reason = 'exact' | 'redirect' | 'traditional' | 'contains' | 'pinyin' | 'meaning'

export interface Result {
  word: LessonWord
  reason: Reason
}

export const RESULT_LIMIT = 50

const HAN = /\p{Script=Han}/u

/** Text in; true if it contains a Chinese character. */
export function hasHan(text: string): boolean {
  return HAN.test(text)
}

/** Pinyin in any spelling in; lower case letters only, tones and spaces removed (Yín háng, yin2 hang2 → yinhang). */
export function toneless(text: string): string {
  return text
    .normalize('NFD')
    .toLowerCase()
    .replace(/u\u0308|u:/g, 'v') // ü, with or without a tone mark
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z]/g, '')
}

/** Tone-number pinyin in; it without spaces, lower case (yin2 hang2 → yin2hang2), for queries that give tones as digits. */
export function numbered(text: string): string {
  return text.toLowerCase().replace(/u:|ü/g, 'v').replace(/[^a-z0-9]/g, '')
}

function byFrequency(a: LessonWord, b: LessonWord): number {
  return (a.frequency_rank ?? Infinity) - (b.frequency_rank ?? Infinity)
}

/** A query, the data and the spelling redirects in; matching words out, best first, at most RESULT_LIMIT. */
export function search(query: string, data: AppData, redirects: ReadonlyMap<string, string>): Result[] {
  const text = query.trim()
  if (!text) return []
  const words = [...data.words.values()]
  const results: Result[] = []
  const seen = new Set<string>()
  const add = (word: LessonWord | undefined, reason: Reason) => {
    if (word && !seen.has(word.simplified)) {
      seen.add(word.simplified)
      results.push({ word, reason })
    }
  }
  if (hasHan(text)) {
    add(data.words.get(text), 'exact')
    add(data.words.get(redirects.get(text) ?? ''), 'redirect')
    words
      .filter((word) => word.traditional === text || word.entries.some((entry) => entry.traditional === text))
      .sort(byFrequency)
      .forEach((word) => add(word, 'traditional'))
    words
      .filter((word) => word.simplified.includes(text) || (word.traditional && word.traditional.includes(text)))
      .sort(byFrequency)
      .forEach((word) => add(word, 'contains'))
    return results.slice(0, RESULT_LIMIT)
  }
  const plain = toneless(text)
  const tones = /[1-5]/.test(text) ? numbered(text) : ''
  if (plain) {
    words
      .filter((word) => (tones ? numbered(word.pinyin) === tones : toneless(word.pinyin) === plain))
      .sort(byFrequency)
      .forEach((word) => add(word, 'pinyin'))
    words
      .filter((word) => !tones && toneless(word.pinyin).startsWith(plain) && plain.length >= 2)
      .sort(byFrequency)
      .forEach((word) => add(word, 'pinyin'))
  }
  const english = text.toLowerCase()
  if (english.length >= 2 && !tones) {
    const wholeWord = new RegExp(`(^|[^a-z])${english.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}([^a-z]|$)`)
    words
      .filter((word) => wholeWord.test(word.meaning.toLowerCase()))
      .sort(byFrequency)
      .forEach((word) => add(word, 'meaning'))
  }
  return results.slice(0, RESULT_LIMIT)
}

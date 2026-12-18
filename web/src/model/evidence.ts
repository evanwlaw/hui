// What first attempts say about character readings (docs/learning-design.md,
// "What the app records").
//
// A learner who reads 不是 right the first time they see it, having learned
// 不 and 是 separately, shows they can use those readings in a new word.
// Each first attempt counts as evidence for every character reading the word
// uses. This is evidence, not knowledge: the word still needs its own card.

import type { LearnerState } from './learner.ts'
import { wordReadingKeys, type AppData } from './types.ts'

export interface Transfer {
  tries: number // first attempts at words using this reading
  right: number // of which answered "Got it"
}

/** The state and data in; for each character reading ("不|bu4"), its first-attempt evidence. */
export function transferEvidence(state: LearnerState, data: AppData): Map<string, Transfer> {
  const evidence = new Map<string, Transfer>()
  for (const attempt of state.firstAttempts) {
    if (attempt.primed) continue // its pinyin had just been shown
    const word = data.words.get(attempt.word)
    if (!word || word.pinyin !== attempt.pinyin) continue
    for (const key of wordReadingKeys(word)) {
      const current = evidence.get(key) ?? { tries: 0, right: 0 }
      evidence.set(key, { tries: current.tries + 1, right: current.right + (attempt.answer === 'got' ? 1 : 0) })
    }
  }
  return evidence
}

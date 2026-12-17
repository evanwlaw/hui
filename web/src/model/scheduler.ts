// Phase 1 scheduler: a fixed ladder of intervals (docs/learning-design.md).
// Phase 3 compares it with a scheduler that adapts each card's intervals.

export type Grade = 'missed' | 'close' | 'got'

export const DAY_MS = 24 * 60 * 60 * 1000

/** Days until the next review at each step of the ladder. */
export const LADDER_DAYS = [1, 3, 7, 16, 35, 80, 180]

/**
 * A card counts as mastered once it has been answered correctly at growing
 * intervals until the next one is at least 16 days away (three spaced
 * successes after the first day). An engineering definition for progress
 * displays, not a measure of long-term retention.
 */
export const MASTERED_STEP = 3

/** Step of the "I could read it" quick check: the first review comes 3 days later. */
export const QUICK_CHECK_STEP = 1

export interface CardState {
  step: number // -1 while learning (due again in this session); else an index into LADDER_DAYS
  due: number // epoch milliseconds
  reviews: number
  lapses: number
}

/** A time in; a card being learned, due at once (shown again later in the session). */
export function learningCard(now: number): CardState {
  return { step: -1, due: now, reviews: 0, lapses: 0 }
}

/** A step and a time in; a card on that step of the ladder, due after that step's interval. */
export function cardAtStep(step: number, now: number): CardState {
  return { step, due: now + LADDER_DAYS[step] * DAY_MS, reviews: 0, lapses: 0 }
}

/**
 * A card, an answer and the time in; the card's next state out.
 * Got it: up one step. Close: the same step again (at least one day).
 * Missed: back to learning, due again in this session.
 */
export function schedule(card: CardState, grade: Grade, now: number): CardState {
  const reviews = card.reviews + 1
  if (grade === 'missed') {
    return { step: -1, due: now, reviews, lapses: card.lapses + (card.step >= 0 ? 1 : 0) }
  }
  const step = grade === 'got' ? Math.min(card.step + 1, LADDER_DAYS.length - 1) : Math.max(card.step, 0)
  return { step, due: now + LADDER_DAYS[step] * DAY_MS, reviews, lapses: card.lapses }
}

/** A card in; whether it counts as mastered (see MASTERED_STEP). */
export function isMastered(card: CardState): boolean {
  return card.step >= MASTERED_STEP
}

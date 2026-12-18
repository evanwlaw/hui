// When each card comes back (docs/learning-design.md, "Scheduler").
//
// The app uses a fixed ladder of intervals. A per-card "ease" scheduler, in
// the style of SM-2, is kept alongside it for comparison: the simulation in
// simulate.ts runs both on the same simulated learners (roadmap Phase 3).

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
  ease?: number // ease scheduler only: interval multiplier
  interval?: number // ease scheduler only: days until due
}

/** How cards start and move on; the app uses LADDER. */
export interface Scheduler {
  name: string
  /** A card being learned, due at once (shown again later in the session). */
  learning(now: number): CardState
  /** A card that starts on a step of the ladder (a quick check, a new meaning card). */
  atStep(step: number, now: number): CardState
  next(card: CardState, grade: Grade, now: number): CardState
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

export const LADDER: Scheduler = { name: 'ladder', learning: learningCard, atStep: cardAtStep, next: schedule }

/** A number of days in; the highest ladder step whose interval it reaches (-1 below one day). */
export function stepForInterval(days: number): number {
  let step = -1
  LADDER_DAYS.forEach((each, index) => {
    if (days >= each) step = index
  })
  return step
}

const START_EASE = 2.5
const MIN_EASE = 1.3
const MAX_INTERVAL = 365

/**
 * SM-2-style ease scheduler, for comparison only. Each card has its own
 * multiplier: Got it multiplies the interval by it (1 day, then 3, then
 * x ease); Close lowers it by 0.15 and grows the interval only 1.2 times;
 * Missed lowers it by 0.2 and sends the card back to learning. A card that
 * is often missed gets shorter intervals than the ladder gives; an easy one
 * gets longer. `step` mirrors the interval on the ladder so "mastered"
 * means the same thing (next review at least 16 days away).
 */
export const EASE: Scheduler = {
  name: 'ease',
  learning: (now) => ({ ...learningCard(now), ease: START_EASE, interval: 0 }),
  atStep: (step, now) => ({ ...cardAtStep(step, now), ease: START_EASE, interval: LADDER_DAYS[step] }),
  next(card, grade, now) {
    const reviews = card.reviews + 1
    const ease = card.ease ?? START_EASE
    const interval = card.interval ?? (card.step >= 0 ? LADDER_DAYS[card.step] : 0)
    if (grade === 'missed') {
      const lapses = card.lapses + (card.step >= 0 ? 1 : 0)
      return { step: -1, due: now, reviews, lapses, ease: Math.max(MIN_EASE, ease - 0.2), interval: 0 }
    }
    let nextEase = ease
    let days: number
    if (grade === 'close') {
      nextEase = Math.max(MIN_EASE, ease - 0.15)
      days = Math.max(1, interval * 1.2)
    } else if (interval < 1) days = 1
    else if (interval < 3) days = 3
    else days = interval * ease
    days = Math.min(MAX_INTERVAL, days)
    return { step: stepForInterval(days), due: now + days * DAY_MS, reviews, lapses: card.lapses, ease: nextEase, interval: days }
  },
}

/** A card in; whether it counts as mastered (see MASTERED_STEP). */
export function isMastered(card: CardState): boolean {
  return card.step >= MASTERED_STEP
}

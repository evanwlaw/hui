import { describe, expect, it } from 'vitest'
import { cardAtStep, DAY_MS, isMastered, learningCard, schedule , EASE, stepForInterval } from './scheduler.ts'

const NOW = Date.parse('2026-12-18T09:00:00Z')

describe('schedule', () => {
  it('climbs the ladder on each correct answer: 1, 3, 7, 16 days', () => {
    let card = learningCard(NOW)
    const intervals: number[] = []
    let time = NOW
    for (let review = 0; review < 4; review++) {
      card = schedule(card, 'got', time)
      intervals.push((card.due - time) / DAY_MS)
      time = card.due
    }
    expect(intervals).toEqual([1, 3, 7, 16])
    expect(card.reviews).toBe(4)
  })

  it('counts a card as mastered only from the 16-day step', () => {
    expect(isMastered(cardAtStep(2, NOW))).toBe(false)
    expect(isMastered(cardAtStep(3, NOW))).toBe(true)
  })

  it('repeats the same step after "close", at least one day', () => {
    expect(schedule(cardAtStep(2, NOW), 'close', NOW)).toMatchObject({ step: 2, due: NOW + 7 * DAY_MS })
    expect(schedule(learningCard(NOW), 'close', NOW)).toMatchObject({ step: 0, due: NOW + DAY_MS })
  })

  it('sends a missed card back to learning, due again now, and counts a lapse only for reviewed cards', () => {
    expect(schedule(cardAtStep(3, NOW), 'missed', NOW)).toMatchObject({ step: -1, due: NOW, lapses: 1 })
    expect(schedule(learningCard(NOW), 'missed', NOW)).toMatchObject({ step: -1, lapses: 0 })
  })

  it('stays on the last step', () => {
    expect(schedule(cardAtStep(6, NOW), 'got', NOW).step).toBe(6)
  })
})

describe('ease scheduler (for comparison)', () => {
  it('grows intervals by each card\'s own ease and shrinks the ease on misses', () => {
    let card = EASE.learning(0)
    card = EASE.next(card, 'got', 0)
    expect(card.interval).toBe(1)
    card = EASE.next(card, 'got', 0)
    expect(card.interval).toBe(3)
    card = EASE.next(card, 'got', 0)
    expect(card.interval).toBe(7.5)
    expect(card.step).toBe(2) // 7.5 days reaches the 7-day step of the ladder
    const missed = EASE.next(card, 'missed', 0)
    expect([missed.step, missed.ease, missed.lapses]).toEqual([-1, 2.3, 1])
  })

  it('maps intervals onto ladder steps so "mastered" means the same', () => {
    expect([0.5, 1, 6.9, 16, 400].map(stepForInterval)).toEqual([-1, 0, 1, 3, 6])
  })
})

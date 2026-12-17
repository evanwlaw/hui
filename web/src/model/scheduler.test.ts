import { describe, expect, it } from 'vitest'
import { cardAtStep, DAY_MS, isMastered, learningCard, schedule } from './scheduler'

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

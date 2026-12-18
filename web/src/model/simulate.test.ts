import { describe, expect, it } from 'vitest'
import { EASE, LADDER } from './scheduler.ts'
import { DEFAULT_SETTINGS } from './session.ts'
import { PROFILES, simulate, summarize } from './simulate.ts'
import { DATA } from './testing.ts'

const typical = PROFILES.find((profile) => profile.name === 'typical')!

describe('simulate', () => {
  it('is deterministic for a seed', () => {
    expect(simulate(DATA, typical, LADDER, 30, 7)).toEqual(simulate(DATA, typical, LADDER, 30, 7))
  })

  it('teaches every sample lesson once and never more than the daily limit', () => {
    const result = simulate(DATA, typical, LADDER, 30, 1)
    expect(result.lessonsDone).toBe(DATA.lessons.length)
    for (const day of result.days) expect(day.lessons).toBeLessThanOrEqual(DEFAULT_SETTINGS.newLessonsPerDay)
    expect(result.days.filter((day) => !day.studied).every((day) => day.minutes === 0)).toBe(true)
  })

  it('runs with either scheduler and reports sensible figures', () => {
    for (const scheduler of [LADDER, EASE]) {
      const summary = summarize(simulate(DATA, typical, scheduler, 60, 1))
      expect(summary.scheduler).toBe(scheduler.name)
      expect(summary.reviewAccuracy).toBeGreaterThan(0.5)
      expect(summary.reviewAccuracy).toBeLessThanOrEqual(1)
      expect(summary.maxMinutes).toBeGreaterThan(0)
    }
  })
})

describe('simulated answers match what the app records', () => {
  const result = simulate(DATA, typical, LADDER, 30, 3)
  const reviews = result.log.filter((event) => event.kind === 'review')

  it('gives Close only on reading cards, as the app offers it only there', () => {
    expect(reviews.some((event) => event.answer === 'close' && event.card === 'read')).toBe(true)
    expect(reviews.filter((event) => event.answer === 'close' && event.card !== 'read')).toEqual([])
  })

  it('records a vocabulary answer with every first attempt, as the reading card asks for one', () => {
    const vocabulary = new Set(result.log.flatMap((event) => (event.kind === 'vocab' ? [`${event.word}|${event.pinyin}`] : [])))
    const firsts = reviews.filter((event) => event.first)
    expect(firsts.length).toBeGreaterThan(0)
    expect(firsts.filter((event) => !vocabulary.has(`${event.word}|${event.pinyin}`))).toEqual([])
  })

  it('counts review accuracy as the pilot report does: Got it only', () => {
    const scheduled = reviews.filter((event) => !event.first)
    const got = scheduled.filter((event) => event.answer === 'got').length
    expect(result.reviewAccuracy).toBeCloseTo(got / scheduled.length)
  })
})

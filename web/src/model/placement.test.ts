import { describe, expect, it } from 'vitest'
import { applyEvent, cardKey, emptyState, replay, type LearnerEvent } from './learner.ts'
import {
  bandOf,
  CHECK_COUNT,
  nextScreen,
  pickChecks,
  pinyinOptions,
  placedLessons,
  placementEvents,
  QUICK_CHECK_DAYS,
  QUICK_CHECKS_PER_DAY,
  recordScreen,
  SCREEN_SIZE,
  startSweep,
  trustedBands,
  validReadings,
  type Sweep,
} from './placement.ts'
import { DAY_MS } from './scheduler.ts'
import { startSession } from './session.ts'
import { DATA, lessonEvent, START } from './testing.ts'
import type { LessonWord } from './types.ts'
import homophones from './fixtures/homophones.json'

const stamp = (events: ReturnType<typeof placementEvents>, at = START): LearnerEvent[] =>
  events.map((event) => ({ ...event, at: new Date(at).toISOString() }) as LearnerEvent)

describe('the sweep', () => {
  it('skips lessons already done and samples each band in turn', () => {
    const state = replay([lessonEvent(1), lessonEvent(2)])
    const sweep = startSweep(DATA, state, 1)
    expect(sweep.remaining[0]).toHaveLength(18) // lessons 3-20 of the sample
    expect(sweep.remaining[1]).toEqual([247])
    const first = nextScreen(sweep)!
    expect(first.band).toBe(0)
    expect(first.lessons).toHaveLength(SCREEN_SIZE)
    const after = recordScreen(sweep, first, first.lessons.slice(0, 6))
    expect(nextScreen(after)!).toEqual({ band: 1, lessons: [247] })
  })

  it('closes a band when few of its words are tapped, and ends when all are closed', () => {
    let sweep = startSweep(DATA, emptyState(), 1)
    const screen = nextScreen(sweep)!
    sweep = recordScreen(sweep, screen, screen.lessons.slice(0, 2)) // 2 of 12: under a quarter
    expect(sweep.open[0]).toBe(false)
    sweep = recordScreen(sweep, nextScreen(sweep)!, [])
    expect(nextScreen(sweep)).toBeNull()
    expect(sweep.tapped).toEqual(screen.lessons.slice(0, 2))
  })
})

describe('checks', () => {
  const sweep = (tapped: number[]): Sweep => ({ remaining: [[], [], [], [], []], open: [false, false, false, false, false], tapped, shown: tapped, screens: 1, turn: 0 })

  it('are spread over the bands and capped', () => {
    const tapped = Array.from({ length: CHECK_COUNT + 4 }, (_, index) => index + 1).concat(247)
    const checks = pickChecks(sweep(tapped), 3)
    expect(checks).toHaveLength(CHECK_COUNT)
    expect(checks).toContain(247) // the only band-2 word is always checked
  })

  it('decide which bands are trusted, and wrong answers are never placed', () => {
    const tapped = sweep([1, 2, 3, 4, 247])
    const results = new Map([
      [1, true],
      [2, true],
      [3, true],
      [4, false],
      [247, false],
    ])
    expect(trustedBands(results, tapped)).toEqual(new Set([0])) // 3 of 4 right; band 1: 0 of 1
    expect(placedLessons(tapped, results)).toEqual([1, 2, 3])
  })

  it('keeps a colloquial pronunciation out of the wrong choices without changing the taught reading', () => {
    const word = DATA.words.get('这个')!
    expect(validReadings(word, DATA)).toContain('zhèi ge')
    expect(word.pinyin).toBe('zhe4 ge5')
  })

  it('never offer another dictionary reading of the word as a wrong answer', () => {
    // Without context 好 can be hào and 中 zhòng: either would be a fair answer.
    const data = { ...DATA, words: new Map([...DATA.words, ...(homophones.words as LessonWord[]).map((word) => [word.simplified, word] as const)]) }
    const offending: string[] = []
    for (const lesson of data.lessons) {
      const word = data.words.get(lesson.word)!
      const valid = new Set(word.entries.map((entry) => entry.display.toLowerCase()))
      if (word.simplified.length === 1) for (const reading of data.characters.get(word.simplified)?.readings ?? []) valid.add(reading.display.toLowerCase())
      for (const seed of Array.from({ length: 40 }, (_, index) => index)) {
        for (const option of pinyinOptions(lesson, data, seed)) {
          if (option !== word.display && valid.has(option.toLowerCase())) offending.push(`${word.simplified} ${option}`)
        }
      }
    }
    expect(offending).toEqual([])
  })

  it('offer the right pinyin among wrong ones with as many syllables', () => {
    const lesson = DATA.lessons.find((each) => each.word === '一个')!
    const options = pinyinOptions(lesson, DATA, 5)
    expect(options).toHaveLength(4)
    expect(options).toContain('yí ge')
    expect(new Set(options).size).toBe(4)
    expect(options.every((option) => option.split(' ').length === 2)).toBe(true)
  })
})

describe('placed lessons', () => {
  it('introduce their readings with spread quick checks, without counting as the day\'s lessons', () => {
    const lessons = Array.from({ length: 20 }, (_, index) => index + 1).concat(247)
    const state = replay(stamp(placementEvents(lessons, DATA)))
    expect(state.lessons.get(7)).toBe('placed')
    expect(state.introduced.get('了|liao3')).toBe(247)
    expect(state.lessonsByDay.size).toBe(0)
    const card = (word: string, pinyin: string) => state.cards.get(cardKey('read', word, pinyin))!
    expect(card('的', 'de5').due).toBe(START + QUICK_CHECK_DAYS * DAY_MS)
    // The 21st placed word is checked a day later: at most QUICK_CHECKS_PER_DAY a day.
    expect(QUICK_CHECKS_PER_DAY).toBe(20)
    expect(card('了解', 'liao3 jie3').due).toBe(START + (QUICK_CHECK_DAYS + 1) * DAY_MS)
    expect(state.cards.get(cardKey('choose', '了', 'liao3'))!.due).toBe(START + (QUICK_CHECK_DAYS + 1) * DAY_MS)
    expect(state.vocabulary.has('的|de5')).toBe(false) // placement says nothing about vocabulary
  })

  it('are skipped by sessions, which go on with the first lesson not placed', () => {
    const state = replay(stamp(placementEvents([1, 2, 3, 5], DATA)))
    const session = startSession(state, DATA, START + 60_000)
    expect(session.queue.filter((item) => item.type === 'lesson').slice(0, 2)).toEqual([
      { type: 'lesson', lesson: 4 },
      { type: 'lesson', lesson: 6 },
    ])
    // Untapped lessons stay ordinary lessons, and a full day's allowance remains.
    expect(session.queue.filter((item) => item.type === 'lesson')).toHaveLength(10)
    expect(applyEvent(state, lessonEvent(4)).lessons.get(4)).toBe('not_yet')
  })

  it('keeps bands as their own ranges', () => {
    expect([1, 100, 101, 600, 601, 1646].map(bandOf)).toEqual([0, 0, 1, 2, 3, 4])
  })
})

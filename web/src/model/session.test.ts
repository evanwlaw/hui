import { describe, expect, it } from 'vitest'
import { applyEvent, cardKey, emptyState, replay, type LearnerEvent, type Recognition } from './learner'
import { cardAtStep, DAY_MS } from './scheduler'
import { afterAnswer, newLessonLimit, progress, startSession, unlockedWords, type Item } from './session'
import { DATA, lessonEvent, readEvent, START } from './testing'

const firstLessons = (count: number, recognition: Recognition = 'not_yet'): LearnerEvent[] =>
  DATA.lessons.filter((lesson) => lesson.number <= count).map((lesson) => lessonEvent(lesson.number, recognition))

describe('newLessonLimit', () => {
  it('shrinks new lessons as the review backlog grows', () => {
    expect([0, 30, 65, 99, 100, 150].map((due) => newLessonLimit(due))).toEqual([10, 10, 5, 0, 0, 0])
  })
})

describe('unlockedWords', () => {
  it('unlocks words through their specific character readings', () => {
    expect(unlockedWords(replay(firstLessons(7)), DATA)).toEqual(['不是', '是不是', '不了'])
  })

  it('does not unlock 不了 (了 le5) when only 了 liao3 has been taught', () => {
    const state = replay([lessonEvent(7), lessonEvent(247)]) // 不 bu4; 了解: 了 liao3, 解 jie3
    expect(unlockedWords(state, DATA)).not.toContain('不了')
    expect(unlockedWords(state, DATA)).toContain('解')
  })

  it('matches the unlock lists of the export after lessons 1-20 in order', () => {
    const expected = DATA.lessons.filter((lesson) => lesson.number <= 20).flatMap((lesson) => lesson.unlocks)
    expect(new Set(unlockedWords(replay(firstLessons(20)), DATA))).toEqual(new Set(expected))
  })
})

describe('startSession', () => {
  it('gives a new learner ten lessons in teaching order', () => {
    const session = startSession(emptyState(), DATA, START)
    expect(session.queue.slice(0, 3)).toEqual([
      { type: 'lesson', lesson: 1 },
      { type: 'lesson', lesson: 2 },
      { type: 'lesson', lesson: 3 },
    ])
    expect(session.queue).toHaveLength(10)
  })

  it('counts lessons already done today', () => {
    const session = startSession(replay(firstLessons(4)), DATA, START + 60_000)
    expect(session.queue.filter((item) => item.type === 'lesson')).toHaveLength(6)
  })

  it('puts due reviews first and gives fewer new lessons when many are due', () => {
    const state = replay(firstLessons(10)) // 10 anchor words still being learned: due tomorrow
    const tomorrow = START + DAY_MS
    // 65 due cards: 55 more sample words due as well.
    const extra = [...DATA.words.values()].filter((word) => !state.cards.has(cardKey('read', word.simplified, word.pinyin)))
    for (const word of extra.slice(0, 55)) state.cards.set(cardKey('read', word.simplified, word.pinyin), cardAtStep(0, START))
    const session = startSession(state, DATA, tomorrow)
    const reviews = session.queue.filter((item) => item.type === 'read' && !item.first)
    expect(reviews).toHaveLength(65)
    expect(session.queue[0].type).toBe('read')
    expect(session.queue.filter((item) => item.type === 'lesson')).toHaveLength(newLessonLimit(65))
  })
})

describe('afterAnswer', () => {
  it('places the words a lesson unlocks right after it, then the anchor again if it is still being learned', () => {
    const state = replay(firstLessons(6, 'read_correct'))
    let session = startSession(state, DATA, START)
    expect(session.queue[0]).toEqual({ type: 'lesson', lesson: 7 })
    const item = session.queue[0]
    applyEvent(state, lessonEvent(7, 'not_yet'))
    session = afterAnswer(session, state, DATA, item, 'lesson')
    expect(session.queue.slice(0, 3)).toEqual([
      { type: 'read', word: '不是', first: true },
      { type: 'read', word: '是不是', first: true },
      { type: 'read', word: '不了', first: true },
    ])
    expect(session.queue[6]).toEqual({ type: 'read', word: '不', first: false })
    expect(session.wordsLeft).toBe(7)
  })

  it('does not repeat an anchor the learner read correctly before seeing the answer', () => {
    const state = replay(firstLessons(6, 'read_correct'))
    let session = startSession(state, DATA, START)
    applyEvent(state, lessonEvent(7, 'read_correct'))
    session = afterAnswer(session, state, DATA, session.queue[0], 'lesson')
    expect(session.queue.filter((item: Item) => item.type === 'read' && item.word === '不')).toHaveLength(0)
  })

  it('shows a missed card again a few cards later', () => {
    const session = { queue: [{ type: 'read', word: '不是', first: true }, ...Array.from({ length: 5 }, (_, n) => ({ type: 'lesson', lesson: 10 + n }))] as Item[], wordsLeft: 0 }
    const next = afterAnswer(session, emptyState(), DATA, session.queue[0], 'missed')
    expect(next.queue[3]).toEqual({ type: 'read', word: '不是', first: false })
  })
})

describe('progress', () => {
  it('separates what has been introduced from what has been mastered', () => {
    const state = replay([...firstLessons(7), readEvent('不是', 'got', START, true)])
    state.cards.set(cardKey('read', '我', 'wo3'), cardAtStep(3, START))
    const figures = progress(state, DATA, START)
    expect(figures).toMatchObject({ readingsIntroduced: 7, wordsIntroduced: 8, wordsMastered: 1, lessonsDone: 7 })
  })
})

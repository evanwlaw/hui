import { describe, expect, it } from 'vitest'
import { BLANK, canAsk, choiceQuestion, contextFor, distractors, hash, maskedMeaning, random, shuffle } from './choices.ts'
import { applyEvent, cardKey, emptyState, replay, type LearnerEvent } from './learner.ts'
import { DATA, lessonEvent, readEvent, START } from './testing.ts'

const lessons = (count: number): LearnerEvent[] => Array.from({ length: count }, (_, index) => lessonEvent(index + 1))

describe('choice cards', () => {
  it('need a second character before there is a wrong answer to offer', () => {
    expect(canAsk(replay(lessons(1)))).toBe(false)
    expect(canAsk(replay(lessons(2)))).toBe(true)
  })

  it('show a reading in a word the learner has met, else in its lesson word', () => {
    const state = replay(lessons(7))
    // 是 shi4 (lesson 4) has met no other word yet: its own lesson word, 是.
    expect(contextFor(state, DATA, '是', 'shi4', 0)).toEqual({ word: DATA.words.get('是'), position: 0 })
    applyEvent(state, readEvent('不是', 'got', START, true))
    expect(contextFor(state, DATA, '是', 'shi4', 0)).toEqual({ word: DATA.words.get('不是'), position: 1 })
  })

  it('offer introduced characters from nearby lessons as wrong answers, never the answer itself', () => {
    const state = replay(lessons(12))
    const 不 = DATA.words.get('不')!
    const wrong = distractors(state, DATA, '不', 不, 0)
    expect(wrong).toHaveLength(3)
    expect(wrong).not.toContain('不')
    // 不 is lesson 7: 在 (6) and 和 (8) are nearest.
    expect(wrong.slice(0, 2).sort()).toEqual(['和', '在'].sort())
  })

  it('never offer a character that makes another word with the same sound (他们, 她们)', () => {
    const state = replay(lessons(13))
    applyEvent(state, { ...lessonEvent(13), lesson: 22, word: '她', pinyin: 'ta1', readings: ['她|ta1'] } as LearnerEvent)
    const 他们 = DATA.words.get('他们')!
    expect(distractors(state, DATA, '他', 他们, 0, 30)).not.toContain('她')
    // Alone, 他 "he" and 她 "she" differ in meaning: 她 is a fair wrong answer.
    expect(distractors(state, DATA, '他', DATA.words.get('他')!, 0, 30)).toContain('她')
  })

  it('prefer characters the data lists as similar', () => {
    const state = replay(lessons(15))
    const data = { ...DATA, characters: new Map(DATA.characters) }
    data.characters.set('人', { ...data.characters.get('人')!, similar: ['入', '个', '他'] })
    const wrong = distractors(state, data, '人', DATA.words.get('人')!, 0)
    expect(wrong[0]).toBe('他') // 入 has not been introduced; 个 is not a lesson-15 character yet either
  })

  it('are the same question for the same card and review count, and vary between reviews', () => {
    const state = replay(lessons(12))
    const first = choiceQuestion(state, DATA, '不', 'bu4')
    expect(choiceQuestion(state, DATA, '不', 'bu4')).toEqual(first)
    expect(first.options).toContain('不')
    expect(new Set(first.options).size).toBe(4)
    const orders = new Set<string>()
    for (let reviews = 0; reviews < 6; reviews++) {
      state.cards.set(cardKey('choose', '不', 'bu4'), { ...state.cards.get(cardKey('choose', '不', 'bu4'))!, reviews })
      orders.add(choiceQuestion(state, DATA, '不', 'bu4').options.join(''))
    }
    expect(orders.size).toBeGreaterThan(1)
  })
})

describe('seeded helpers', () => {
  it('hash and shuffle are deterministic', () => {
    expect(hash('choose|行|hang2')).toBe(hash('choose|行|hang2'))
    expect(shuffle([1, 2, 3, 4, 5], random(7))).toEqual(shuffle([1, 2, 3, 4, 5], random(7)))
    expect(shuffle([1, 2, 3, 4, 5], random(7)).sort()).toEqual([1, 2, 3, 4, 5])
  })

  it('choose cards start due the next day, one per reading a lesson introduces', () => {
    const state = applyEvent(emptyState(), lessonEvent(18)) // 一个: 一 yi1 and 个 ge4
    expect(state.cards.get(cardKey('choose', '一', 'yi1'))?.due).toBe(START + 24 * 60 * 60 * 1000)
    expect(state.cards.has(cardKey('choose', '个', 'ge4'))).toBe(true)
  })
})

describe('maskedMeaning', () => {
  it('blanks the character asked for wherever the hint uses it', () => {
    const meaning = DATA.words.get('的')!.meaning
    expect(meaning).toContain('我的') // the curated hint quotes the character itself
    const masked = maskedMeaning(meaning, '的')
    expect(masked).not.toContain('的')
    expect(masked).toContain(`我${BLANK}`)
    expect(maskedMeaning('he; him', '他')).toBe('he; him')
  })
})

describe('lookalikes as wrong answers', () => {
  it('offers introduced lookalikes before characters from nearby lessons', () => {
    const state = replay(lessons(20)) // 他 (13) and 也 (14) are taught; 她 is not
    expect(DATA.characters.get('也')!.similar.slice(0, 2)).toEqual(['他', '她'])
    const wrong = distractors(state, DATA, '也', DATA.words.get('也')!, 0)
    expect(wrong[0]).toBe('他') // the lookalike, though 她 is not yet introduced
    expect(wrong).not.toContain('她')
  })
})

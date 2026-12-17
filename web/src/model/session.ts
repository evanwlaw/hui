// Today's session: due reviews first, then words unlocked earlier but not
// yet tried, then new lessons, each followed by the words it unlocks.

import { cardKey, localDay, type LearnerState } from './learner'
import { isMastered, type Grade } from './scheduler'
import { wordReadingKeys, type AppData } from './types'

export interface Settings {
  newLessonsPerDay: number
  newWordsPerDay: number // unlocked words tried for the first time
  backlogSoft: number // due reviews at which new lessons start to shrink
  backlogHard: number // due reviews at which new lessons stop
}

/** Starting values to tune, not measured optima (docs/roadmap.md, "Evaluation targets"). */
export const DEFAULT_SETTINGS: Settings = { newLessonsPerDay: 10, newWordsPerDay: 10, backlogSoft: 30, backlogHard: 100 }

/** How many words to show the learner at most for relearning, before moving it later. */
const RELEARN_GAP = 3

export type Item =
  | { type: 'lesson'; lesson: number }
  | { type: 'read'; word: string; first: boolean }
  | { type: 'meaning'; word: string }

export interface Session {
  queue: Item[]
  wordsLeft: number // unlocked words this session may still add
}

/**
 * Due reviews and the settings in; how many new lessons today may have out.
 * The full allowance up to backlogSoft due reviews, none from backlogHard,
 * and proportionally fewer in between (10 lessons: 30 due -> 10, 65 -> 5, 100 -> 0).
 */
export function newLessonLimit(dueReviews: number, settings: Settings = DEFAULT_SETTINGS): number {
  if (dueReviews <= settings.backlogSoft) return settings.newLessonsPerDay
  if (dueReviews >= settings.backlogHard) return 0
  const share = (settings.backlogHard - dueReviews) / (settings.backlogHard - settings.backlogSoft)
  return Math.floor(settings.newLessonsPerDay * share)
}

/** The state, the data and a time in; due cards out, most overdue first. */
export function dueItems(state: LearnerState, data: AppData, now: number): Item[] {
  const due: Array<[number, Item]> = []
  for (const [key, card] of state.cards) {
    if (card.due > now) continue
    const [kind, word] = key.split('|')
    if (!data.words.has(word)) continue
    due.push([card.due, kind === 'meaning' ? { type: 'meaning', word } : { type: 'read', word, first: false }])
  }
  return due.sort((a, b) => a[0] - b[0]).map(([, item]) => item)
}

/**
 * The state and data in; words the learner can now try for the first time,
 * most frequent first: every character reading the word uses has been
 * introduced, and the word has no read card yet. Readings are specific:
 * 不了 needs 了 le5, 了解 needs 了 liao3.
 */
export function unlockedWords(state: LearnerState, data: AppData): string[] {
  const words = [...data.words.values()].filter(
    (word) =>
      !state.cards.has(cardKey('read', word.simplified, word.pinyin)) &&
      wordReadingKeys(word).every((key) => state.introduced.has(key)),
  )
  return words.sort((a, b) => (a.frequency_rank ?? Infinity) - (b.frequency_rank ?? Infinity)).map((word) => word.simplified)
}

/** The state, data, time and settings in; today's session out. */
export function startSession(state: LearnerState, data: AppData, now: number, settings: Settings = DEFAULT_SETTINGS): Session {
  const reviews = dueItems(state, data, now)
  const today = localDay(now)
  const lessonsLeft = Math.max(0, newLessonLimit(reviews.length, settings) - (state.lessonsByDay.get(today) ?? 0))
  const wordsLeft = Math.max(0, settings.newWordsPerDay - (state.newWordsByDay.get(today) ?? 0))
  const pending = unlockedWords(state, data).slice(0, wordsLeft)
  const lessons = data.lessons.filter((lesson) => !state.lessons.has(lesson.number)).slice(0, lessonsLeft)
  return {
    queue: [
      ...reviews,
      ...pending.map((word): Item => ({ type: 'read', word, first: true })),
      ...lessons.map((lesson): Item => ({ type: 'lesson', lesson: lesson.number })),
    ],
    wordsLeft: wordsLeft - pending.length,
  }
}

function sameItem(a: Item, b: Item): boolean {
  if (a.type !== b.type) return false
  if (a.type === 'lesson' && b.type === 'lesson') return a.lesson === b.lesson
  return 'word' in a && 'word' in b && a.word === b.word
}

function insertAt(queue: Item[], index: number, items: Item[]): Item[] {
  const at = Math.min(index, queue.length)
  return [...queue.slice(0, at), ...items, ...queue.slice(at)]
}

/**
 * The session, the state after the answer's events, the data, the item just
 * answered and its result in; the session with that item removed, the words
 * a lesson unlocked placed right after it, and anything still being learned
 * shown again a few cards later.
 */
export function afterAnswer(
  session: Session,
  state: LearnerState,
  data: AppData,
  item: Item,
  result: Grade | 'lesson',
): Session {
  let queue = session.queue.filter((queued, index) => index > 0 || !sameItem(queued, item))
  let wordsLeft = session.wordsLeft
  if (item.type === 'lesson') {
    const lesson = data.lessons.find((each) => each.number === item.lesson)
    const queued = new Set(queue.flatMap((queuedItem) => (queuedItem.type === 'read' ? [queuedItem.word] : [])))
    const unlocked = unlockedWords(state, data)
      .filter((word) => !queued.has(word))
      .slice(0, wordsLeft)
    wordsLeft -= unlocked.length
    queue = insertAt(queue, 0, unlocked.map((word): Item => ({ type: 'read', word, first: true })))
    const anchor = lesson && state.cards.get(cardKey('read', lesson.word, lesson.pinyin))
    if (lesson && anchor && anchor.step < 0) {
      queue = insertAt(queue, unlocked.length + RELEARN_GAP, [{ type: 'read', word: lesson.word, first: false }])
    }
  } else if (result === 'missed') {
    queue = insertAt(queue, RELEARN_GAP, [item.type === 'read' ? { ...item, first: false } : item])
  }
  return { queue, wordsLeft }
}

export interface Progress {
  readingsIntroduced: number
  wordsIntroduced: number
  wordsMastered: number
  newVocabulary: number
  dueNow: number
  lessonsDone: number
  lessonsTotal: number
}

/** The state, data and time in; progress figures for the home screen out. */
export function progress(state: LearnerState, data: AppData, now: number): Progress {
  const readCards = [...state.cards].filter(([key]) => key.startsWith('read|'))
  return {
    readingsIntroduced: state.introduced.size,
    wordsIntroduced: readCards.length,
    wordsMastered: readCards.filter(([, card]) => isMastered(card)).length,
    newVocabulary: [...state.vocabulary.values()].filter((answer) => answer === 'new').length,
    dueNow: dueItems(state, data, now).length,
    lessonsDone: state.lessons.size,
    lessonsTotal: data.lessons.length,
  }
}

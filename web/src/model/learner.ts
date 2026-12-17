// What the learner knows, rebuilt from the review log.
//
// Three kinds of knowledge are kept apart (docs/learning-design.md):
//   pronunciation recall  per word and reading: "read" cards
//   vocabulary            per word and reading: the learner's answer to
//                         "Do you know this word when you hear it?", and
//                         "meaning" cards for words new to them
//   character readings    introduced by lessons; first attempts at unlocked
//                         words are kept as evidence about them
// A word made of introduced characters is still unlearned until it has its
// own card.

import { cardAtStep, learningCard, QUICK_CHECK_STEP, schedule, type CardState, type Grade } from './scheduler'

/** How the learner did on "Can you read it?", asked before the answer is shown. */
export type Recognition = 'read_correct' | 'read_wrong' | 'not_yet'
export type Vocabulary = 'known' | 'new'
export type CardKind = 'read' | 'meaning'

export type LearnerEvent =
  | {
      at: string
      kind: 'lesson'
      lesson: number
      word: string
      pinyin: string
      readings: string[] // the character readings it introduces: ["一|yi1", "个|ge4"]
      recognition: Recognition
    }
  | { at: string; kind: 'vocab'; word: string; pinyin: string; answer: Vocabulary }
  | { at: string; kind: 'review'; card: CardKind; word: string; pinyin: string; answer: Grade; first: boolean }

/** An event before it is time-stamped (each variant without "at"). */
export type UnstampedEvent = LearnerEvent extends infer Event ? (Event extends unknown ? Omit<Event, 'at'> : never) : never

export interface FirstAttempt {
  word: string
  pinyin: string
  answer: Grade
  at: string
}

export interface LearnerState {
  cards: Map<string, CardState> // cardKey -> state
  introduced: Map<string, number> // "行|hang2" -> lesson number
  lessons: Map<number, Recognition> // lessons done and how recognition went
  vocabulary: Map<string, Vocabulary> // wordKey -> answer
  firstAttempts: FirstAttempt[]
  lessonsByDay: Map<string, number> // local date -> lessons done that day
  newWordsByDay: Map<string, number> // local date -> unlocked words first tried that day
}

/** A word and its reading in; the key used for vocabulary ("银行|yin2 hang2"). */
export function wordKey(word: string, pinyin: string): string {
  return `${word}|${pinyin}`
}

/** A card kind, word and reading in; the card's key ("read|不是|bu4 shi4"). */
export function cardKey(kind: CardKind, word: string, pinyin: string): string {
  return `${kind}|${word}|${pinyin}`
}

/** A time in; its local calendar date ("2026-12-18"). */
export function localDay(time: number): string {
  const date = new Date(time)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function emptyState(): LearnerState {
  return {
    cards: new Map(),
    introduced: new Map(),
    lessons: new Map(),
    vocabulary: new Map(),
    firstAttempts: [],
    lessonsByDay: new Map(),
    newWordsByDay: new Map(),
  }
}

function increment(counts: Map<string, number>, key: string): void {
  counts.set(key, (counts.get(key) ?? 0) + 1)
}

/**
 * A state and one event in; the state updated in place.
 *
 * Lesson: its readings become introduced and the anchor word gets a read
 * card. Read correctly before seeing the answer: the card starts with a
 * quick check in 3 days. Otherwise it is being learned and comes back later
 * in the session. Vocabulary "new": a meaning card due the next day.
 * Review: the card is scheduled; a first attempt at an unlocked word creates
 * its card and is kept as evidence.
 */
export function applyEvent(state: LearnerState, event: LearnerEvent): LearnerState {
  const time = Date.parse(event.at)
  if (event.kind === 'lesson') {
    state.lessons.set(event.lesson, event.recognition)
    for (const reading of event.readings) {
      if (!state.introduced.has(reading)) state.introduced.set(reading, event.lesson)
    }
    const key = cardKey('read', event.word, event.pinyin)
    if (!state.cards.has(key)) {
      state.cards.set(key, event.recognition === 'read_correct' ? cardAtStep(QUICK_CHECK_STEP, time) : learningCard(time))
    }
    increment(state.lessonsByDay, localDay(time))
  } else if (event.kind === 'vocab') {
    state.vocabulary.set(wordKey(event.word, event.pinyin), event.answer)
    const key = cardKey('meaning', event.word, event.pinyin)
    if (event.answer === 'new' && !state.cards.has(key)) state.cards.set(key, cardAtStep(0, time))
  } else {
    const key = cardKey(event.card, event.word, event.pinyin)
    const card = state.cards.get(key) ?? learningCard(time)
    if (event.first) {
      state.firstAttempts.push({ word: event.word, pinyin: event.pinyin, answer: event.answer, at: event.at })
      increment(state.newWordsByDay, localDay(time))
    }
    state.cards.set(key, schedule(card, event.answer, time))
  }
  return state
}

/** The review log in; the learner's state out. */
export function replay(events: LearnerEvent[]): LearnerState {
  return events.reduce(applyEvent, emptyState())
}

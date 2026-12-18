// Helpers for tests: the real-data sample and events built from it.

import sample from './fixtures/sample.json'
import type { LearnerEvent, Recognition, Vocabulary } from './learner.ts'
import type { Grade } from './scheduler.ts'
import { indexData, readingKey, type AppData, type Lesson, type LessonCharacter, type LessonWord } from './types.ts'

export const DATA: AppData = indexData(
  sample.lessons as Lesson[],
  sample.words as LessonWord[],
  sample.characters as LessonCharacter[],
)

export const START = Date.parse('2026-12-18T09:00:00')

export function lessonNumbered(number: number): Lesson {
  const lesson = DATA.lessons.find((each) => each.number === number)
  if (!lesson) throw new Error(`no lesson ${number} in the sample`)
  return lesson
}

export function lessonEvent(number: number, recognition: Recognition = 'not_yet', at = START): LearnerEvent {
  const lesson = lessonNumbered(number)
  return {
    at: new Date(at).toISOString(),
    kind: 'lesson',
    lesson: lesson.number,
    word: lesson.word,
    pinyin: lesson.pinyin,
    readings: lesson.new.map((reading) => readingKey(reading.character, reading.pinyin)),
    recognition,
  }
}

export function vocabEvent(word: string, answer: Vocabulary, at = START): LearnerEvent {
  return { at: new Date(at).toISOString(), kind: 'vocab', word, pinyin: DATA.words.get(word)!.pinyin, answer }
}

export function readEvent(word: string, answer: Grade, at = START, first = false): LearnerEvent {
  return { at: new Date(at).toISOString(), kind: 'review', card: 'read', word, pinyin: DATA.words.get(word)!.pinyin, answer, first }
}

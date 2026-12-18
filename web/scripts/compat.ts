// Progress across a curriculum revision: a learner who did every lesson of
// an earlier MVP export, replayed against the current one.
//
//   node scripts/compat.ts OLD_MVP_FOLDER [CURRENT_MVP_FOLDER]
//
// Checks that the log replays, that every due card belongs to the current
// curriculum and can be shown, and reports which lessons the learner is
// asked to do again (their anchor or reading changed). Exits 1 on a failure.

import { readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { choiceQuestion } from '../src/model/choices.ts'
import { reconcile } from '../src/model/curriculum.ts'
import { replay, type LearnerEvent } from '../src/model/learner.ts'
import { DAY_MS } from '../src/model/scheduler.ts'
import { dueItems, isLessonDone } from '../src/model/session.ts'
import { indexData, readingKey, type Lesson } from '../src/model/types.ts'

const [oldFolder, currentFolder] = [resolve(process.argv[2]), resolve(process.argv[3] ?? process.env.HUIYI_DATA ?? '../data/build/mvp')]
const read = (folder: string, name: string) => JSON.parse(readFileSync(join(folder, name), 'utf-8'))
const data = indexData(read(currentFolder, 'lessons.json'), read(currentFolder, 'lesson_words.json'), read(currentFolder, 'lesson_characters.json'))
const oldLessons: Lesson[] = read(oldFolder, 'lessons.json')
const start = Date.parse('2027-01-04T09:00:00')
const events: LearnerEvent[] = oldLessons.map((lesson, index) => ({
  at: new Date(start + Math.floor(index / 10) * DAY_MS).toISOString(),
  kind: 'lesson',
  lesson: lesson.number,
  word: lesson.word,
  pinyin: lesson.pinyin,
  readings: lesson.new.map((reading) => readingKey(reading.character, reading.pinyin)),
  recognition: 'not_yet',
}))
const state = replay(reconcile(events, data))
// The log has lessons and no reviews, so the state never changes: a card due
// on one day is due on every later day, and a choice question depends only on
// the state. Checking the cards due on the last day covers every day before it.
const failures: string[] = []
const last = start + (Math.ceil(oldLessons.length / 10) + 60) * DAY_MS
const due = dueItems(state, data, last)
for (const item of due) {
  if (item.type !== 'choose') continue
  try {
    choiceQuestion(state, data, item.character, item.pinyin)
  } catch (error) {
    failures.push(`${item.character} ${item.pinyin}: ${(error as Error).message}`)
  }
}
const again = data.lessons.filter((lesson) => !isLessonDone(state, lesson))
console.log(`${oldLessons.length} earlier lessons replayed against ${data.lessons.length} current lessons`)
console.log(`lessons to do again: ${again.length}  ${again.map((lesson) => `${lesson.number} ${lesson.word} ${lesson.pinyin}`).join(' · ')}`)
console.log(`due cards: ${due.length} (${due.filter((item) => item.type === 'choose').length} choice cards checked)`)
console.log(`choice cards that could not be shown: ${new Set(failures).size}`)
for (const failure of [...new Set(failures)].slice(0, 10)) console.log(`  ${failure}`)
if (failures.length > 0) process.exit(1)

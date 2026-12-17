// The app's data, as written by `python -m pipeline.mvp`.
// See docs/learning-design.md, "Data for the app".

export interface NewReading {
  character: string
  pinyin: string // tone numbers, lower case: "hang2"
}

export interface SayItIn {
  character: string
  pinyin: string
  words: string[]
}

export interface Lesson {
  number: number
  word: string // the anchor word
  pinyin: string // the anchor word's taught reading, tone numbers
  new: NewReading[]
  say_it_in: SayItIn[]
  unlocks: string[] // words readable once this lesson is done (in lesson order)
}

export interface Entry {
  pinyin: string
  display: string
  traditional: string
  definitions: string[]
  proper_name: boolean
  is_surname: boolean
}

export interface LessonWord {
  simplified: string
  traditional: string // "" when it is the same as simplified
  pinyin: string // lexical reading, tone numbers
  display: string // tone marks, with the spoken tone changes of 一 and 不
  meaning: string
  character_readings: string[]
  frequency_rank: number | null
  depends_on_g2pw: boolean
  audio: string // "word", "via:真的" or "none"
  entries: Entry[]
}

export interface CharacterReading {
  pinyin: string
  display: string
  meaning: string
  lesson: number | null
}

export interface LessonCharacter {
  simplified: string
  traditional: string[]
  readings: CharacterReading[]
}

export interface AppData {
  lessons: Lesson[]
  words: Map<string, LessonWord>
  characters: Map<string, LessonCharacter>
}

/** The raw files in; the app's indexed data out. */
export function indexData(lessons: Lesson[], words: LessonWord[], characters: LessonCharacter[]): AppData {
  return {
    lessons,
    words: new Map(words.map((word) => [word.simplified, word])),
    characters: new Map(characters.map((record) => [record.simplified, record])),
  }
}

/** A character and its reading in; the key used for character readings ("行|hang2"). */
export function readingKey(character: string, pinyin: string): string {
  return `${character}|${pinyin}`
}

/** A word in; the keys of the character readings it uses, without repeats (妈妈 -> ["妈|ma1"]). */
export function wordReadingKeys(word: LessonWord): string[] {
  const characters = Array.from(word.simplified)
  return [...new Set(characters.map((character, index) => readingKey(character, word.character_readings[index])))]
}

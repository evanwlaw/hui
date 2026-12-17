// The three Phase 1 cards (docs/learning-design.md, "Cards").

import { useState } from 'react'
import { Answer, Choices, Hanzi } from './components'
import type { Recognition, UnstampedEvent, Vocabulary } from './model/learner'
import type { Grade } from './model/scheduler'
import { readingKey, type AppData, type Lesson, type LessonWord } from './model/types'

type Emit = (events: UnstampedEvent[], result: Grade | 'lesson') => void

const VOCABULARY_QUESTION = 'Do you know this word when you hear it?'

function VocabularyQuestion({ onAnswer }: { onAnswer: (answer: Vocabulary) => void }) {
  return (
    <div className="question">
      <p>{VOCABULARY_QUESTION}</p>
      <Choices
        choices={[
          { label: 'I know this word', onClick: () => onAnswer('known'), tone: 'good' },
          { label: 'New to me', onClick: () => onAnswer('new') },
        ]}
      />
    </div>
  )
}

/**
 * Lesson card. Recognition is assessed before the answer is shown: "Can you
 * read it?" If yes, the learner says it, then checks and reports whether
 * they were right. Then, separately, whether they know the word by ear.
 */
export function LessonCard({
  lesson,
  data,
  voice,
  onDone,
}: {
  lesson: Lesson
  data: AppData
  voice: SpeechSynthesisVoice | null
  onDone: Emit
}) {
  const [step, setStep] = useState<'ask' | 'try' | 'verify' | 'vocabulary'>('ask')
  const [recognition, setRecognition] = useState<Recognition>('not_yet')
  const word = data.words.get(lesson.word)!
  const newCharacters = lesson.new.map((reading) => reading.character)
  const revealed = step === 'verify' || step === 'vocabulary'

  const finish = (answer: Vocabulary) =>
    onDone(
      [
        {
          kind: 'lesson',
          lesson: lesson.number,
          word: word.simplified,
          pinyin: word.pinyin,
          readings: lesson.new.map((reading) => readingKey(reading.character, reading.pinyin)),
          recognition,
        },
        { kind: 'vocab', word: word.simplified, pinyin: word.pinyin, answer },
      ],
      'lesson',
    )

  return (
    <article className="card lesson-card" data-testid="lesson-card">
      <header className="card-label">New character · lesson {lesson.number}</header>
      <Hanzi word={word.simplified} highlight={word.simplified.length > 1 ? newCharacters : []} />
      {step === 'ask' && (
        <div className="question">
          <p>Can you read it?</p>
          <Choices
            choices={[
              { label: 'Yes, test me', onClick: () => setStep('try'), tone: 'good' },
              {
                label: 'Not yet',
                onClick: () => {
                  setRecognition('not_yet')
                  setStep('vocabulary')
                },
              },
            ]}
          />
        </div>
      )}
      {step === 'try' && (
        <div className="question">
          <p>Say it aloud, then check.</p>
          <Choices choices={[{ label: 'Check', onClick: () => setStep('verify') }]} />
        </div>
      )}
      {revealed && (
        <>
          <Answer word={word} voice={voice} />
          {word.simplified.length > 1 && <NewReadings lesson={lesson} data={data} />}
          <SayItIn lesson={lesson} data={data} />
        </>
      )}
      {step === 'verify' && (
        <div className="question">
          <p>Were you right?</p>
          <Choices
            choices={[
              {
                label: 'Yes',
                onClick: () => {
                  setRecognition('read_correct')
                  setStep('vocabulary')
                },
                tone: 'good',
              },
              {
                label: 'No',
                onClick: () => {
                  setRecognition('read_wrong')
                  setStep('vocabulary')
                },
              },
            ]}
          />
        </div>
      )}
      {step === 'vocabulary' && <VocabularyQuestion onAnswer={finish} />}
    </article>
  )
}

function NewReadings({ lesson, data }: { lesson: Lesson; data: AppData }) {
  return (
    <ul className="new-readings">
      {lesson.new.map((reading) => {
        const record = data.characters.get(reading.character)?.readings.find((each) => each.pinyin === reading.pinyin)
        return (
          <li key={reading.character}>
            New: <Hanzi word={reading.character} size="small" /> <span className="pinyin">{record?.display}</span>{' '}
            {record?.meaning}
          </li>
        )
      })}
    </ul>
  )
}

function SayItIn({ lesson, data }: { lesson: Lesson; data: AppData }) {
  const groups = lesson.say_it_in.filter((group) => group.words.length > 0)
  if (groups.length === 0) return null
  return (
    <div className="say-it-in">
      {groups.map((group) => (
        <p key={group.character}>
          You say <Hanzi word={group.character} size="small" /> in:{' '}
          {group.words.map((name, index) => (
            <span key={name} className="example">
              {index > 0 && ' · '}
              <Hanzi word={name} size="small" highlight={[group.character]} />{' '}
              <span className="pinyin">{data.words.get(name)?.display}</span>
            </span>
          ))}
        </p>
      ))}
    </div>
  )
}

/**
 * Reading card: pronunciation recall for one word and its specific reading.
 * The learner reads aloud, then reveals and grades. The first time they meet
 * an unlocked word, they are also asked whether they know it by ear.
 */
export function ReadCard({
  word,
  first,
  askVocabulary,
  voice,
  onDone,
}: {
  word: LessonWord
  first: boolean
  askVocabulary: boolean
  voice: SpeechSynthesisVoice | null
  onDone: Emit
}) {
  const [step, setStep] = useState<'front' | 'grade' | 'vocabulary'>('front')
  const [grade, setGrade] = useState<Grade>('got')
  const review = (answer: Grade): UnstampedEvent => ({
    kind: 'review',
    card: 'read',
    word: word.simplified,
    pinyin: word.pinyin,
    answer,
    first,
  })
  const graded = (answer: Grade) => {
    if (askVocabulary) {
      setGrade(answer)
      setStep('vocabulary')
    } else {
      onDone([review(answer)], answer)
    }
  }
  return (
    <article className="card read-card" data-testid="read-card">
      <header className="card-label">{first ? 'New word · you have learned every character in it' : 'Read'}</header>
      <Hanzi word={word.simplified} />
      {step === 'front' ? (
        <div className="question">
          <p>Read it aloud, then check.</p>
          <Choices choices={[{ label: 'Show answer', onClick: () => setStep('grade') }]} />
        </div>
      ) : (
        <Answer word={word} voice={voice} />
      )}
      {step === 'grade' && (
        <div className="question">
          <p>How did you do?</p>
          <Choices
            choices={[
              { label: 'Missed', onClick: () => graded('missed'), tone: 'bad' },
              { label: 'Close', hint: 'right sound, unsure tone', onClick: () => graded('close') },
              { label: 'Got it', onClick: () => graded('got'), tone: 'good' },
            ]}
          />
        </div>
      )}
      {step === 'vocabulary' && (
        <VocabularyQuestion
          onAnswer={(answer) => onDone([review(grade), { kind: 'vocab', word: word.simplified, pinyin: word.pinyin, answer }], grade)}
        />
      )}
    </article>
  )
}

/** Meaning card, for words the learner said were new to them: vocabulary only. */
export function MeaningCard({ word, voice, onDone }: { word: LessonWord; voice: SpeechSynthesisVoice | null; onDone: Emit }) {
  const [shown, setShown] = useState(false)
  const review = (answer: Grade) =>
    onDone([{ kind: 'review', card: 'meaning', word: word.simplified, pinyin: word.pinyin, answer, first: false }], answer)
  return (
    <article className="card meaning-card" data-testid="meaning-card">
      <header className="card-label">Meaning</header>
      <Hanzi word={word.simplified} />
      {!shown ? (
        <div className="question">
          <p className="pinyin">{word.display}</p>
          <p>What does it mean?</p>
          <Choices choices={[{ label: 'Show meaning', onClick: () => setShown(true) }]} />
        </div>
      ) : (
        <>
          <Answer word={word} voice={voice} />
          <Choices
            choices={[
              { label: 'Missed', onClick: () => review('missed'), tone: 'bad' },
              { label: 'Got it', onClick: () => review('got'), tone: 'good' },
            ]}
          />
        </>
      )}
    </article>
  )
}

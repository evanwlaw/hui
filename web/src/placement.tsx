// The placement page (#/placement): the learner taps the words they can
// read, a sample of those comes back as pinyin questions, and the words that
// hold up are placed (model/placement.ts).

import { useMemo, useState } from 'react'
import { Choices, Hanzi, Kbd, ReadingContext } from './components.tsx'
import { key, position, PRIMARY, useShortcut, type Shortcut } from './keys.ts'
import type { LearnerState, UnstampedEvent } from './model/learner.ts'
import {
  nextScreen,
  pickChecks,
  pinyinOptions,
  placedLessons,
  placementEvents,
  placementSeed,
  QUICK_CHECK_DAYS,
  QUICK_CHECKS_PER_DAY,
  recordScreen,
  startSweep,
  type Screen,
  type Sweep,
} from './model/placement.ts'
import type { AppData } from './model/types.ts'
import { Page } from './pages.tsx'

/** Word keys follow the keyboard's rows, so a screen of 12 maps onto three rows of four. */
const WORD_KEYS: Shortcut[] = [...'QWERASDFZXCV'].map((letter) => key(letter))

type Stage =
  | { name: 'intro' }
  | { name: 'sweep'; sweep: Sweep; screen: Screen; tapped: number[] }
  | { name: 'check'; sweep: Sweep; checks: number[]; results: Map<number, boolean> }
  | { name: 'result'; sweep: Sweep; results: Map<number, boolean> }
  | { name: 'done'; placed: number }

export function PlacementPage({ data, state, onPlace }: { data: AppData; state: LearnerState; onPlace: (events: UnstampedEvent[]) => void }) {
  const seed = useMemo(() => placementSeed(String(Date.now())), [])
  const [stage, setStage] = useState<Stage>({ name: 'intro' })

  const toChecks = (sweep: Sweep) => {
    const checks = pickChecks(sweep, seed)
    setStage(checks.length > 0 ? { name: 'check', sweep, checks, results: new Map() } : { name: 'result', sweep, results: new Map() })
  }
  const showScreen = (sweep: Sweep) => {
    const screen = nextScreen(sweep)
    if (screen) setStage({ name: 'sweep', sweep, screen, tapped: [] })
    else toChecks(sweep)
  }

  return (
    <Page title="What can you read already?">
      <div data-testid="placement" data-stage={stage.name}>
        {stage.name === 'intro' && <Intro onStart={() => showScreen(startSweep(data, state, seed))} />}
        {stage.name === 'sweep' && (
          <SweepScreen
            key={stage.sweep.screens}
            data={data}
            screen={stage.screen}
            tapped={stage.tapped}
            onToggle={(lesson) =>
              setStage({
                ...stage,
                tapped: stage.tapped.includes(lesson) ? stage.tapped.filter((each) => each !== lesson) : [...stage.tapped, lesson],
              })
            }
            onNext={() => showScreen(recordScreen(stage.sweep, stage.screen, stage.tapped))}
            onFinish={() => toChecks(recordScreen(stage.sweep, stage.screen, stage.tapped))}
            screens={stage.sweep.screens}
          />
        )}
        {stage.name === 'check' && (
          <CheckQuestion
            key={stage.results.size}
            data={data}
            lesson={stage.checks[stage.results.size]}
            number={stage.results.size + 1}
            total={stage.checks.length}
            seed={seed + stage.results.size}
            onAnswer={(right) => {
              const results = new Map(stage.results).set(stage.checks[stage.results.size], right)
              setStage(results.size < stage.checks.length ? { ...stage, results } : { name: 'result', sweep: stage.sweep, results })
            }}
          />
        )}
        {stage.name === 'result' && (
          <Result
            data={data}
            sweep={stage.sweep}
            results={stage.results}
            onPlace={(lessons) => {
              onPlace(placementEvents(lessons, data))
              setStage({ name: 'done', placed: lessons.length })
            }}
          />
        )}
        {stage.name === 'done' && (
          <section>
            <p>
              {stage.placed} {stage.placed === 1 ? 'word is' : 'words are'} placed. Lessons continue with the words you didn't tap.
            </p>
            <p>
              <a className="button primary" href="#/">
                Home
              </a>
            </p>
          </section>
        )}
      </div>
    </Page>
  )
}

function Intro({ onStart }: { onStart: () => void }) {
  useShortcut(PRIMARY, onStart)
  return (
    <section className="prose">
      <p>
        If you can already read some words, you can skip their lessons. You'll see screens of words, common ones and rarer
        ones mixed. Tap each word you can read aloud with confidence; leave the rest. Then a few of the words you tapped come
        back as quick pinyin questions.
      </p>
      <p>
        Words you place aren't skipped for good: each comes back as a quick check within a few days, and a word you miss
        there goes back into review. It takes a few minutes, and you can stop tapping at any point.
      </p>
      <Choices choices={[{ label: 'Begin', onClick: onStart, tone: 'primary', shortcut: PRIMARY }]} />
    </section>
  )
}

function SweepScreen({
  data,
  screen,
  tapped,
  screens,
  onToggle,
  onNext,
  onFinish,
}: {
  data: AppData
  screen: Screen
  tapped: number[]
  screens: number
  onToggle: (lesson: number) => void
  onNext: () => void
  onFinish: () => void
}) {
  const lessons = new Map(data.lessons.map((lesson) => [lesson.number, lesson]))
  return (
    <section>
      <p>Tap the words you can read. Screen {screens + 1}.</p>
      <div className="word-grid" role="group" aria-label="Words">
        {screen.lessons.map((number, index) => (
          <WordToggle
            key={number}
            word={lessons.get(number)!.word}
            on={tapped.includes(number)}
            shortcut={WORD_KEYS[index]}
            onToggle={() => onToggle(number)}
          />
        ))}
      </div>
      <Choices
        choices={[
          { label: tapped.length === 0 ? 'None of these' : 'Next', onClick: onNext, tone: 'primary', shortcut: PRIMARY },
        ]}
      />
      {screens > 0 && (
        <p>
          <button type="button" className="link" onClick={onFinish}>
            Stop tapping and go to the check
          </button>
        </p>
      )}
    </section>
  )
}

function WordToggle({ word, on, shortcut, onToggle }: { word: string; on: boolean; shortcut: Shortcut; onToggle: () => void }) {
  useShortcut(shortcut, onToggle)
  return (
    <button type="button" className={`word-toggle ${on ? 'on' : ''}`} aria-pressed={on} onClick={onToggle}>
      <span lang="zh-CN">{word}</span>
      <Kbd shortcut={shortcut} />
    </button>
  )
}

function CheckQuestion({
  data,
  lesson,
  number,
  total,
  seed,
  onAnswer,
}: {
  data: AppData
  lesson: number
  number: number
  total: number
  seed: number
  onAnswer: (right: boolean) => void
}) {
  const record = data.lessons.find((each) => each.number === lesson)!
  const word = data.words.get(record.word)!
  const options = useMemo(() => pinyinOptions(record, data, seed), [record, data, seed])
  return (
    <article className="card" data-testid="placement-check">
      <header className="card-label">
        Check {number} of {total}
      </header>
      <Hanzi word={word.simplified} />
      <ReadingContext word={word} />
      <p>How do you read it?</p>
      <div className="pinyin-choices">
        <Choices
        choices={options.map((option, index) => ({
          label: option,
          onClick: () => onAnswer(option === word.display),
          shortcut: position(index),
        }))}
        />
      </div>
    </article>
  )
}

function Result({
  data,
  sweep,
  results,
  onPlace,
}: {
  data: AppData
  sweep: Sweep
  results: Map<number, boolean>
  onPlace: (lessons: number[]) => void
}) {
  const placed = placedLessons(sweep, results)
  const right = [...results.values()].filter(Boolean).length
  const missed = [...results.values()].filter((each) => !each).length
  const untrusted = sweep.tapped.length - placed.length - missed
  const days = Math.ceil(placed.length / QUICK_CHECKS_PER_DAY)
  const confirm = () => onPlace(placed)
  useShortcut(PRIMARY, confirm, placed.length > 0)
  const words = (lessons: number[]) =>
    lessons.map((number) => data.lessons.find((lesson) => lesson.number === number)!.word).join('、')
  return (
    <section data-testid="placement-result">
      <p>
        You tapped {sweep.tapped.length} of {sweep.shown.length} words
        {results.size > 0 && ` and read ${right} of ${results.size} in the check`}.
      </p>
      {placed.length > 0 ? (
        <>
          <p>
            {placed.length} {placed.length === 1 ? 'word' : 'words'} can skip {placed.length === 1 ? 'its lesson' : 'their lessons'}. Each
            comes back as a quick check
            {days > 1 ? `, about ${QUICK_CHECKS_PER_DAY} a day from day ${QUICK_CHECK_DAYS}.` : ` in ${QUICK_CHECK_DAYS} days.`}
          </p>
          <p className="placed-words" lang="zh-CN">
            {words(placed)}
          </p>
        </>
      ) : (
        <p>No words to place. Lessons start from the beginning.</p>
      )}
      {missed > 0 && (
        <p className="note">
          {missed} {missed === 1 ? 'word was' : 'words were'} read differently in the check, so {missed === 1 ? 'it stays a lesson' : 'they stay lessons'}.
        </p>
      )}
      {untrusted > 0 && (
        <p className="note">
          {untrusted} more tapped {untrusted === 1 ? 'word stays a lesson' : 'words stay lessons'}: too many checks among words of
          similar frequency were missed to trust the taps.
        </p>
      )}
      {placed.length > 0 ? (
        <Choices choices={[{ label: `Place ${placed.length} ${placed.length === 1 ? 'word' : 'words'}`, onClick: confirm, tone: 'primary', shortcut: PRIMARY }]} />
      ) : (
        <p>
          <a className="button primary" href="#/">
            Home
          </a>
        </p>
      )}
    </section>
  )
}

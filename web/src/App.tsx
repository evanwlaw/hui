import { useEffect, useMemo, useState } from 'react'
import { useMandarinVoice } from './audio'
import { LessonCard, MeaningCard, ReadCard } from './cards'
import { applyEvent, replay, wordKey, type LearnerEvent, type LearnerState, type UnstampedEvent } from './model/learner'
import type { Grade } from './model/scheduler'
import { afterAnswer, progress, startSession, type Item, type Session } from './model/session'
import { loadEvents, saveEvents, STORAGE_KEY } from './model/storage'
import { indexData, type AppData } from './model/types'

async function loadData(): Promise<AppData> {
  const fetchJson = async (name: string) => {
    const response = await fetch(`${import.meta.env.BASE_URL}${name}`)
    if (!response.ok) throw new Error(`${name}: ${response.status}`)
    return response.json()
  }
  const [lessons, words, characters] = await Promise.all(
    ['lessons.json', 'lesson_words.json', 'lesson_characters.json'].map(fetchJson),
  )
  return indexData(lessons, words, characters)
}

interface Tally {
  cards: number
  lessons: number
  reads: number
  readsGot: number
  firstTries: number
  firstTriesGot: number
}

const EMPTY_TALLY: Tally = { cards: 0, lessons: 0, reads: 0, readsGot: 0, firstTries: 0, firstTriesGot: 0 }

export default function App() {
  const [data, setData] = useState<AppData | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [events, setEvents] = useState<LearnerEvent[]>([])
  const [storageError, setStorageError] = useState<string | null>(null)
  const [session, setSession] = useState<Session | null>(null)
  const [tally, setTally] = useState<Tally>(EMPTY_TALLY)
  const voice = useMandarinVoice()

  useEffect(() => {
    loadData().then(setData, (error: Error) => setLoadError(error.message))
    try {
      setEvents(loadEvents())
    } catch (error) {
      setStorageError((error as Error).message)
    }
  }, [])

  const state: LearnerState = useMemo(() => replay(events), [events])

  if (loadError) {
    return (
      <main className="page">
        <h1>HUIYI</h1>
        <p className="error">
          The lesson data could not be loaded ({loadError}). Build it with <code>python -m pipeline.mvp</code>, then reload.
        </p>
      </main>
    )
  }
  if (!data) return <main className="page">Loading…</main>
  if (storageError) {
    return (
      <main className="page">
        <h1>HUIYI</h1>
        <p className="error">
          {storageError} It was left untouched in this browser's storage under <code>{STORAGE_KEY}</code>.
        </p>
      </main>
    )
  }

  const answer = (item: Item, newEvents: UnstampedEvent[], result: Grade | 'lesson') => {
    const at = new Date().toISOString()
    const stamped = newEvents.map((event) => ({ ...event, at }) as LearnerEvent)
    const nextEvents = [...events, ...stamped]
    saveEvents(nextEvents)
    setEvents(nextEvents)
    const nextState = stamped.reduce(applyEvent, replay(events))
    setSession((current) => current && afterAnswer(current, nextState, data, item, result))
    const review = stamped.find((event) => event.kind === 'review')
    setTally((current) => ({
      cards: current.cards + 1,
      lessons: current.lessons + (item.type === 'lesson' ? 1 : 0),
      reads: current.reads + (review?.kind === 'review' && review.card === 'read' ? 1 : 0),
      readsGot: current.readsGot + (review?.kind === 'review' && review.card === 'read' && review.answer === 'got' ? 1 : 0),
      firstTries: current.firstTries + (review?.kind === 'review' && review.first ? 1 : 0),
      firstTriesGot: current.firstTriesGot + (review?.kind === 'review' && review.first && review.answer === 'got' ? 1 : 0),
    }))
  }

  const start = () => {
    setTally(EMPTY_TALLY)
    setSession(startSession(state, data, Date.now()))
  }

  if (session && session.queue.length > 0) {
    const item = session.queue[0]
    const key = item.type === 'lesson' ? `lesson-${item.lesson}` : `${item.type}-${item.word}-${tally.cards}`
    return (
      <main className="page">
        <div className="session-bar">
          <button type="button" className="link" onClick={() => setSession(null)}>
            ← Home
          </button>
          <span>{session.queue.length} left</span>
        </div>
        {item.type === 'lesson' ? (
          <LessonCard
            key={key}
            lesson={data.lessons.find((lesson) => lesson.number === item.lesson)!}
            data={data}
            voice={voice ?? null}
            onDone={(newEvents, result) => answer(item, newEvents, result)}
          />
        ) : item.type === 'read' ? (
          <ReadCard
            key={key}
            word={data.words.get(item.word)!}
            first={item.first}
            askVocabulary={item.first && !state.vocabulary.has(wordKey(item.word, data.words.get(item.word)!.pinyin))}
            voice={voice ?? null}
            onDone={(newEvents, result) => answer(item, newEvents, result)}
          />
        ) : (
          <MeaningCard
            key={key}
            word={data.words.get(item.word)!}
            voice={voice ?? null}
            onDone={(newEvents, result) => answer(item, newEvents, result)}
          />
        )}
        {voice === null && <p className="note">No Mandarin voice on this device: pinyin only.</p>}
      </main>
    )
  }

  return <Home data={data} state={state} events={events} tally={session ? tally : null} onStart={start} onReset={() => { saveEvents([]); setEvents([]); setSession(null) }} />
}

function Home({
  data,
  state,
  events,
  tally,
  onStart,
  onReset,
}: {
  data: AppData
  state: LearnerState
  events: LearnerEvent[]
  tally: Tally | null
  onStart: () => void
  onReset: () => void
}) {
  const now = Date.now()
  const figures = progress(state, data, now)
  const preview = startSession(state, data, now)
  const lessonsToday = preview.queue.filter((item) => item.type === 'lesson').length
  const reviewsToday = preview.queue.length - lessonsToday
  const download = () => {
    const blob = new Blob([JSON.stringify(events, null, 1)], { type: 'application/json' })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = 'huiyi-progress.json'
    link.click()
  }
  return (
    <main className="page">
      <h1>HUIYI</h1>
      <p className="tagline">Read the Mandarin you already speak.</p>
      {tally && tally.cards > 0 && (
        <section className="summary" data-testid="summary">
          <h2>Session done</h2>
          <p>
            {tally.lessons} new {tally.lessons === 1 ? 'lesson' : 'lessons'} · read {tally.readsGot} of {tally.reads} words
            correctly
            {tally.firstTries > 0 && ` · ${tally.firstTriesGot} of ${tally.firstTries} new words right on the first try`}
          </p>
        </section>
      )}
      <section className="today">
        {preview.queue.length > 0 ? (
          <>
            <p>
              Today: {reviewsToday} {reviewsToday === 1 ? 'card' : 'cards'} to review, {lessonsToday} new{' '}
              {lessonsToday === 1 ? 'lesson' : 'lessons'}
            </p>
            <button type="button" className="primary" onClick={onStart}>
              Start
            </button>
          </>
        ) : (
          <p>Nothing more for today. Come back tomorrow.</p>
        )}
      </section>
      <section className="progress" data-testid="progress">
        <h2>Progress</h2>
        <dl>
          <dt>Lessons done</dt>
          <dd>
            {figures.lessonsDone} of {figures.lessonsTotal}
          </dd>
          <dt>Character readings introduced</dt>
          <dd>{figures.readingsIntroduced}</dd>
          <dt>Words introduced</dt>
          <dd>{figures.wordsIntroduced}</dd>
          <dt>Words mastered</dt>
          <dd>{figures.wordsMastered}</dd>
          <dt>Words new to you</dt>
          <dd>{figures.newVocabulary}</dd>
        </dl>
        <p className="note">
          Introduced: seen in a lesson or tried once. Mastered: read correctly at growing intervals until the next review is at
          least 16 days away.
        </p>
      </section>
      <section className="tools">
        <button type="button" className="link" onClick={download}>
          Download progress
        </button>
        <button
          type="button"
          className="link danger"
          onClick={() => {
            if (window.confirm('Delete all progress in this browser?')) onReset()
          }}
        >
          Reset progress
        </button>
      </section>
      <footer>
        Word data: CC-CEDICT (CC BY-SA 4.0), Shiberu frequency lists (CC BY-SA 4.0), Unihan (Unicode License v3) and others.{' '}
        <a href={`${import.meta.env.BASE_URL}LICENSE`}>Sources and licenses</a>
      </footer>
    </main>
  )
}

// The review log in the browser's local storage. The log is the only source
// of truth: the learner's state is rebuilt from it (learner.ts, replay).

import type { LearnerEvent } from './learner'

export const STORAGE_KEY = 'huiyi.events.v1'

/** Anything in; true if it has the shape of a logged event. */
export function isEvent(value: unknown): value is LearnerEvent {
  if (typeof value !== 'object' || value === null) return false
  const event = value as Record<string, unknown>
  if (typeof event.at !== 'string' || Number.isNaN(Date.parse(event.at))) return false
  if (event.kind === 'lesson') {
    return (
      typeof event.lesson === 'number' &&
      typeof event.word === 'string' &&
      typeof event.pinyin === 'string' &&
      Array.isArray(event.readings) &&
      ['read_correct', 'read_wrong', 'not_yet'].includes(event.recognition as string)
    )
  }
  if (event.kind === 'vocab') {
    return typeof event.word === 'string' && typeof event.pinyin === 'string' && ['known', 'new'].includes(event.answer as string)
  }
  if (event.kind === 'review') {
    return (
      ['read', 'meaning'].includes(event.card as string) &&
      typeof event.word === 'string' &&
      typeof event.pinyin === 'string' &&
      ['missed', 'close', 'got'].includes(event.answer as string) &&
      typeof event.first === 'boolean'
    )
  }
  return false
}

/** Stored text in (null if none); the events out. Raises an Error on anything malformed, so a damaged log is never silently replaced. */
export function parseLog(text: string | null): LearnerEvent[] {
  if (text === null) return []
  const parsed: unknown = JSON.parse(text)
  if (!Array.isArray(parsed) || !parsed.every(isEvent)) throw new Error('The saved progress is not in the expected format.')
  return parsed
}

export function loadEvents(storage: Storage = localStorage): LearnerEvent[] {
  return parseLog(storage.getItem(STORAGE_KEY))
}

export function saveEvents(events: LearnerEvent[], storage: Storage = localStorage): void {
  storage.setItem(STORAGE_KEY, JSON.stringify(events))
}

// The review log as one browser tab sees it, and which tab may add to it.
//
// The log lives in localStorage, which tabs of a site share but cannot
// update atomically: if two tabs each read the log, add an answer and write
// it back, the later write drops the earlier answer. Two tabs could also
// each grade the same due card. So only one tab writes. It holds a Web Lock
// (navigator.locks, released by the browser when the tab closes or crashes);
// other tabs are readers that follow the log through storage events and take
// over, with the log as saved, when the writer goes away.
//
// Browsers without Web Locks (or a page not served over HTTPS or from
// localhost) cannot tell tabs apart: every tab writes. The app then ends an
// open session when another tab changes the log, but simultaneous saves can
// still overwrite each other.
//
// A save can also fail (storage full or blocked). Answers not yet saved stay
// pending in this tab and are saved with the next answer, so a temporary
// failure loses nothing while the page stays open.

import type { LearnerEvent } from './learner.ts'
import { appendEvents, loadEvents } from './storage.ts'

/** waiting: asking for the lock; writer: this tab saves; reader: another tab does. */
export type Role = 'waiting' | 'writer' | 'reader'

export interface Journal {
  role: Role
  stored: LearnerEvent[] // the log as last read from or written to storage
  pending: LearnerEvent[] // recorded in this tab, not saved yet
  error: string | null // why the last save failed
}

export const WRITER_LOCK = 'huiyi.writer'

/** Storage and this tab's role in; the journal with the stored log. Raises an Error on a damaged log. */
export function openJournal(storage: Storage, role: Role = 'writer'): Journal {
  return { role, stored: loadEvents(storage), pending: [], error: null }
}

/** A journal in; the log this tab works from: what is stored, then what is pending. */
export const journalEvents = (journal: Journal): LearnerEvent[] => [...journal.stored, ...journal.pending]

/**
 * A journal, new events and the storage in; the journal after saving the
 * pending events and the new ones together. A failed save keeps them all
 * pending, with the error. Raises an Error if this tab is not the writer:
 * the caller must not have offered the card.
 */
export function record(journal: Journal, events: LearnerEvent[], storage: Storage): Journal {
  if (journal.role === 'reader' || journal.role === 'waiting') throw new Error('HUIYI is open in another tab; answers are saved there.')
  const unsaved = [...journal.pending, ...events]
  try {
    return { ...journal, stored: appendEvents(unsaved, storage), pending: [], error: null }
  } catch (error) {
    return { ...journal, pending: unsaved, error: (error as Error).message }
  }
}

/** A journal and the storage in; the journal with the stored log read again (another tab saved), pending events kept. */
export function refresh(journal: Journal, storage: Storage): Journal {
  return { ...journal, stored: loadEvents(storage) }
}

/**
 * The browser's lock manager (undefined if it has none) and a callback in;
 * asks to be the writer and reports the role as it changes: writer at once
 * if no other tab is, otherwise reader until the writing tab goes away.
 * Without a lock manager every tab is a writer. Returns a function that
 * gives the role up (when the page closes, the browser does it).
 */
export function claimWriter(locks: LockManager | undefined, onRole: (role: Role) => void): () => void {
  if (!locks) {
    onRole('writer')
    return () => {}
  }
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  const waiting = new AbortController()
  const hold = async () => {
    onRole('writer')
    await held
  }
  locks
    .request(WRITER_LOCK, { ifAvailable: true }, async (lock) => {
      if (lock) return hold()
      onRole('reader')
      // Not inside this callback: it would keep the request open. Queue for the lock instead.
      locks.request(WRITER_LOCK, { signal: waiting.signal }, hold).catch(() => {})
    })
    .catch(() => onRole('writer'))
  return () => {
    release()
    waiting.abort()
  }
}

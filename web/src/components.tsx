// Pieces shared by the cards and pages.

import { key, useShortcut, type Shortcut } from './keys.ts'
import type { LessonWord } from './model/types.ts'

/** A word in large characters; characters listed in `highlight` are marked as new. */
export function Hanzi({ word, highlight = [], size = 'large' }: { word: string; highlight?: string[]; size?: 'large' | 'small' }) {
  return (
    <span className={`hanzi hanzi-${size}`} lang="zh-CN">
      {Array.from(word).map((character, index) => (
        <span key={index} className={highlight.includes(character) ? 'new-character' : undefined}>
          {character}
        </span>
      ))}
    </span>
  )
}

/** A keyboard hint on a control; hidden on touch screens. */
export function Kbd({ shortcut }: { shortcut?: Shortcut }) {
  if (!shortcut) return null
  return (
    <kbd className="kbd" aria-hidden="true">
      {shortcut.label}
    </kbd>
  )
}

/** Every dictionary reading of a word, proper names included, behind a "More" toggle. */
export function Entries({ word }: { word: LessonWord }) {
  if (word.entries.length === 0) return null
  return (
    <details className="entries">
      <summary>All dictionary entries</summary>
      <ul>
        {word.entries.map((entry, index) => (
          <li key={index}>
            <span className="pinyin">{entry.display}</span>
            {entry.traditional && entry.traditional !== word.simplified && (
              <span className="traditional" lang="zh-TW">
                {' '}
                {entry.traditional}
              </span>
            )}
            {entry.proper_name && <span className="tag">name</span>}
            {entry.is_surname && <span className="tag">surname</span>}
            <span className="definitions"> {entry.definitions.join('; ')}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}

/** The cue contains no pinyin and is never used on meaning or character-choice questions. */
export function ReadingContext({ word }: { word: LessonWord }) {
  return word.context ? <p className="note">As in <span lang="zh-CN">{word.context}</span></p> : null
}

/** The answer side for a word: pinyin, meaning, traditional form if different, dictionary entries. */
export function Answer({ word }: { word: LessonWord }) {
  return (
    <div className="answer">
      <div className="pronunciation">
        <span className="pinyin">{word.display}</span>
      </div>
      {word.alternatives && <p className="note">Also correct here: {word.alternatives.join(' or ')}</p>}
      <p className="meaning">{word.meaning}</p>
      {word.traditional && (
        <p className="traditional-line">
          Traditional <span lang="zh-TW">{word.traditional}</span>
        </p>
      )}
      <Entries word={word} />
    </div>
  )
}

export interface Choice {
  label: string
  hint?: string
  onClick: () => void
  tone?: 'good' | 'bad' | 'primary'
  shortcut?: Shortcut
  lang?: string
}

function ChoiceButton({ choice }: { choice: Choice }) {
  useShortcut(choice.shortcut, choice.onClick)
  return (
    <button type="button" className={`choice ${choice.tone ?? ''}`} onClick={choice.onClick}>
      <span className="choice-label" lang={choice.lang}>
        {choice.label}
      </span>
      {choice.hint && <small>{choice.hint}</small>}
      <Kbd shortcut={choice.shortcut} />
    </button>
  )
}

/** Answer buttons in a row, each with its keyboard shortcut. */
export function Choices({ choices }: { choices: Choice[] }) {
  return (
    <div className="choices">
      {choices.map((choice) => (
        <ChoiceButton key={choice.label} choice={choice} />
      ))}
    </div>
  )
}

const NEW_WORD_KEY = key('N')

/**
 * "New word to me": the vocabulary answer, given on the answer side instead
 * of as a separate question. Left unticked, the word is recorded as not
 * marked new (the "known" vocabulary answer).
 */
export function NewWordToggle({ checked, onChange }: { checked: boolean; onChange: (checked: boolean) => void }) {
  useShortcut(NEW_WORD_KEY, () => onChange(!checked))
  return (
    <label className={`toggle ${checked ? 'on' : ''}`}>
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      <span>
        New word to me <small>I don't know it by ear</small>
      </span>
      <Kbd shortcut={NEW_WORD_KEY} />
    </label>
  )
}

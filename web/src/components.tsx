// Pieces shared by the cards.

import { audioText, speak } from './audio'
import type { LessonWord } from './model/types'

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

/** The audio button: nothing without a Mandarin voice or safe audio, so the card falls back to pinyin. */
export function AudioButton({ word, voice }: { word: LessonWord; voice: SpeechSynthesisVoice | null }) {
  const audio = audioText(word.simplified, word.audio)
  if (!voice || !audio) return null
  return (
    <button type="button" className="audio" onClick={() => speak(audio.text, voice)} aria-label={`Play ${audio.text}`}>
      🔊{audio.label && <span lang="zh-CN"> {audio.label}</span>}
    </button>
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

/** The answer side for a word: pinyin, audio, meaning, traditional form if different, dictionary entries. */
export function Answer({ word, voice }: { word: LessonWord; voice: SpeechSynthesisVoice | null }) {
  return (
    <div className="answer">
      <div className="pronunciation">
        <span className="pinyin">{word.display}</span>
        <AudioButton word={word} voice={voice} />
      </div>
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

/** Answer buttons in a row. */
export function Choices({ choices }: { choices: Array<{ label: string; hint?: string; onClick: () => void; tone?: string }> }) {
  return (
    <div className="choices">
      {choices.map((choice) => (
        <button key={choice.label} type="button" className={`choice ${choice.tone ?? ''}`} onClick={choice.onClick}>
          {choice.label}
          {choice.hint && <small>{choice.hint}</small>}
        </button>
      ))}
    </div>
  )
}

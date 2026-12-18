// Keyboard shortcuts. Each visible control registers its own key while it is
// on screen, so the keys always match the buttons shown:
//   Space or Enter  the main action (show answer, continue, start)
//   1, 2, 3, 4      answers by position, left to right
//   N               "New word to me"
//   Esc             back home
// Keys are ignored while the learner types in a text field.

import { useEffect, useRef } from 'react'

export interface Shortcut {
  keys: string[] // KeyboardEvent.key values, letters in lower case
  label: string // what the button shows
}

export const PRIMARY: Shortcut = { keys: [' ', 'Enter'], label: 'Space' }
export const ESCAPE: Shortcut = { keys: ['Escape'], label: 'Esc' }

/** A single character in; the shortcut for that key ("n" -> N). */
export function key(character: string): Shortcut {
  return { keys: [character.toLowerCase()], label: character.toUpperCase() }
}

/** Number shortcuts for answers in a row, by position: 1, 2, 3... */
export function position(index: number): Shortcut {
  return key(String(index + 1))
}

function isTyping(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    target.closest('input:not([type="checkbox"]):not([type="radio"]), textarea, select, [contenteditable="true"]') !== null
  )
}

/** A key event and a shortcut in; whether the event is that shortcut. */
export function matches(event: Pick<KeyboardEvent, 'key' | 'altKey' | 'ctrlKey' | 'metaKey'>, shortcut: Shortcut): boolean {
  if (event.altKey || event.ctrlKey || event.metaKey) return false
  const pressed = event.key.length === 1 ? event.key.toLowerCase() : event.key
  return shortcut.keys.includes(pressed)
}

/** Runs the action when the shortcut is pressed, while the calling component is shown. */
export function useShortcut(shortcut: Shortcut | undefined, action: () => void, enabled = true): void {
  const latest = useRef(action)
  useEffect(() => {
    latest.current = action
  })
  const signature = shortcut ? shortcut.keys.join('\u0000') : ''
  useEffect(() => {
    if (!signature || !enabled) return
    const wanted: Shortcut = { keys: signature.split('\u0000'), label: '' }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.repeat || event.defaultPrevented || isTyping(event.target) || !matches(event, wanted)) return
      event.preventDefault()
      latest.current()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [signature, enabled])
}

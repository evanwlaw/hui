import { describe, expect, it } from 'vitest'
import { parseLog } from './storage'
import { lessonEvent, readEvent, vocabEvent } from './testing'

describe('parseLog', () => {
  it('reads a saved log and an empty one', () => {
    const events = [lessonEvent(1), vocabEvent('的', 'known'), readEvent('的', 'got')]
    expect(parseLog(JSON.stringify(events))).toEqual(events)
    expect(parseLog(null)).toEqual([])
  })

  it('refuses a damaged log rather than replacing it', () => {
    expect(() => parseLog('{"not": "a list"}')).toThrow()
    expect(() => parseLog(JSON.stringify([{ ...readEvent('的', 'got'), answer: 'perfect' }]))).toThrow()
    expect(() => parseLog('not json')).toThrow()
  })
})

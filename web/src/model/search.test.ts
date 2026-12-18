import { describe, expect, it } from 'vitest'
import { numbered, search, toneless } from './search.ts'
import { DATA } from './testing.ts'

const REDIRECTS = new Map([['自已', '自己'], ['我們們', '我们']])
const found = (query: string) => search(query, DATA, REDIRECTS).map((result) => `${result.word.simplified}:${result.reason}`)

describe('pinyin normalisation', () => {
  it('drops tones, spaces and case', () => {
    expect(toneless('Yín háng')).toBe('yinhang')
    expect(toneless('yin2 hang2')).toBe('yinhang')
    expect(toneless('nǚ')).toBe('nv')
    expect(numbered('wo3 men5')).toBe('wo3men5')
  })
})

describe('search', () => {
  it('finds a word by its characters first, then words containing them', () => {
    expect(found('我们')[0]).toBe('我们:exact')
    const results = found('们')
    expect(results).toContain('我们:contains')
    expect(results).toContain('他们:contains')
  })

  it('finds a word by its traditional form and follows spelling redirects', () => {
    expect(found('我們')[0]).toBe('我们:traditional')
    expect(found('這個')[0]).toBe('这个:traditional')
    expect(found('我們們')[0]).toBe('我们:redirect')
  })

  it('finds words by pinyin with or without tones', () => {
    expect(found('women')[0]).toBe('我们:pinyin')
    expect(found('wo men')[0]).toBe('我们:pinyin')
    expect(found('wǒmen')[0]).toBe('我们:pinyin')
    expect(found('ta1men5')).toEqual(expect.arrayContaining(['他们:pinyin', '她们:pinyin']))
    expect(found('ta1')).toEqual(expect.arrayContaining(['他:pinyin', '她:pinyin']))
    expect(found('ta3')).toEqual([])
  })

  it('finds words by English meaning, as whole words', () => {
    expect(found('they')).toContain('他们:meaning')
    expect(found('the')).not.toContain('他们:meaning') // not inside "they"
  })

  it('returns nothing for an empty query', () => {
    expect(found('  ')).toEqual([])
  })
})

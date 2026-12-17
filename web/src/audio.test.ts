import { describe, expect, it } from 'vitest'
import { audioText, pickMandarinVoice } from './audio'

const voice = (lang: string, localService = true, name = lang) => ({ lang, localService, name })

describe('pickMandarinVoice', () => {
  it('uses only a mainland Mandarin voice, preferring one on the device', () => {
    expect(pickMandarinVoice([voice('en-US'), voice('zh-CN', false), voice('zh_CN', true)])).toBe(2)
    expect(pickMandarinVoice([voice('cmn-Hans-CN')])).toBe(0)
  })

  it('never uses Cantonese (zh-HK) or Taiwan voices, and reports none instead', () => {
    expect(pickMandarinVoice([voice('zh-HK'), voice('zh-TW'), voice('en-GB')])).toBeNull()
    expect(pickMandarinVoice([])).toBeNull()
  })
})

describe('audioText', () => {
  it('speaks the word, a labelled stand-in word, or nothing', () => {
    expect(audioText('银行', 'word')).toEqual({ text: '银行', label: '' })
    expect(audioText('的', 'via:真的')).toEqual({ text: '真的', label: '真的' })
    expect(audioText('了', 'none')).toBeNull()
  })
})

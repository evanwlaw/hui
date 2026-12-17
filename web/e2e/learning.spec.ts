import { expect, test, type Page } from '@playwright/test'

// One learner, three days, real data: the first 30 lessons, their unlocked
// words and the next days' reviews, with a reload in between.

const DAY = 24 * 60 * 60 * 1000
const START = new Date('2026-12-18T09:00:00').getTime()

/** Makes the browser report these voices (none by default) and records what it is asked to speak. */
async function stubVoices(page: Page, langs: string[] = []) {
  await page.addInitScript((langs: string[]) => {
    const voices = langs.map((lang) => ({ lang, name: lang, localService: true, voiceURI: lang, default: false }))
    const spoken: string[] = []
    Object.assign(window, { __spoken: spoken })
    ;(window as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = class {
      text: string
      voice: unknown = null
      lang = ''
      rate = 1
      constructor(text: string) {
        this.text = text
      }
    }
    Object.defineProperty(window.speechSynthesis, 'getVoices', { value: () => voices })
    Object.defineProperty(window.speechSynthesis, 'speak', { value: (utterance: { text: string }) => spoken.push(utterance.text) })
  }, langs)
}

async function setDay(page: Page, day: number) {
  await page.clock.setFixedTime(new Date(START + day * DAY))
}

/** Answers whatever card is showing; returns false when the session is over. */
async function answerCard(page: Page, choices: { lesson: 'Not yet' | 'Yes, test me'; vocabulary: string }): Promise<boolean> {
  const card = page.locator('article.card')
  if ((await card.count()) === 0) return false
  const kind = await card.getAttribute('data-testid')
  if (kind === 'lesson-card') {
    await page.getByRole('button', { name: choices.lesson }).click()
    if (choices.lesson === 'Yes, test me') {
      await page.getByRole('button', { name: 'Check' }).click()
      await page.getByRole('button', { name: 'Yes', exact: true }).click()
    }
    await page.getByRole('button', { name: choices.vocabulary }).click()
  } else if (kind === 'read-card') {
    await page.getByRole('button', { name: 'Show answer' }).click()
    await page.getByRole('button', { name: /^Got it/ }).click()
    const vocabulary = page.getByRole('button', { name: 'I know this word' })
    if (await vocabulary.isVisible()) await vocabulary.click()
  } else {
    await page.getByRole('button', { name: 'Show meaning' }).click()
    await page.getByRole('button', { name: 'Got it' }).click()
  }
  return true
}

async function finishSession(page: Page, choices = { lesson: 'Not yet' as const, vocabulary: 'I know this word' }) {
  for (let guard = 0; guard < 200; guard++) {
    if (!(await answerCard(page, choices))) return
  }
  throw new Error('session did not end')
}

async function progressValue(page: Page, label: string): Promise<string> {
  return (await page.getByTestId('progress').locator('dt', { hasText: label }).locator('xpath=following-sibling::dd[1]').innerText()).trim()
}

test('a learner completes the first 30 lessons over three days, with progress kept across reloads', async ({ page }) => {
  await stubVoices(page) // no Mandarin voice: the cards fall back to pinyin
  await setDay(page, 0)
  await page.goto('/')
  await expect(page.getByText('Today: 0 cards to review, 10 new lessons')).toBeVisible()
  await page.getByRole('button', { name: 'Start' }).click()

  // Lesson 1: recognition is assessed before anything is revealed.
  const lesson = page.getByTestId('lesson-card')
  await expect(lesson.locator('.hanzi-large')).toHaveText('的')
  await expect(page.getByText('Can you read it?')).toBeVisible()
  await expect(lesson.locator('.meaning')).toHaveCount(0)
  await page.getByRole('button', { name: 'Yes, test me' }).click()
  await expect(lesson.locator('.meaning')).toHaveCount(0)
  await page.getByRole('button', { name: 'Check' }).click()
  await expect(lesson.locator('.meaning')).toContainText('particle marking possession or description')
  await expect(lesson.getByText('You say')).toContainText('真的')
  await page.getByRole('button', { name: 'Yes', exact: true }).click()
  await expect(page.getByText('Do you know this word when you hear it?')).toBeVisible()
  await page.getByRole('button', { name: 'I know this word' }).click()

  // Lessons 2-6, with the anchors of "Not yet" lessons coming back a few cards
  // later for relearning; then 不 (lesson 7) unlocks 不是 with its spoken tone.
  let sawRelearn = false
  for (let guard = 0; guard < 30; guard++) {
    const label = (await page.locator('article.card .card-label').textContent()) ?? ''
    if (/lesson 7$/.test(label)) break
    if (label === 'Read') sawRelearn = true
    await answerCard(page, { lesson: 'Not yet', vocabulary: 'I know this word' })
  }
  expect(sawRelearn).toBe(true)
  await answerCard(page, { lesson: 'Not yet', vocabulary: 'I know this word' })
  const unlocked = page.getByTestId('read-card')
  await expect(unlocked.locator('.card-label')).toContainText('New word')
  await expect(unlocked.locator('.hanzi-large')).toHaveText('不是')
  await page.getByRole('button', { name: 'Show answer' }).click()
  await expect(unlocked.locator('.pronunciation .pinyin')).toHaveText('bú shì')
  await page.getByRole('button', { name: /^Got it/ }).click()
  await page.getByRole('button', { name: 'I know this word' }).click()

  await finishSession(page)
  await expect(page.getByTestId('summary')).toContainText('10 new lessons')
  expect(await progressValue(page, 'Lessons done')).toBe('10 of 1645')
  expect(await progressValue(page, 'Words mastered')).toBe('0')

  await page.reload()
  expect(await progressValue(page, 'Lessons done')).toBe('10 of 1645')
  await expect(page.getByText('Nothing more for today')).toBeVisible()

  // Day 2: reviews come first, then ten more lessons. Mark one word new to see its meaning card later.
  await setDay(page, 1)
  await page.reload()
  await expect(page.getByText(/Today: \d+ cards? to review, 10 new lessons/)).toBeVisible()
  await page.getByRole('button', { name: 'Start' }).click()
  await expect(page.getByTestId('read-card').locator('.card-label')).toHaveText('Read')
  await expect(page.getByText('No Mandarin voice on this device: pinyin only.')).toBeVisible()
  await expect(page.locator('.audio')).toHaveCount(0)
  await finishSession(page, { lesson: 'Not yet', vocabulary: 'New to me' })
  expect(await progressValue(page, 'Lessons done')).toBe('20 of 1645')
  expect(Number(await progressValue(page, 'Words new to you'))).toBeGreaterThanOrEqual(10)

  // Day 3: meaning cards for the new words appear among the reviews.
  await setDay(page, 2)
  await page.reload()
  await page.getByRole('button', { name: 'Start' }).click()
  let sawMeaningCard = false
  for (let guard = 0; guard < 300; guard++) {
    if ((await page.getByTestId('meaning-card').count()) > 0) sawMeaningCard = true
    if (!(await answerCard(page, { lesson: 'Yes, test me', vocabulary: 'I know this word' }))) break
  }
  expect(sawMeaningCard).toBe(true)
  expect(await progressValue(page, 'Lessons done')).toBe('30 of 1645')
  expect(Number(await progressValue(page, 'Words introduced'))).toBeGreaterThan(30)
})

test('the app explains how to build missing data', async ({ page }) => {
  await page.route('**/lessons.json', (route) => route.fulfill({ status: 404 }))
  await page.goto('/')
  await expect(page.getByText('python -m pipeline.mvp')).toBeVisible()
})

test('a mainland Mandarin voice speaks whole words, and a stand-in word for a character with several readings', async ({ page }) => {
  await stubVoices(page, ['en-US', 'zh-CN'])
  await setDay(page, 0)
  await page.goto('/')
  await page.getByRole('button', { name: 'Start' }).click()
  await page.getByRole('button', { name: 'Not yet' }).click()
  const button = page.locator('.audio')
  await expect(button).toHaveText('🔊 真的') // 的 has four readings: never spoken alone
  await button.click()
  await page.getByRole('button', { name: 'I know this word' }).click()
  await page.getByRole('button', { name: 'Not yet' }).click() // 了: also several readings
  await page.locator('.audio').click()
  await page.getByRole('button', { name: 'I know this word' }).click()
  await page.getByRole('button', { name: 'Not yet' }).click() // 我: one reading, spoken itself
  await expect(page.locator('.audio')).toHaveText('🔊')
  await page.locator('.audio').click()
  expect(await page.evaluate(() => (window as unknown as { __spoken: string[] }).__spoken)).toEqual(['真的', '为了', '我'])
  await expect(page.getByText('No Mandarin voice')).toHaveCount(0)
})

test('a Cantonese voice is never used for Mandarin', async ({ page }) => {
  await stubVoices(page, ['zh-HK', 'zh-TW'])
  await setDay(page, 0)
  await page.goto('/')
  await page.getByRole('button', { name: 'Start' }).click()
  await page.getByRole('button', { name: 'Not yet' }).click()
  await expect(page.getByText('No Mandarin voice on this device: pinyin only.')).toBeVisible()
  await expect(page.locator('.audio')).toHaveCount(0)
  await expect(page.locator('.pronunciation .pinyin')).toHaveText('de')
})

import { expect, test, type Page } from '@playwright/test'

// One learner, three days, real data: the first 30 lessons, their unlocked
// words and the next days' reviews, with a reload in between.

const DAY = 24 * 60 * 60 * 1000
const START = new Date('2026-12-18T09:00:00').getTime()

async function setDay(page: Page, day: number) {
  await page.clock.setFixedTime(new Date(START + day * DAY))
}

/** How to answer lesson cards: read it or not, and whether to mark the anchor word new. Other cards: Got it. */
type Choices = { lesson: 'Not yet' | 'Show answer'; vocabulary: 'known' | 'new' }

/** Answers whatever card is showing; returns false when the session is over. */
async function answerCard(page: Page, choices: Choices): Promise<boolean> {
  const card = page.locator('article.card')
  if ((await card.count()) === 0) return false
  const kind = await card.getAttribute('data-testid')
  if (kind === 'lesson-card') {
    await page.getByRole('button', { name: choices.lesson }).click()
    if (choices.vocabulary === 'new') await page.getByRole('checkbox', { name: /New word to me/ }).check()
    if (choices.lesson === 'Show answer') await page.getByRole('button', { name: 'Yes', exact: true }).click()
    else await page.getByRole('button', { name: 'Continue' }).click()
  } else if (kind === 'read-card') {
    await page.getByRole('button', { name: 'Show answer' }).click()
    await page.getByRole('button', { name: /^Got it/ }).click()
  } else if (kind === 'choice-card') {
    const shown = await card.elementHandle()
    await page.locator('.choices.characters .choice').first().click()
    const next = page.getByRole('button', { name: 'Continue' })
    // A right answer moves on by itself after a moment; a wrong one waits for Continue.
    await expect(page.locator('.choice-card[data-picked]')).toHaveCount(1)
    if (await next.isVisible()) await next.click()
    await page.waitForFunction((element) => !element?.isConnected, shown)
  } else {
    await page.getByRole('button', { name: 'Show meaning' }).click()
    await page.getByRole('button', { name: /^Got it/ }).click()
  }
  return true
}

async function finishSession(page: Page, choices: Choices = { lesson: 'Not yet', vocabulary: 'known' }) {
  for (let guard = 0; guard < 200; guard++) {
    if (!(await answerCard(page, choices))) return
  }
  throw new Error('session did not end')
}

async function progressValue(page: Page, label: string): Promise<string> {
  return (await page.getByTestId('progress').locator('dt', { hasText: label }).locator('xpath=following-sibling::dd[1]').innerText()).trim()
}

test('a learner works through the first lessons over three days, with progress kept across reloads', async ({ page }) => {
  await setDay(page, 0)
  await page.goto('/')
  await expect(page.getByText('Today: 0 cards to review, 10 new lessons')).toBeVisible()
  await page.getByRole('button', { name: 'Start' }).click()

  // Lesson 1: recognition is assessed before anything is revealed.
  const lesson = page.getByTestId('lesson-card')
  await expect(lesson.locator('.hanzi-large')).toHaveText('的')
  await expect(page.getByText('Can you read it?')).toBeVisible()
  await expect(lesson.locator('.meaning')).toHaveCount(0)
  await expect(lesson.getByText('As in 我的')).toBeVisible()
  await expect(lesson.locator('.pinyin')).toHaveCount(0)
  await page.getByRole('button', { name: 'Show answer' }).click()
  await expect(lesson.locator('.meaning')).toContainText('particle marking possession or description')
  await expect(lesson.getByText('You say')).toContainText('真的')
  await expect(page.getByRole('checkbox', { name: /New word to me/ })).not.toBeChecked()
  await page.getByRole('button', { name: 'Yes', exact: true }).click()

  // Lessons 2-6, with the anchors of "Not yet" lessons coming back a few cards
  // later for relearning; then 不 (lesson 7) unlocks 不是 with its spoken tone.
  let sawRelearn = false
  for (let guard = 0; guard < 30; guard++) {
    const label = (await page.locator('article.card .card-label').textContent()) ?? ''
    if (/lesson 7$/.test(label)) break
    if (label === 'Read') sawRelearn = true
    await answerCard(page, { lesson: 'Not yet', vocabulary: 'known' })
  }
  expect(sawRelearn).toBe(true)
  await answerCard(page, { lesson: 'Not yet', vocabulary: 'known' })
  const unlocked = page.getByTestId('read-card')
  await expect(unlocked.locator('.card-label')).toContainText('New word')
  await expect(unlocked.locator('.hanzi-large')).toHaveText('不是')
  await page.getByRole('button', { name: 'Show answer' }).click()
  await expect(unlocked.locator('.pronunciation .pinyin')).toHaveText('bú shì')
  await page.getByRole('button', { name: /^Got it/ }).click()

  await finishSession(page)
  await expect(page.getByTestId('summary')).toContainText('10 new lessons')
  expect(await progressValue(page, 'Lessons done')).toMatch(/^10 of [0-9]+$/)
  expect(await progressValue(page, 'Words mastered')).toBe('0')

  await page.reload()
  expect(await progressValue(page, 'Lessons done')).toMatch(/^10 of [0-9]+$/)
  await expect(page.getByText('Nothing more for today')).toBeVisible()

  // Day 2: reviews come first, then ten more lessons. Mark one word new to see its meaning card later.
  await setDay(page, 1)
  await page.reload()
  await expect(page.getByText(/Today: \d+ cards? to review, 10 new lessons/)).toBeVisible()
  await page.getByRole('button', { name: 'Start' }).click()
  // Yesterday's read and choice cards are due; the review comes before any lesson.
  await expect(page.locator('article.card .card-label')).toHaveText(/^(Read|Which character\?)$/)
  await finishSession(page, { lesson: 'Not yet', vocabulary: 'new' })
  expect(await progressValue(page, 'Lessons done')).toMatch(/^20 of [0-9]+$/)
  expect(Number(await progressValue(page, 'Words new to you'))).toBeGreaterThanOrEqual(10)

  // Day 3: meaning cards for the new words appear among the reviews. With two
  // days of "Not yet" lessons due, the backlog may hold back a few new lessons.
  await setDay(page, 2)
  await page.reload()
  const plan = (await page.getByText(/^Today: /).innerText()).match(/(\d+) new lessons?/)
  const planned = Number(plan?.[1])
  expect(planned).toBeGreaterThan(0)
  await page.getByRole('button', { name: 'Start' }).click()
  let sawMeaningCard = false
  for (let guard = 0; guard < 300; guard++) {
    if ((await page.getByTestId('meaning-card').count()) > 0) sawMeaningCard = true
    if (!(await answerCard(page, { lesson: 'Show answer', vocabulary: 'known' }))) break
  }
  expect(sawMeaningCard).toBe(true)
  expect(await progressValue(page, 'Lessons done')).toMatch(new RegExp(`^${20 + planned} of [0-9]+$`))
  expect(Number(await progressValue(page, 'Words introduced'))).toBeGreaterThan(30)
})

test('the app explains how to build missing data', async ({ page }) => {
  await page.route('**/lessons.json', (route) => route.fulfill({ status: 404 }))
  await page.goto('/')
  await expect(page.getByText('python -m pipeline.mvp')).toBeVisible()
})

test('a session can be done from the keyboard alone', async ({ page }) => {
  await setDay(page, 0)
  await page.goto('/')
  await expect(page.getByRole('button', { name: 'Start' })).toBeVisible()
  await page.keyboard.press('Space') // Start
  const lesson = page.getByTestId('lesson-card')
  await expect(lesson.locator('.hanzi-large')).toHaveText('的')
  await page.keyboard.press('Space') // Show answer
  await expect(lesson.locator('.meaning')).toBeVisible()
  await page.keyboard.press('n') // New word to me
  await expect(page.getByRole('checkbox', { name: /New word to me/ })).toBeChecked()
  await page.keyboard.press('n')
  await expect(page.getByRole('checkbox', { name: /New word to me/ })).not.toBeChecked()
  await page.keyboard.press('2') // Yes, read it right
  await expect(lesson.locator('.hanzi-large')).toHaveText('了')
  await page.keyboard.press('1') // Not yet
  await expect(lesson.locator('.meaning')).toBeVisible()
  await page.keyboard.press('n')
  await page.keyboard.press('Enter') // Continue
  await expect(lesson.locator('.hanzi-large')).toHaveText('我')
  await page.keyboard.press('Escape')
  await expect(page.getByTestId('progress')).toBeVisible()
  expect(await progressValue(page, 'Lessons done')).toMatch(/^2 of [0-9]+$/)
  expect(await progressValue(page, 'Words new to you')).toBe('1')

  // Restarting puts 了 (not yet read) first, for relearning. Space shows the
  // answer but never grades it.
  await page.keyboard.press('Space')
  const review = page.getByTestId('read-card')
  await expect(review.locator('.hanzi-large')).toHaveText('了')
  await page.keyboard.press('Space')
  await page.keyboard.press('Space')
  await expect(review.getByRole('button', { name: /^Got it/ })).toBeVisible()
  await page.keyboard.press('3')
  await expect(page.getByTestId('lesson-card').locator('.hanzi-large')).toHaveText('我')
})

test('search leads to word and character pages, following redirects and pinyin', async ({ page }) => {
  await setDay(page, 0)
  await page.goto('/')
  await page.getByRole('button', { name: 'Start' }).waitFor()
  await page.keyboard.press('/')
  const box = page.getByRole('searchbox', { name: /Search words/ })
  await expect(box).toBeFocused()
  await box.fill('yinhang')
  await expect(page.locator('.results li').first()).toContainText('银行')
  await box.fill('自已') // a common misspelling of 自己
  await expect(page.locator('.results li').first()).toContainText('usual spelling')
  await box.fill('銀行')
  await page.keyboard.press('Enter')
  const word = page.getByTestId('word-page')
  await expect(word.locator('.hanzi-large')).toHaveText('银行')
  await expect(word).toContainText('Taught in lesson')
  await expect(word).toContainText('Not met yet')
  await word.getByRole('link', { name: '行' }).click()
  const character = page.getByTestId('character-page')
  await expect(character).toContainText('xíng')
  await expect(character).toContainText('háng')
  await expect(character.getByRole('link', { name: '银行' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Start' })).toBeVisible()
})

test('the about page credits the data sources', async ({ page }) => {
  await page.goto('/#/about')
  await expect(page.getByRole('heading', { name: 'About HUIYI' })).toBeVisible()
  await expect(page.getByText(/Play the word|listening check/i)).toHaveCount(0)
  await expect(page.getByText(/CC-CEDICT, by MDBG, CC BY-SA 4.0/)).toBeVisible()
  await expect(page.getByText(/Make Me a Hanzi, LGPL-3.0-or-later/)).toBeVisible()
})

test('a lesson shows the sound clue of a character with a reliable sound component', async ({ page }) => {
  await setDay(page, 0)
  await page.goto('/')
  await page.getByRole('button', { name: 'Start' }).click()
  for (let guard = 0; guard < 30; guard++) {
    const label = (await page.locator('article.card .card-label').textContent()) ?? ''
    if (/lesson 6$/.test(label)) break
    await answerCard(page, { lesson: 'Show answer', vocabulary: 'known' })
  }
  await expect(page.getByTestId('lesson-card').locator('.hanzi-large')).toHaveText('在')
  await expect(page.getByTestId('sound-clue')).toHaveCount(0) // nothing before the answer
  await page.getByRole('button', { name: 'Show answer' }).click()
  await expect(page.getByTestId('sound-clue')).toHaveText(/在\s*has\s*才\s*cái \(rhymes\)/)
})

test('placement turns the common words a learner taps and reads into quick checks', async ({ page }) => {
  await setDay(page, 0)
  await page.goto('/')
  await page.getByRole('link', { name: 'Skip the words you know' }).click()
  const placement = page.getByTestId('placement')
  await page.getByRole('button', { name: /Begin/ }).waitFor()
  await page.keyboard.press('Space') // Begin
  // The first screen is the 100 most common words: tap all twelve from the keyboard.
  await expect(placement).toHaveAttribute('data-stage', 'sweep')
  for (const letter of 'QWERASDFZXCV') await page.keyboard.press(letter)
  await expect(placement.locator('.word-toggle.on')).toHaveCount(12)
  const tapped = await placement.locator('.word-toggle span[lang]').allTextContents()
  await page.keyboard.press('Space')
  // The next screen, rarer words: none known. Then stop.
  await page.getByRole('button', { name: 'None of these' }).click()
  await page.getByRole('button', { name: 'Stop tapping and go to the check' }).click()
  // Answer every check with the right pinyin, taken from the lesson data.
  const words: { simplified: string; display: string }[] = await page.evaluate(async () => (await fetch('/lesson_words.json')).json())
  const pinyin = new Map(words.map((word) => [word.simplified, word.display]))
  const check = page.getByTestId('placement-check')
  for (let index = 0; index < 12; index++) {
    const word = await check.locator('.hanzi-large').textContent()
    await check.getByRole('button', { name: new RegExp(`^${pinyin.get(word!)}`) }).click()
  }
  const result = page.getByTestId('placement-result')
  await expect(result).toContainText('read 12 of 12 in the check')
  await expect(result).toContainText('12 words can skip their lessons')
  await page.keyboard.press('Space')
  await expect(placement).toContainText('12 words are placed')
  await page.getByRole('link', { name: 'Home' }).last().click()
  // Placed lessons are done; nothing is due until the quick checks on day 3.
  await expect(page.getByTestId('progress')).toContainText('12 of')
  await setDay(page, 3)
  await page.reload()
  await page.getByRole('button', { name: 'Start' }).click()
  const due = new Set<string>() // words on read cards before the first lesson
  for (;;) {
    const card = page.locator('article.card')
    const kind = await card.getAttribute('data-testid')
    if (kind === 'lesson-card') break
    if (kind === 'read-card') {
      const word = (await card.locator('.hanzi-large').textContent())!
      if (tapped.includes(word) && !due.has(word)) {
        // Placement says nothing about vocabulary: the first check asks.
        await page.getByRole('button', { name: 'Show answer' }).click()
        await expect(page.getByRole('checkbox', { name: /New word to me/ })).toBeVisible()
        await page.getByRole('button', { name: /^Got it/ }).click()
        due.add(word)
        continue
      }
      due.add(word)
    }
    if (!(await answerCard(page, { lesson: 'Show answer', vocabulary: 'known' }))) break
  }
  // Every placed word comes back as a quick check (words they unlock, such as 好吃, follow as first tries).
  expect(tapped.filter((word) => !due.has(word))).toEqual([])
})

test('an unanswered choice card never shows or announces its answer', async ({ page }) => {
  await setDay(page, 0)
  await page.goto('/')
  await page.getByRole('button', { name: 'Start' }).click()
  await finishSession(page, { lesson: 'Show answer', vocabulary: 'known' })
  const checked: string[] = []
  for (const day of [1, 2]) {
    await setDay(page, day)
    await page.reload()
    await page.locator('section.today').waitFor() // the day's plan, with or without a Start button
    const start = page.getByRole('button', { name: 'Start' })
    if (!(await start.isVisible())) continue
    await start.click()
    for (let guard = 0; guard < 200; guard++) {
      const card = page.locator('article.card')
      if ((await card.count()) === 0) break
      if ((await card.getAttribute('data-testid')) !== 'choice-card') {
        await answerCard(page, { lesson: 'Show answer', vocabulary: 'known' })
        continue
      }
      // Everything outside the options, as seen and as announced, before answering.
      const prompt = await card.evaluate((element) => {
        const parts = [...element.querySelectorAll(':scope > :not(.choices)')]
        const labels = parts.flatMap((part) => [...part.querySelectorAll('[aria-label]')].map((each) => each.getAttribute('aria-label')))
        return parts.map((part) => part.textContent).join(' ') + ' ' + labels.join(' ')
      })
      const shown = await card.elementHandle()
      await page.locator('.choices.characters .choice').first().click()
      const answer = (await page.locator('.choice-card .choice.correct .choice-label').textContent())!
      expect(prompt, `choice card for ${answer}`).not.toContain(answer)
      checked.push(answer)
      const next = page.getByRole('button', { name: 'Continue' })
      if (await next.isVisible()) await next.click()
      await page.waitForFunction((element) => !element?.isConnected, shown)
    }
  }
  expect(checked.length).toBeGreaterThan(5)
  expect(checked).toContain('的')
})

test('only one tab saves: a second tab follows the progress and takes over when the first closes', async ({ context }) => {
  const first = await context.newPage()
  await first.goto('/')
  await expect(first.getByRole('button', { name: /^Start/ })).toBeVisible()
  const second = await context.newPage()
  await second.goto('/')
  // The second tab cannot start a session, place words or reset: its answers could overwrite the first tab's.
  await expect(second.getByTestId('other-tab')).toBeVisible()
  await expect(second.getByRole('button', { name: /^Start/ })).toHaveCount(0)
  await expect(second.getByRole('button', { name: 'Reset progress' })).toHaveCount(0)

  // The first tab does a lesson; the second sees it saved.
  await first.getByRole('button', { name: /^Start/ }).click()
  await answerCard(first, { lesson: 'Not yet', vocabulary: 'known' })
  await first.getByRole('button', { name: 'Home' }).click()
  await expect(second.getByTestId('progress')).toContainText('Lessons done1 of')

  // Closing the first tab releases its lock: the second becomes the writer, with the saved log.
  await first.close()
  await expect(second.getByRole('button', { name: /^Start/ })).toBeVisible()
  await expect(second.getByTestId('other-tab')).toHaveCount(0)
  await expect(second.getByTestId('progress')).toContainText('Lessons done1 of')
  const stored = await second.evaluate(() => JSON.parse(localStorage.getItem('huiyi.events.v1') ?? '[]').length)
  expect(stored).toBe(2) // the lesson and its vocabulary answer, written once
})

test('without Web Locks, a session open in one tab ends when another tab saves', async ({ context }) => {
  await context.addInitScript(() => Object.defineProperty(navigator, 'locks', { value: undefined }))
  const first = await context.newPage()
  await first.goto('/')
  const second = await context.newPage()
  await second.goto('/')
  // Both tabs write here. The first starts a session planned from the empty log.
  await first.getByRole('button', { name: /^Start/ }).click()
  await expect(first.locator('article.card')).toBeVisible()
  await second.getByRole('button', { name: /^Start/ }).click()
  await answerCard(second, { lesson: 'Not yet', vocabulary: 'known' })
  // The first tab's session could grade cards the second already changed: it ends, and says why.
  await expect(first.locator('article.card')).toHaveCount(0)
  await expect(first.getByRole('alert')).toContainText('changed in another tab')
  await expect(first.getByTestId('progress')).toContainText('Lessons done1 of')
})

test('an answer that could not be saved is saved with the next one', async ({ page }) => {
  // The next save of the log fails once, as when storage is briefly full.
  await page.addInitScript(() => {
    const setItem = Storage.prototype.setItem
    Object.assign(window, { __failNextSave: false })
    Storage.prototype.setItem = function (key: string, value: string) {
      const flags = window as unknown as { __failNextSave: boolean }
      if (key === 'huiyi.events.v1' && flags.__failNextSave) {
        flags.__failNextSave = false
        throw new DOMException('quota', 'QuotaExceededError')
      }
      return setItem.call(this, key, value)
    }
  })
  await page.goto('/')
  await page.getByRole('button', { name: /^Start/ }).click()
  await page.evaluate(() => Object.assign(window, { __failNextSave: true }))
  await answerCard(page, { lesson: 'Not yet', vocabulary: 'known' }) // lesson 1: not saved
  await expect(page.getByRole('alert')).toContainText('could not be saved')
  await answerCard(page, { lesson: 'Not yet', vocabulary: 'known' }) // the next card: both saved
  await expect(page.getByRole('alert')).toHaveCount(0)
  const kinds = await page.evaluate(() => JSON.parse(localStorage.getItem('huiyi.events.v1') ?? '[]').map((event: { kind: string }) => event.kind))
  expect(kinds.filter((kind: string) => kind === 'lesson').length + kinds.filter((kind: string) => kind === 'review').length).toBe(2)
  expect(kinds[0]).toBe('lesson') // lesson 1, saved late but in order
})

test('answers distinguish accepted pronunciations without playback or an audit page', async ({ page }) => {
  await page.goto('/#/audio-check')
  await expect(page.getByRole('button', { name: 'Start' })).toBeVisible()
  await expect(page.getByText(/Play the word|Mandarin voice|listening check/i)).toHaveCount(0)
  await page.goto('/#/word/这个')
  await expect(page.getByText('Also correct here: zhèi ge')).toBeVisible()
  await expect(page.getByRole('button', { name: /play/i })).toHaveCount(0)
})

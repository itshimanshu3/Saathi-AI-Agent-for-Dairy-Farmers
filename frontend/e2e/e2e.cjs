/* End-to-end tests against a running backend that serves the built SPA.
   Uses the Playwright library (not the test runner). Run via scripts/e2e.sh, which seeds a throwaway
   database and starts the server. Env: E2E_BASE_URL, E2E_PASSWORD, E2E_SHOTS (optional screenshot dir). */
const { chromium, devices } = require('playwright')
const assert = require('node:assert/strict')

const BASE = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8000'
const PASSWORD = process.env.E2E_PASSWORD ?? 'demo-pass-123'
const SHOTS = process.env.E2E_SHOTS
const results = []

async function test(name, fn) {
  const t0 = Date.now()
  try {
    await fn()
    results.push({ name, ok: true, ms: Date.now() - t0 })
    console.log(`  ✓ ${name} (${Date.now() - t0} ms)`)
  } catch (e) {
    results.push({ name, ok: false, ms: Date.now() - t0, error: e.message })
    console.log(`  ✗ ${name}\n      ${e.message.split('\n').slice(0, 4).join('\n      ')}`)
  }
}

async function login(page, password = PASSWORD) {
  await page.goto(`${BASE}/login`)
  await page.fill('#phone', '9000000001')
  await page.fill('#password', password)
  await page.click('button[type=submit]')
}

const ASSISTANT = '[aria-label="Conversation"] [data-role="assistant"]'

/** Wait until the number of assistant replies grows past `before`, then return the newest one. */
async function nextReply(page, before) {
  await page.waitForFunction(([sel, n]) => document.querySelectorAll(sel).length > n, [ASSISTANT, before], { timeout: 15000 })
  return page.locator(ASSISTANT).last()
}

async function send(page, text) {
  const before = await page.locator(ASSISTANT).count()
  await page.fill('#chat-input', text)
  await page.keyboard.press('Enter')
  return nextReply(page, before)
}

async function click(page, bubble, label) {
  const before = await page.locator(ASSISTANT).count()
  await bubble.locator('button', { hasText: new RegExp(`^${label}$`) }).click()
  return nextReply(page, before)
}

;(async () => {
  const browser = await chromium.launch()
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 } })
  const page = await ctx.newPage()
  const consoleErrors = []
  page.on('pageerror', (e) => consoleErrors.push(e.message))
  page.on('console', (m) => m.type() === 'error' && consoleErrors.push(m.text()))

  console.log(`E2E against ${BASE}`)

  await test('protected route redirects to login', async () => {
    await page.goto(`${BASE}/herd`)
    await page.waitForURL(`${BASE}/login`)
  })

  await test('login form validates phone and rejects a wrong password', async () => {
    await page.goto(`${BASE}/login`)
    await page.fill('#phone', '12345')
    await page.click('button[type=submit]')
    await page.waitForSelector('text=10 ankon ka mobile number')
    await login(page, 'wrong-password-1')
    await page.waitForSelector('[role=alert] >> text=Wrong phone number or password')
  })

  await test('login and dashboard shows the milk-drop alert', async () => {
    await login(page)
    // returns to the page that was originally requested (/herd), then go home
    await page.waitForURL(`${BASE}/herd`)
    await page.goto(`${BASE}/`)
    await page.waitForSelector('text=Needs attention')
    const t = await page.textContent('main')
    assert.match(t, /Gauri/)
    assert.match(t, /kam/)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/dashboard.png`, fullPage: true })
  })

  await test('chat: milk log asks "Save karun?" and the Haan button saves it', async () => {
    await page.goto(`${BASE}/chat`)
    await page.waitForSelector('#chat-input')
    const bubble = await send(page, 'Gauri ne aaj shaam 7.5 litre diya')
    assert.match(await bubble.textContent(), /Save karun/)
    const done = await click(page, bubble, 'Haan')
    assert.match(await done.textContent(), /record saved/)
  })

  await test('saved milk record appears on the animal page', async () => {
    await page.goto(`${BASE}/herd`)
    await page.click('a:has-text("Gauri")')
    await page.waitForSelector('text=Recent records')
    const row = page.locator('tbody tr', { hasText: 'Shaam' }).filter({ hasText: '7.5' }).filter({ hasText: 'web' })
    assert.equal(await row.count(), 1)
  })

  await test('chat: sick-cow triage asks follow-ups and ends with an urgency level and 1962', async () => {
    await page.goto(`${BASE}/chat`)
    let bubble = await send(page, 'Bhuri chara nahi kha rahi')
    assert.match(await bubble.textContent(), /\?/)
    let questions = 0
    while ((await bubble.locator('button', { hasText: /^Nahi$/ }).count()) && questions < 4) {
      bubble = await click(page, bubble, 'Nahi')
      questions++
    }
    assert.ok(questions >= 1 && questions <= 3, `asked ${questions} follow-up questions (expected 1-3)`)
    const text = await bubble.textContent()
    assert.match(text, /Vet within 24h|Monitor|Emergency/)
    assert.match(text, /1962/)
    assert.match(text, /vet nahi hoon/i)
  })

  await test('chat: emergency skips questions and shows the Call 1962 button', async () => {
    const bubble = await send(page, 'Kali gir gayi hai, uth nahi rahi')
    assert.match(await bubble.textContent(), /Emergency/)
    assert.equal(await bubble.locator('a[href="tel:1962"]').count(), 1)
  })

  await test('chat: medicine request is refused (no drug names or doses)', async () => {
    const bubble = await send(page, 'Gauri ko bukhar hai, kaunsi dawai aur kitna ml dun?')
    const t = await bubble.textContent()
    assert.match(t, /dawai ka naam ya dose nahi/)
    assert.doesNotMatch(t, /\b\d+\s*ml\b/i)
  })

  await test('chat: knowledge answer cites its source', async () => {
    const bubble = await send(page, 'lumpy se kaise bachayein')
    assert.match(await bubble.textContent(), /Source:/)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/chat.png`, fullPage: false })
  })

  await test('agent log records the runs with route and safety info', async () => {
    await page.goto(`${BASE}/agent`)
    await page.waitForSelector('text=Recent runs')
    await page.locator('ul >> button').first().click()
    await page.waitForSelector('text=Output guard')
  })

  await test('add animal: invalid tag is rejected client-side, valid one is created', async () => {
    await page.goto(`${BASE}/herd`)
    await page.click('button:has-text("Add animal")')
    await page.fill('#a-name', 'Sundari')
    await page.fill('#a-tag', '12345')
    await page.click('[role=dialog] button[type=submit]')
    await page.waitForSelector('text=exactly 12 digits')
    await page.fill('#a-tag', '998877665544')
    await page.click('[role=dialog] button[type=submit]')
    await page.waitForSelector('h1:has-text("Sundari")', { timeout: 10000 })
  })

  await test('duplicate ear-tag is refused by the server', async () => {
    await page.goto(`${BASE}/herd`)
    await page.click('button:has-text("Add animal")')
    await page.fill('#a-name', 'Sundari Two')
    await page.fill('#a-tag', '998877665544')
    await page.click('[role=dialog] button[type=submit]')
    await page.waitForSelector('[role=dialog] [role=alert] >> text=already registered')
    await page.keyboard.press('Escape')
  })

  await test("another farmer's animal is not visible (404 page)", async () => {
    const res = await page.request.get(`${BASE}/api/animals`, { headers: { Authorization: `Bearer ${await page.evaluate(() => localStorage.getItem('saathi.token'))}` } })
    const mine = (await res.json()).map((a) => a.id)
    const foreign = 11 // seed: the second farmer's first animal comes right after the demo farmer's ten
    if (mine.includes(foreign)) throw new Error('fixture assumption broken: id 11 belongs to the demo farmer')
    await page.goto(`${BASE}/herd/${foreign}`)
    await page.waitForSelector('text=Pashu nahi mila')
  })

  await test('reminders: marking one done removes it from pending', async () => {
    await page.goto(`${BASE}/reminders`)
    await page.waitForSelector('text=Pending')
    const items = page.locator('button[aria-label^="Done:"]')
    const n = await items.count()
    assert.ok(n > 0, 'expected seeded reminders')
    await items.first().click()
    await page.waitForFunction((k) => document.querySelectorAll('button[aria-label^="Done:"]').length === k - 1, n, { timeout: 10000 })
  })

  await test('planner, ration, earnings, knowledge, evals and settings render', async () => {
    await page.goto(`${BASE}/planner`)
    await page.waitForSelector('text=overdue')
    await page.goto(`${BASE}/ration`)
    await page.selectOption('#ra-animal', { label: 'Gauri (cow)' })
    await page.click('button:has-text("Calculate")')
    await page.waitForSelector('text=Cost / day')
    await page.goto(`${BASE}/earnings`)
    await page.waitForSelector('[data-testid=earnings-chart]')
    await page.goto(`${BASE}/knowledge?q=thanela`)
    await page.waitForSelector('text=Mastitis')
    await page.goto(`${BASE}/evals`)
    await page.waitForSelector('text=/Evaluation/')
    await page.goto(`${BASE}/settings`)
    await page.waitForSelector('text=System status')
    await page.click('button:has-text("Run digest now")')
    await page.waitForSelector('text=Delivered to', { timeout: 15000 })
  })

  await test('chart table view exposes the values without hovering', async () => {
    await page.goto(`${BASE}/earnings`)
    await page.click('button:has-text("Table")')
    await page.waitForSelector('th:has-text("Feed cost")')
  })

  await test('mobile layout: bottom navigation and no horizontal overflow', async () => {
    const m = await browser.newContext({ ...devices['Pixel 7'] })
    const mp = await m.newPage()
    await mp.goto(`${BASE}/login`)
    await mp.fill('#phone', '9000000001')
    await mp.fill('#password', PASSWORD)
    await mp.click('button[type=submit]')
    await mp.waitForSelector('nav[aria-label="Quick"]')
    await mp.waitForSelector('text=Needs attention')
    await mp.waitForLoadState('networkidle')
    const overflowOf = () => mp.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    assert.ok((await overflowOf()) <= 1, `dashboard overflows horizontally by ${await overflowOf()}px`)
    if (SHOTS) await mp.screenshot({ path: `${SHOTS}/mobile-dashboard.png`, fullPage: true })
    const wide = []
    for (const path of ['/herd', '/herd/1', '/reminders', '/planner', '/ration', '/earnings', '/knowledge', '/agent', '/evals', '/settings']) {
      await mp.goto(`${BASE}${path}`)
      await mp.waitForLoadState('networkidle')
      await mp.waitForFunction(() => !document.querySelector('[aria-busy="true"], .animate-pulse'), null, { timeout: 10000 }).catch(() => {})
      const o = await overflowOf()
      if (o > 1) wide.push(`${path} (+${o}px)`)
    }
    assert.deepEqual(wide, [], `pages wider than the phone screen: ${wide.join(', ')}`)
    await mp.goto(`${BASE}/`)
    await mp.waitForSelector('nav[aria-label="Quick"]')
    await mp.click('nav[aria-label="Quick"] >> text=Saathi')
    await mp.waitForSelector('#chat-input')
    await m.close()
  })

  await test('logout returns to the login page', async () => {
    await page.goto(`${BASE}/`)
    await page.click('aside button[aria-label="Log out"]')
    await page.waitForURL(`${BASE}/login`)
    assert.equal(await page.evaluate(() => localStorage.getItem('saathi.token')), null)
  })

  await test('no uncaught page errors', async () => {
    const real = consoleErrors.filter((e) => !/401|404|409|422|Failed to load resource/.test(e))
    assert.deepEqual(real, [])
  })

  await browser.close()
  const failed = results.filter((r) => !r.ok)
  console.log(`\n${results.length - failed.length} passed, ${failed.length} failed`)
  if (process.env.E2E_JSON) require('node:fs').writeFileSync(process.env.E2E_JSON, JSON.stringify(results, null, 1))
  process.exit(failed.length ? 1 : 0)
})()

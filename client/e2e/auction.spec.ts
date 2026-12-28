import { expect, test, type Page } from '@playwright/test'

const path = '/api/auctions/auc_001'
const capture = async (page: Page, name: string) => {
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({path: 'test-results/' + name + '.png', fullPage: true})
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
}

test.beforeEach(async ({ request }) => {
  expect((await request.post('/api/test/reset')).ok()).toBe(true)
})

test('two bidders see the same price, extension, award and result', async ({ page, browser, request }) => {
  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' })
  await page.goto('/')
  await mobile.goto(page.url())
  await expect(page.getByRole('heading', {level: 1})).toContainText('Charizard')
  await expect(page.getByText('No bids yet')).toBeVisible()
  await expect(page.getByText('Live auction')).toBeVisible()
  await capture(page, 'desktop')
  await page.getByRole('button', { name: 'Enlarge card' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await mobile.getByRole('combobox').selectOption('user_2')
  await capture(mobile, 'mobile')
  await mobile.getByLabel('Your bid').fill('975000')
  await page.getByRole('button', {name: '+50K'}).click()
  await page.getByRole('button', {name: 'Place bid'}).click()
  await expect(mobile.getByText('Rp 1.000.000').first()).toBeVisible()
  await expect(mobile.getByLabel('Your bid')).toHaveValue('975000')
  await expect(mobile.getByRole('alert')).toContainText('below')
  await expect(page.getByText('130 XP')).toBeVisible()
  await expect(page.getByRole('button', {name:'You’re leading'})).toBeDisabled()
  await request.post('/api/test/deadline?remaining_ms=4800')
  for (const tab of [page,mobile]) {
    await tab.evaluate(() => window.dispatchEvent(new Event('focus')))
    await expect(tab.locator('.timer')).toHaveClass(/urgent/)
  }
  await capture(mobile, 'urgent')
  await mobile.getByRole('button', {name:'Min. Rp 1.050.000'}).click()
  await mobile.getByRole('button', {name:'Place bid'}).click()
  await expect(page.getByRole('listitem')).toHaveCount(2)
  await expect(page.getByRole('timer')).toHaveText(/00:3[0-5]/)
  await expect(page.locator('.sr')).toContainText('outbid')
  await expect(page.locator('.sr')).toContainText('extended')
  await capture(page, 'bids')
  await expect(mobile.getByText('350 XP')).toBeVisible()
  await request.post('/api/test/deadline?remaining_ms=700')
  for (const tab of [page,mobile]) await tab.evaluate(() => window.dispatchEvent(new Event('focus')))
  await expect(mobile.getByText('You won the auction!')).toBeVisible()
  await expect(page.getByText('poke_hunter_id won')).toBeVisible()
  await mobile.close()
})
test('empty auction ends after a same-deadline ACTIVE response', async ({ page }) => {
  const sample = await (await page.request.get(path)).json()
  let seen = 0
  const deadline = Date.now() + 750
  await page.route('**' + path + '/events', route => route.abort())
  await page.route('**' + path, route => {
    seen++
    const remaining = seen === 1 ? 750 : seen === 2 ? 230 : 0
    return route.fulfill({json:{...sample, server_time:new Date(deadline-remaining).toISOString(),
      auction:{...sample.auction,ends_at:new Date(deadline).toISOString(),
        status:remaining ? 'ACTIVE' : 'ENDED',outcome:remaining ? null : 'UNSOLD'}}})
  })
  await page.goto('/')
  await expect(page.getByText('No winning bid')).toBeVisible({timeout:3500})
  expect(seen).toBe(3)
})

test('missed and stale updates never overwrite a draft or replay a bid', async ({page,request}) => {
  // Simulate a disconnected subscriber to exercise an actual stale-price POST.
  await page.route('**' + path + '/events', route => route.abort())
  await page.goto('/')
  await expect(page.getByText('Reconnecting')).toBeVisible()
  await page.getByLabel('Your bid').fill('1000000')
  const other = await request.post(path+'/bids',{data:{user_id:'user_2',amount:1000000}})
  expect(other.status()).toBe(201)
  await page.getByRole('button', {name:'Place bid'}).click()
  await expect(page.getByRole('alert')).toContainText('Another bidder already placed')
  await expect(page.getByRole('listitem')).toHaveCount(1)
  await page.getByLabel('Your bid').fill('1050000')
  // A GET started before the next offer is held until a newer GET completes.
  let release!: () => void
  const hold = new Promise<void>(resolve => { release = resolve })
  let held = false
  await page.route('**'+path, async route => {
    const previous = await route.fetch()
    held = true
    await hold
    await route.fulfill({response:previous}).catch(() => {})
  }, {times:1})
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await expect.poll(() => held).toBe(true)
  await page.getByRole('button',{name:'Place bid'}).click()
  await expect(page.getByRole('listitem')).toHaveCount(2)
  release()
  await expect(page.getByRole('button',{name:'You’re leading'})).toBeDisabled()
  await expect(page.getByRole('listitem')).toHaveCount(2)
})

test('a failed stream reconnects, fetches missed bids and restores a late extension', async ({page,request}) => {
  await page.route('**'+path+'/events', route => route.fulfill({ status: 503 }), {times:1})
  await page.route('**/sv4a-349.webp', route => route.abort())
  await page.goto('/')
  await expect(page.getByText('Reconnecting')).toBeVisible()
  await expect(page.getByText('Image unavailable', {exact:false})).toBeVisible()
  await request.post('/api/test/deadline?remaining_ms=4000')
  const other = await request.post(path+'/bids',{data:{user_id:'user_2',amount:1000000}})
  expect(other.status()).toBe(201)
  await expect(page.getByText('Live auction')).toBeVisible({timeout:6500})
  await expect(page.getByRole('listitem')).toHaveCount(1)
  await expect(page.getByRole('timer')).toHaveText(/00:(2[5-9]|3[0-4])/)
  await expect(page.getByRole('button',{name:'Place bid'})).toBeEnabled()
})

test('a missed extension restores bidding at local zero without a reload', async ({page,request}) => {
  await page.route('**'+path+'/events', route => route.abort())
  await request.post('/api/test/deadline?remaining_ms=2000')
  await page.goto('/')
  await expect(page.locator('.timer')).toHaveClass(/urgent/)
  const response = await request.post(path+'/bids',{data:{user_id:'user_2',amount:1000000}})
  expect(response.status()).toBe(201)
  await expect(page.getByRole('listitem')).toHaveCount(1,{timeout:3500})
  await expect(page.locator('.timer')).not.toHaveClass(/urgent/)
  await expect(page.getByLabel('Your bid')).toHaveValue('1.050.000')
  await expect(page.getByRole('button',{name:'Place bid'})).toBeEnabled()
})

test('an XP rule change reaches the open page and the next bid', async ({page,request}) => {
  const change = (xp_per_bid: number) =>
    request.put('/api/admin/xp-rule', {data:{admin_id:'admin_1', xp_per_bid, reason:'Browser test'}})
  await page.goto('/')
  await expect(page.getByText('Live auction')).toBeVisible()
  const reward = page.locator('.reward')
  await expect(reward).toHaveText('Earn +10 XP per successful bid')
  expect((await change(0)).ok()).toBe(true)
  await expect(reward).toHaveText('Bids currently earn no XP')
  expect((await change(25)).ok()).toBe(true)
  await expect(reward).toHaveText('Earn +25 XP per successful bid')
  await page.getByRole('button',{name:'Place bid'}).click()
  await expect(page.getByText('145 XP')).toBeVisible()
})

import { test, expect } from '@playwright/test';

test('calendar keeps the selected day across views, filters, languages and browser history', async ({
  page,
}) => {
  await page.goto('/calendar?date=2027-01-27&period=2026-Q3');
  await expect(page.locator('.cal-grid')).toHaveCount(1);
  await expect(page).not.toHaveURL(/period=/);
  await expect(page.locator('#period-select')).toBeHidden();
  await expect(page.locator('.cal-row')).toHaveCount(2);
  await page.locator('.cal-row').first().press('Enter');
  await expect(page.locator('.cal-detail')).toContainText('Modelo 130');
  await expect(page.locator('.cal-detail a').first()).toHaveAttribute(
    'href',
    /calendario-contribuyente-2027/,
  );
  await page.keyboard.press('Escape');
  await page.locator('[data-mode=quarter]').click();
  await expect(page.locator('.cal-grid')).toHaveCount(3);
  await page.locator('[data-day="2027-02-01"]').click();
  await page.locator('[data-mode=week]').click();
  await expect(page.locator('.cal-week button')).toHaveCount(7);
  await page.locator('[data-mode=day]').click();
  await expect(page.locator('.cal-row')).toHaveCount(8);
  await page.locator('[data-mode=list]').click();
  await page.locator('input[type=search]').fill('303');
  await expect(page.locator('.cal-row')).toHaveCount(1);
  await expect(page).toHaveURL(/q=303/);
  await page.reload();
  await expect(page.locator('.cal-row')).toContainText('Modelo 303');
  await page.locator('[data-locale=es]').click();
  await expect(page.locator('.cal-row')).toContainText('Fin de presentación');
  await page.locator('[data-locale=en]').click();
  await expect(page.locator('.cal-row')).toContainText('Filing deadline');
  await page.goBack();
  await expect(page.locator('[data-mode=day]')).toHaveAttribute('aria-pressed', 'true');
  await expect(page).toHaveURL(/date=2027-02-01/);
});
test('calendar works at phone width, including a custom list interval and retry', async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.route('**/api/calendar?*', (r) => r.abort(), { times: 1 });
  await page.goto('/calendar?date=2027-01-15');
  await page.locator('.financial-calendar [role=alert] button').click();
  for (const view of ['month', 'quarter', 'day', 'week', 'list']) {
    await page.locator('[data-mode=' + view + ']').click();
    await expect(page.locator('[data-mode=' + view + ']')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.locator('.cal-panel')).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      375,
    );
  }
  await page.locator('.cal-fields input[type=date]').first().fill('2027-01-01');
  await page.locator('.cal-fields input[type=date]').last().fill('2027-02-01');
  await page.locator('.cal-fields button').click();
  await expect(page).toHaveURL(/to=2027-02-02/);
  await page.locator('.cal-head button').click();
  await expect(page.locator('.cal-row').first()).toContainText('1 фев');
  await page.locator('.cal-fields select').first().selectOption('expense');
  await expect(page.locator('.cal-row')).toHaveCount(0);
  await expect(page).toHaveURL(/category=expense/);
});

test('calendar API requires a session and accepts reads only', async ({ page }) => {
  const endpoint = '/api/calendar?from=2027-01-01&to=2027-02-01';
  expect((await page.request.get(endpoint)).status()).toBe(400);
  await page.goto('/calendar');
  await expect(page.locator('.cal-panel')).toBeVisible();
  expect((await page.request.get(endpoint)).status()).toBe(200);
  expect((await page.request.get(endpoint + '&from=2027-01-01')).status()).toBe(400);
  expect(
    (
      await page.request.post(endpoint, { headers: { Origin: new URL(page.url()).origin } })
    ).status(),
  ).toBe(404);
});

test('calendar legend matches event fills, borders and compact markers in both themes', async ({
  page,
}) => {
  const examples = [
    ['income', 'received', 'in', 'positive'],
    ['expense', 'spent', 'out', 'negative'],
    ['tax', 'deadline', null, 'tax'],
    ['reta', 'funds', null, 'warning'],
    ['reta', 'reta', 'due', 'warning'],
    ['documents', 'bill', null, 'neutral'],
  ] as const;
  await page.route('**/api/calendar?*', async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.events = examples.map(([category, kind, flow], i) => ({
      id: kind,
      date: '2027-01-' + (25 + i),
      category,
      kind,
      flow,
      amount_minor: null,
      status: 'verify',
    }));
    await route.fulfill({ response, json: data });
  });
  await page.goto('/calendar?date=2027-01-30');
  await expect(page.locator('.cal-legend .neutral')).toContainText('Документы');
  await expect(page.locator('.cal-legend .warning')).toContainText('RETA');
  const themeSwitch = page.locator('.sidebar .theme-switch');
  for (const [theme, buttonName] of [
    ['light', 'Светлая тема'],
    ['dark', 'Темная тема'],
  ]) {
    await page.setViewportSize({ width: 1440, height: 950 });
    await themeSwitch.getByRole('button', { name: buttonName }).click();
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
    const palette = await page
      .locator('.cal-legend span')
      .evaluateAll((items) => items.map((item) => getComputedStyle(item).borderInlineStartColor));
    expect(new Set(palette).size).toBe(5);
    for (const [i, [, , , tone]] of examples.entries()) {
      const event = page.locator('.cal-event').nth(i);
      await event.hover();
      const key = page.locator('.cal-legend .' + tone);
      await expect(key).toHaveCSS('border-inline-start-width', '4px');
      for (const prop of ['background-color', 'color', 'border-inline-start-color']) {
        await expect(event).toHaveCSS(
          prop,
          await key.evaluate((el, p) => getComputedStyle(el).getPropertyValue(p), prop),
        );
      }
    }
    await page.setViewportSize({ width: 375, height: 812 });
    for (const [i, [, , , tone]] of examples.entries()) {
      const key = page.locator('.cal-legend .' + tone);
      const marker = page.locator('.cal-dots i').nth(i);
      await expect(marker).toBeVisible();
      await expect(marker).toHaveCSS(
        'background-color',
        await key.evaluate((el) => getComputedStyle(el).borderInlineStartColor),
      );
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      375,
    );
  }
});

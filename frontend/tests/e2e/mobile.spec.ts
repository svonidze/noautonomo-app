import { test, expect, type Page } from '@playwright/test';
import { nativeFixture, REVIEW_ID as ID, DOCUMENT_ID as DOC } from '../fixtures/review.ts';
import analyticsFixture from '../fixtures/analytics.json' with { type: 'json' };
import nav from '../../src/locales/ru/nav.json' with { type: 'json' };
import charts from '../../src/locales/ru/charts.json' with { type: 'json' };
import transactions from '../../src/locales/ru/transactions.json' with { type: 'json' };

const PHONE = { width: 375, height: 812 };
const overflows = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
const visibleCharts = (page: Page) => page.locator('svg.chart-svg:visible').count();

/** The expense review of the shared fixture: the route answers from the fixture, not the ledger. */
async function expenseReview(page: Page) {
  await page.route(`**/api/transactions/${ID}`, (route) =>
    route.fulfill({
      json: {
        transaction: {
          transaction_id: ID,
          entry_type: 'expense',
          lifecycle_status: 'needs_review',
          currency: 'EUR',
        },
        period: { period_key: '2026-Q3' },
      },
    }),
  );
  await page.route(`**/api/document/${DOC}/preview`, (route) =>
    route.fulfill({ contentType: 'text/plain', body: 'Synthetic document' }),
  );
  await page.route(`**/api/expense-workflows/${ID}`, (route) =>
    route.fulfill({ json: nativeFixture() }),
  );
}

test('on a phone each screen opens under a short header, folds its menu and never scrolls sideways', async ({
  page,
}) => {
  await expenseReview(page);
  await page.setViewportSize(PHONE);
  const screens: [string, string][] = [
    ['/dashboard?period=2026-Q3', nav['nav.dashboard']],
    ['/review?period=2026-Q3', nav['nav.review']],
    ['/expenses?period=2026-Q3', nav['nav.expenses']],
    ['/taxes?period=2026-Q3', nav['nav.taxes']],
    [`/review/${ID}?period=2026-Q3`, nav['nav.review']],
  ];
  for (const [route, section] of screens) {
    await page.goto(route);
    await expect(page.locator('#app')).toHaveAttribute('aria-busy', 'false');
    const header = await page.locator('.sidebar').boundingBox();
    expect(header!.height, route).toBeLessThanOrEqual(112);
    await expect(page.locator('.nav-current'), route).toHaveText(section);
    await expect(page.locator('.nav-toggle'), route).toHaveAttribute('aria-expanded', 'false');
    await expect(page.locator('#primary-nav'), route).toBeHidden();
    expect(await overflows(page), route).toBe(false);
    expect(await visibleCharts(page), route).toBe(0);
  }
});

test('the phone menu opens and closes from the keyboard and closes on a route change', async ({
  page,
}) => {
  await page.setViewportSize(PHONE);
  await page.goto('/dashboard?period=2026-Q3');
  const toggle = page.locator('.nav-toggle'),
    menu = page.locator('#primary-nav');
  await expect(toggle).toHaveAttribute('aria-controls', 'primary-nav');
  await toggle.focus();
  await page.keyboard.press('Enter');
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(menu).toBeVisible();
  await expect(menu.locator('a[data-view][data-spa]')).toHaveCount(10);
  await expect(menu.locator('a[data-view]').nth(1)).toHaveAttribute('href', '/calendar');
  await page.keyboard.press('Tab');
  await expect(menu.locator('a[data-view="dashboard"]')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect(toggle).toBeFocused();
  // Open, the menu starts with the brand name and the owner; folded, they stay in the
  // accessibility tree without a visible box.
  const brand = page.locator('.brand > span:last-child');
  expect(await brand.evaluate((node) => node.getBoundingClientRect().width)).toBeLessThanOrEqual(1);
  await expect(page.getByRole('complementary')).toContainText('Autónomo');
  await page.keyboard.press('Enter');
  const [name, links] = [(await brand.boundingBox())!, (await menu.boundingBox())!];
  expect(name.height).toBeGreaterThan(20);
  expect(name.y + name.height).toBeLessThanOrEqual(links.y);
  await expect(page.locator('#profile-name')).toBeVisible();
  await menu.locator('a[data-view="review"]').click();
  await expect(page).toHaveURL(/\/review\?period=2026-Q3$/);
  await expect(menu).toBeHidden();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect(page.locator('.nav-current')).toHaveText(nav['nav.review']);
  // A route change from outside the menu closes it too: Back returns to the overview.
  await toggle.click();
  await expect(menu).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/dashboard\?period=2026-Q3$/);
  await expect(menu).toBeHidden();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  expect(await overflows(page)).toBe(false);
});

test('without a section to name, the phone bar keeps «Меню» at its end', async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto('/dashboard?period=2026-Q3');
  await expect(page.locator('#app')).toHaveAttribute('aria-busy', 'false');
  await page.evaluate(() => {
    history.pushState(null, '', '/nowhere');
    dispatchEvent(new PopStateEvent('popstate'));
  });
  await expect(page.locator('.nav-current')).toHaveCount(0);
  const [bar, toggle] = [
    (await page.locator('.sidebar').boundingBox())!,
    (await page.locator('.nav-toggle').boundingBox())!,
  ];
  expect(toggle.width).toBeLessThan(120);
  expect(Math.abs(bar.x + bar.width - 12 - (toggle.x + toggle.width))).toBeLessThanOrEqual(1);
});

test('on a phone a chart opens as its data table and draws only on request', async ({ page }) => {
  const data = structuredClone(analyticsFixture);
  // Four quarters of one year: the widest axis labels a phone chart has to fit.
  data.datasets.quarterly_tax_due.points = [1, 2, 3, 4].map((quarter) => ({
    period_key: `2026-Q${quarter}`,
    modelo130: { result_minor: quarter * 10000, payable_minor: quarter * 10000, source: 'filed' },
    modelo303: { result_minor: quarter * 5000, payable_minor: quarter * 5000, source: 'filed' },
  }));
  await page.route('**/api/analytics?**', (route) => route.fulfill({ json: data }));
  await page.setViewportSize(PHONE);
  await page.goto('/dashboard?period=2026-Q3');
  await page.locator('details.analytics-details > summary').click();
  const chart = page.locator('#chart-tax-due');
  await expect(chart.locator('details.chart-data')).toHaveAttribute('open', '');
  await expect(chart.locator('details.chart-data tbody tr')).toHaveCount(4);
  const plot = chart.locator('details.chart-plot');
  await expect(plot).not.toHaveAttribute('open');
  await expect(plot.locator(':scope > summary')).toHaveText(charts['charts.showChart']);
  expect(await visibleCharts(page)).toBe(0);
  await plot.locator(':scope > summary').click();
  await expect(chart.locator('svg.chart-svg')).toBeVisible();
  await expect(plot.locator(':scope > summary')).toHaveText(charts['charts.hideChart']);
  // The quarter labels under the bars stand apart.
  const labels = await chart
    .locator('svg.chart-svg text.chart-axis-text[text-anchor="middle"]')
    .evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().toJSON()));
  expect(labels).toHaveLength(4);
  for (let index = 1; index < labels.length; index++)
    expect(labels[index].left).toBeGreaterThanOrEqual(labels[index - 1].right);
  expect(await overflows(page)).toBe(false);
});

test('on a wide screen the AEAT filters stay inside their panel and short headers stay whole', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/aeat-documents');
  await expect(page.locator('#app')).toHaveAttribute('aria-busy', 'false');
  const panel = (await page.locator('.aeat-filter-grid').locator('xpath=..').boundingBox())!;
  const fields = await page
    .locator('.aeat-filter-grid :is(input, select)')
    .evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().toJSON()));
  expect(fields).toHaveLength(5);
  for (const field of fields) {
    expect(field.left).toBeGreaterThanOrEqual(panel.x + 8);
    expect(field.right).toBeLessThanOrEqual(panel.x + panel.width - 8);
  }
  const lines = (cell: HTMLElement) => {
    const range = document.createRange();
    range.selectNodeContents(cell);
    return new Set([...range.getClientRects()].map((rect) => Math.round(rect.top))).size;
  };
  await expect(page.locator('.nav-toggle')).toBeHidden();
  await expect(page.locator('#primary-nav')).toBeVisible();
  expect(
    await page.locator('.aeat-documents-table th', { hasText: 'Modelo' }).evaluate(lines),
  ).toBe(1);
  // The queue's action column fits its one control on one line.
  await page.goto('/review?period=2026-Q3');
  const actions = page.locator('.review-queue-table td.table-actions > *');
  await expect(actions).toHaveCount(2);
  for (const control of await actions.all()) expect(await control.evaluate(lines)).toBe(1);
});

test('beside the sidebar on a tablet a table reads as labelled cards', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto('/review?period=2026-Q3');
  await expect(page.locator('#app')).toHaveAttribute('aria-busy', 'false');
  await expect(page.locator('.nav-toggle')).toBeHidden();
  // Each cell is a block under its own column label, as on a phone.
  const originalAmount = page.locator('.review-queue-table td.amount').nth(0);
  const eurAmount = page.locator('.review-queue-table td.amount').nth(1);
  expect(
    await originalAmount.evaluate((cell) => [
      getComputedStyle(cell).display,
      getComputedStyle(cell, '::before').content,
    ]),
  ).toEqual(['block', `"${transactions['transactions.originalAmount']}"`]);
  expect(
    await eurAmount.evaluate((cell) => [
      getComputedStyle(cell).display,
      getComputedStyle(cell, '::before').content,
    ]),
  ).toEqual(['block', `"${transactions['transactions.amountEur']}"`]);
  expect(await overflows(page)).toBe(false);
});

test('the compact sidebar keeps the selected route, preferences and keyboard navigation', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 800 });
  await page.goto('/review?period=2026-Q3&tab=posting');
  const toggle = page.locator('.sidebar-toggle');
  const sidebar = page.locator('.sidebar');
  const preferences = sidebar.locator('.sidebar-preferences');
  const nav = page.locator('#primary-nav');
  await expect(page.locator('.topbar .locale-control')).toHaveCount(0);
  await expect(sidebar).toHaveCSS('width', '220px');
  await expect(preferences.locator('[data-locale]')).toHaveCount(3);
  await preferences.locator('[data-locale=en]').click();
  await expect(toggle).toHaveAccessibleName('Collapse sidebar');
  const url = page.url();
  await toggle.press('Enter');
  await expect(toggle).toHaveAccessibleName('Expand sidebar');
  await expect(sidebar).toHaveCSS('width', '80px');
  await expect(page.locator('.workspace')).toHaveCSS('margin-left', '80px');
  await expect(nav.getByRole('link', { name: 'Review' })).toHaveAttribute('aria-current', 'page');
  await page.keyboard.press('Tab');
  const first = nav.getByRole('link', { name: 'Overview' });
  await expect(first).toBeFocused();
  await expect(first.locator('.nav-label')).toHaveCSS('opacity', '1');
  await preferences.locator('.compact-locale').selectOption('es');
  await preferences.getByRole('button', { name: 'Tema oscuro' }).click();
  await expect(page).toHaveURL(url);
  await page.reload();
  await expect(preferences.locator('.compact-locale')).toHaveValue('es');
  await expect(preferences.getByRole('button', { name: 'Tema oscuro' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.setViewportSize({ width: 768, height: 520 });
  await expect(sidebar).toHaveCSS('width', '80px');
  await expect(preferences).toBeInViewport();
  const last = nav.locator('[data-view=settings]');
  await last.hover();
  const tooltip = last.locator('.nav-label');
  await expect(tooltip).toHaveCSS('opacity', '1');
  await expect
    .poll(async () => Math.abs((await last.boundingBox())!.y - (await tooltip.boundingBox())!.y))
    .toBeLessThan(5);
  await nav.locator('[data-view=expenses]').click();
  await expect(page).toHaveURL(/expenses\?period=2026-Q3/);
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await page.setViewportSize(PHONE);
  await expect(toggle).toBeHidden();
  await expect(preferences).toBeHidden();
  await page.locator('.nav-toggle').click();
  await expect(preferences.locator('.compact-locale')).toBeHidden();
  await preferences.locator('[data-locale=ru]').click();
  await preferences.getByRole('button', { name: 'Светлая тема' }).click();
  expect(await overflows(page)).toBe(false);
  await page.keyboard.press('Escape');
  await expect(page.locator('.nav-toggle')).toBeFocused();
  await page.setViewportSize({ width: 768, height: 1024 });
  await expect(preferences.locator('.compact-locale')).toHaveValue('ru');
  await toggle.click();
  await expect(page.locator('.workspace')).toHaveCSS('margin-left', '220px');
  await page.reload();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
});

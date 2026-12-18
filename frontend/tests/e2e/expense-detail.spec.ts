import { test, expect, type Page } from '@playwright/test';
const ID = '11111111-1111-4111-8111-111111111111';
const ORIGINAL = '33333333-3333-4333-8333-333333333333';
const DETAIL = `/expenses/${ID}?period=2026-Q3&returnTo=%2Fexpenses%3Fperiod%3D2026-Q3%26q%3DSynthetic`;
function fixture(pending = false) {
  return {
    transaction: {
      transaction_id: ID,
      entry_type: 'expense',
      lifecycle_status: 'posted',
      currency: 'USD',
      original_currency: 'USD',
      amount_original_minor: 12345,
      amount_eur_minor: 11000,
      transaction_date: '2026-04-01',
      booking_date: '2026-04-02',
      created_at: '2026-04-03T11:00:00Z',
      correction_of_transaction_id: ORIGINAL,
      original_period_key: '2026-Q1',
      description: 'Synthetic <source>',
    },
    period: { period_key: '2026-Q2' },
    document: {
      document_id: '22222222-2222-4222-8222-222222222222',
      document_number: 'SYN-EXPENSE',
      issued_on: '2026-03-30',
    },
    workflow_follow_up: { follow_up_pending: pending },
    fx_rate: {
      fx_rate_id: 'fx-detail-1',
      rate: '0.89104901',
      base_currency: 'USD',
      quote_currency: 'EUR',
      rate_date: '2026-04-01',
      rate_source: 'ecb',
      source_reference: 'https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A',
      provenance_kind: 'official',
    },
    tax_treatments: [
      {
        treatment_type: 'expense',
        jurisdiction: 'ES',
        notes: '<script>synthetic escaped note</script>\nsecond line',
        deductible_irpf_minor: 0,
        deductible_vat_minor: null,
        include_modelo130: true,
      },
      {
        treatment_type: 'adjustment',
        jurisdiction: 'ES',
        notes: 'Second treatment note',
        deductible_irpf_minor: -1000,
      },
    ],
  };
}
async function locale(page: Page) {
  await page.locator('[data-locale="en"]').click();
}
test('a posted reverse-charge expense explains who reports the VAT', async ({ page }) => {
  const data = fixture();
  await page.route(`**/api/transactions/${ID}`, (route) =>
    route.fulfill({
      json: {
        ...data,
        tax_treatments: [
          { ...data.tax_treatments[0], tax_code: 'non_eu_service_expense' },
          { ...data.tax_treatments[1], tax_code: 'domestic_expense' },
        ],
      },
    }),
  );
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto(DETAIL);
  const help = page.locator('.reverse-charge-help');
  await expect(help).toHaveCount(1);
  const summary = help.locator('summary');
  await expect(summary).toHaveText('Обратное начисление IVA');
  await expect(help.locator('p')).toBeHidden();
  await summary.focus();
  await page.keyboard.press('Enter');
  await expect(help.locator('p')).toBeVisible();
  await expect(help.locator('p')).toContainText('сами рассчитываете IVA');
  await expect(help.locator('p')).toContainText('Modelo 303');
  await expect(help.locator('p')).toContainText('полный вычет в том же периоде');
});

test('Vue expense uses authoritative period, preserves notes and values, and returns to list query', async ({
  page,
}) => {
  let reads = 0;
  await page.route(`**/api/transactions/${ID}`, (route) => {
    reads++;
    return route.fulfill({ json: fixture() });
  });
  await page.goto(DETAIL);
  await expect(page.locator('[data-vue-owned] h2').first()).toHaveText('SYN-EXPENSE');
  await expect(page).toHaveURL(/period=2026-Q2/);
  await expect(page.locator('.expense-note-text')).toHaveText([
    '<script>synthetic escaped note</script>\nsecond line',
    'Second treatment note',
  ]);
  await expect(page.locator('.expense-detail script')).toHaveCount(0);
  await locale(page);
  await expect(page.locator('.expense-treatment > small')).toHaveText([
    'Expense · Spain',
    'Adjustment · Spain',
  ]);
  const facts = page.locator('.review-facts-list').first();
  await expect(facts).toContainText('Invoice issue date');
  await expect(facts).toContainText('Recognition date');
  await expect(facts).toContainText('Booked on');
  await expect(facts).toContainText('Record created');
  await expect(page.getByRole('link', { name: 'Original expense' })).toHaveAttribute(
    'href',
    `/expenses/${ORIGINAL}?period=2026-Q1`,
  );
  await expect(page.locator('.expense-detail')).toContainText('123.45 USD');
  await expect(page.locator('.expense-detail')).toContainText('€110.00');
  const detailRate = page.locator('.expense-detail .fx-rate-button');
  await expect(detailRate).toHaveText('1 USD = 0.8910 EUR');
  await detailRate.click();
  await expect(page.locator('[data-fx-details-dialog]')).toContainText('1 USD = 0.89104901 EUR');
  await page.keyboard.press('Escape');
  await expect(page.locator('[data-fx-details-dialog]')).toHaveCount(0);
  expect(reads).toBe(1);
  await expect(page.locator('.expense-detail a[target="_blank"]')).toHaveAttribute(
    'rel',
    'noreferrer',
  );
  await page.locator('.expense-detail > .back-link').click();
  await expect(page).toHaveURL(/\/expenses\?period=2026-Q3&q=Synthetic$/);
  await expect(page.locator('.expense-detail')).toHaveCount(0);
  await page.goBack();
  await expect(page.locator('[data-vue-owned] h2').first()).toHaveText('SYN-EXPENSE');
});
test('follow-up POST remains single and busy across locale changes, then reloads detail', async ({
  page,
}) => {
  let posted = false,
    writes = 0,
    reads = 0;
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(`**/api/transactions/${ID}`, (route) => {
    reads++;
    return route.fulfill({ json: fixture(!posted) });
  });
  await page.route(`**/api/expense-workflows/${ID}/follow-up`, async (route) => {
    writes++;
    await gate;
    posted = true;
    await route.fulfill({ json: { status: 'ok' } });
  });
  await page.goto(DETAIL);
  await page.locator('#expense-follow-up').click();
  await locale(page);
  await expect(page.locator('#expense-follow-up')).toBeDisabled();
  await expect(page.locator('#expense-follow-up')).toHaveText('Retry follow-up');
  expect(writes).toBe(1);
  expect(reads).toBe(1);
  release();
  await expect(page.locator('#expense-follow-up')).toHaveCount(0);
  expect(reads).toBe(2);
});
test('a late detail response cannot replace a new route', async ({ page }) => {
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(`**/api/transactions/${ID}`, async (route) => {
    await gate;
    await route.fulfill({ json: fixture() });
  });
  await page.goto(DETAIL);
  await expect(page.locator('#app[data-vue-owned]')).toHaveCount(1);
  await page.locator('a[data-view="income"]').click();
  release();
  await expect(page).toHaveURL(/\/income/);
  await expect(page.locator('.expense-detail')).toHaveCount(0);
  await expect(page.locator('body')).not.toContainText('SYN-EXPENSE');
});
test('follow-up failure is retryable and a late success cannot change another route', async ({
  page,
}) => {
  let writes = 0,
    release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(`**/api/transactions/${ID}`, (route) => route.fulfill({ json: fixture(true) }));
  await page.route(`**/api/expense-workflows/${ID}/follow-up`, async (route) => {
    writes++;
    if (writes === 1)
      return route.fulfill({
        status: 409,
        json: { error: 'Synthetic follow-up conflict', code: 'follow_up_conflict' },
      });
    await gate;
    await route.fulfill({ json: { status: 'ok' } });
  });
  await page.goto(DETAIL);
  await page.locator('#expense-follow-up').click();
  await expect(page.locator('#expense-follow-up-error')).toHaveText('Synthetic follow-up conflict');
  await expect(page.locator('#expense-follow-up')).toBeEnabled();
  await page.locator('#expense-follow-up').click();
  await page.locator('a[data-view="income"]').click();
  release();
  await expect(page).toHaveURL(/\/income/);
  await expect(page.locator('.expense-detail')).toHaveCount(0);
  expect(writes).toBe(2);
});
test('missing, forbidden and wrong-type detail states retain usable navigation', async ({
  page,
}) => {
  await page.route(`**/api/transactions/${ID}`, (route) =>
    route.fulfill({
      status: 404,
      json: { error: 'Synthetic missing', code: 'transaction_not_found' },
    }),
  );
  await page.goto(DETAIL);
  await expect(page.locator('.expense-detail [role="alert"]')).toBeVisible();
  await expect(page.locator('.expense-detail a').first()).toHaveAttribute(
    'href',
    '/expenses?period=2026-Q3&q=Synthetic',
  );
  await page.unroute(`**/api/transactions/${ID}`);
  await page.route(`**/api/transactions/${ID}`, (route) =>
    route.fulfill({ status: 403, json: { error: 'Synthetic denied', code: 'session_forbidden' } }),
  );
  await page.reload();
  await expect(page.locator('.expense-detail [role="alert"]')).toContainText('Synthetic denied');
  await expect(page.locator('.expense-detail [role="alert"] button')).toBeEnabled();
  await page.unroute(`**/api/transactions/${ID}`);
  const data = fixture();
  data.transaction.entry_type = 'income';
  await page.route(`**/api/transactions/${ID}`, (route) => route.fulfill({ json: data }));
  await page.reload();
  await expect(page.locator('.expense-detail a[href="/income?period=2026-Q2"]')).toBeVisible();
});

test('a direct link with a non-canonical UUID loads and is rewritten to the canonical id', async ({
  page,
}) => {
  const canonical = 'abcdef01-2345-4678-8abc-def012345678';
  const data = fixture();
  data.transaction.transaction_id = canonical;
  await page.route(`**/api/transactions/${canonical}`, (route) => route.fulfill({ json: data }));
  await page.goto(`/expenses/${canonical.replaceAll('-', '').toUpperCase()}?period=2026-Q3`);
  await expect(page.locator('[data-vue-owned] h2').first()).toHaveText('SYN-EXPENSE');
  await expect(page).toHaveURL(new RegExp(`/expenses/${canonical}\\?period=2026-Q2$`));
});

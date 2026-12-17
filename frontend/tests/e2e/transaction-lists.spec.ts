import { test, expect } from '@playwright/test';
const ID = '11111111-1111-4111-8111-111111111111';
const OTHER = '22222222-2222-4222-8222-222222222222';
function row(id = ID, kind = 'expense', label = 'Synthetic entry') {
  return {
    transaction_id: id,
    entry_type: kind,
    expense_kind: 'purchase',
    lifecycle_status: 'posted',
    document_status: 'recorded',
    transaction_date: '2026-07-02',
    period_key: '2026-Q3',
    description: label,
    document_number: 'SYN-123',
    counterparty_name: label,
    amount_eur: '90.00',
    amount_original: '100.00',
    currency: 'USD',
    deductible_irpf_eur: '90.00',
    deductible_vat_eur: '0.00',
    ui_context: {
      domain: 'transaction',
      state: 'posted',
      subject_id: id,
      reasons: [] as { code: string }[],
    },
  };
}
function expensePage(
  revision: string,
  rows: ReturnType<typeof row>[],
  more = false,
  offset = rows.length,
) {
  return {
    as_of: '2026-09-05',
    view_revision: revision,
    rows,
    has_more: more,
    next_offset: offset,
    matching_counts: { purchase: 2, amortization: 0 },
    period_counts: { purchase: 2, amortization: 0 },
    summary: {
      purchase: {
        reviewed_total: {
          amount_eur: '180.00',
          known_amount_minor: 18000,
          missing_amount_count: 0,
        },
      },
      amortization: {
        reviewed_total: { amount_eur: '0.00', known_amount_minor: 0, missing_amount_count: 0 },
      },
    },
  };
}
test('income search ignores old replies and keeps current records on a failed retry', async ({
  page,
}) => {
  let release!: () => void,
    oldStarted = false;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(/\/api\/transactions\?/, async (route) => {
    const q = new URL(route.request().url()).searchParams.get('q');
    if (q === 'old') {
      oldStarted = true;
      await gate;
      return route.fulfill({ json: [row(ID, 'income', 'Old reply')] });
    }
    if (q === 'fail')
      return route.fulfill({ status: 503, json: { error: 'Synthetic search unavailable' } });
    return route.fulfill({
      json: [row(ID, 'income', q === 'new' ? 'New reply' : 'Initial reply')],
    });
  });
  await page.goto('/income?period=2026-Q3');
  await expect(page.locator('#transactions-table')).toContainText('Initial reply');
  await page.locator('#transaction-search').fill('old');
  await expect.poll(() => oldStarted).toBe(true);
  await page.locator('#transaction-search').fill('new');
  await expect(page.locator('#transactions-table')).toContainText('New reply');
  release();
  await page.locator('#transaction-search').fill('fail');
  await expect(page.locator('[data-vue-owned] [role="alert"]')).toContainText(
    'Synthetic search unavailable',
  );
  await expect(page.locator('#transactions-table')).toContainText('New reply');
  await expect(page.locator('#transactions-table')).not.toContainText('Old reply');
});
test('income copy preserves original values and cancellation leaves an untouched saved draft', async ({
  page,
}) => {
  const source = row(ID, 'income', 'Synthetic copy');
  source.amount_original = '0.00';
  await page.route(/\/api\/transactions\?/, (route) => route.fulfill({ json: [source] }));
  await page.goto('/income?period=2026-Q3');
  await page.evaluate(() =>
    localStorage.setItem(
      'autonomo.intake-draft',
      JSON.stringify({ schema: 1, values: { document_number: 'SYN-OLDER' } }),
    ),
  );
  await page.locator('[data-copy-transaction-id]').click();
  await expect(page.locator('#vue-intake-dialog')).toBeVisible();
  await expect(page.locator('#vue-intake-form [name="currency"]')).toHaveValue('USD');
  await expect(page.locator('#vue-intake-form [name="gross"]')).toHaveValue('0.00');
  await expect(page.locator('#vue-intake-form [name="document_number"]')).toBeFocused();
  await page.locator('#vue-close-dialog').click();
  await page.locator('#new-entry-button').click();
  await expect(page.locator('#vue-intake-form [name="document_number"]')).toHaveValue('SYN-OLDER');
  await page.locator('#vue-close-dialog').click();
  await page.locator('[data-copy-transaction-id]').click();
  await page.locator('#vue-intake-form [name="document_number"]').fill('Synthetic new invoice');
  await page.locator('[data-locale="en"]').evaluate((button: HTMLElement) => button.click());
  await expect(page.locator('#vue-intake-form [name="document_number"]')).toHaveValue(
    'Synthetic new invoice',
  );
  await expect(page.locator('#vue-intake-form [name="gross"]')).toHaveValue('0.00');
  await page.locator('#vue-close-dialog').click();
  await page.locator('#new-entry-button').click();
  await expect(page.locator('#vue-intake-form [name="document_number"]')).toHaveValue(
    'Synthetic new invoice',
  );
});
test('expense paging restarts a changed revision and search preserves the detail return query', async ({
  page,
}) => {
  let changed = false;
  const offsets: number[] = [];
  await page.route(/\/api\/expenses\?/, (route) => {
    const params = new URL(route.request().url()).searchParams,
      offset = Number(params.get('offset'));
    offsets.push(offset);
    if (offset === 1) changed = true;
    const name = `${changed ? 'New' : 'Old'} ${offset}`;
    return route.fulfill({
      json: expensePage(
        changed ? '2' : '1',
        [row(offset ? OTHER : ID, 'expense', name)],
        offset === 0,
        offset + 1,
      ),
    });
  });
  await page.goto('/expenses?period=2026-Q3');
  await expect(page.locator('.quarter-totals strong')).toContainText('180,00');
  await page.locator('#expense-more').click();
  await expect(page.locator('#expense-results tbody tr')).toHaveCount(2);
  await expect(page.locator('#expense-results')).toContainText('New 0');
  expect(offsets).toEqual([0, 1, 0, 1]);
  await expect(page.locator('.quarter-totals strong')).toContainText('180,00');
  await page.locator('#expense-search').fill('Synthetic query');
  await expect(page).toHaveURL(/q=Synthetic\+query/);
  await expect(page.locator('.quarter-totals strong')).toContainText('180,00');
  await expect(page.locator('#expense-results tbody tr')).toHaveCount(1);
  await expect(page.locator('.expense-document-link').first()).toHaveAttribute(
    'href',
    /returnTo=.*Synthetic/,
  );
  await page.locator('[data-locale="en"]').click();
  await expect(page.locator('#expense-search')).toHaveValue('Synthetic query');
});
test('expense refresh retains expanded rows, defers during help, and disposes polling', async ({
  page,
}) => {
  await page.clock.install();
  let requests = 0;
  // Only a row with a reason or an action links to its explanation.
  const explained = (value: ReturnType<typeof row>) => ({
    ...value,
    ui_context: { ...value.ui_context, reasons: [{ code: 'document_classification_review' }] },
  });
  await page.route(/\/api\/expenses\?/, (route) => {
    requests++;
    const offset = Number(new URL(route.request().url()).searchParams.get('offset'));
    return route.fulfill({
      json: expensePage('1', [explained(row(offset ? OTHER : ID))], offset === 0, offset + 1),
    });
  });
  await page.goto('/expenses?period=2026-Q3');
  await page.locator('#expense-more').click();
  await expect(page.locator('#expense-results tbody tr')).toHaveCount(2);
  const initial = requests;
  await page.locator('#expense-results [data-status-help]').first().click();
  await page.clock.fastForward(60000);
  expect(requests).toBe(initial);
  await page.goBack();
  await expect(page.locator('#status-help-dialog')).not.toBeVisible();
  await page.clock.fastForward(60000);
  await expect.poll(() => requests).toBe(initial + 2);
  await expect(page.locator('#expense-results tbody tr')).toHaveCount(2);
  await page.locator('a[data-view="income"]').click();
  const before = requests;
  await page.clock.fastForward(60000);
  expect(requests).toBe(before);
});

test('a partial purchase total appears once and depreciation keeps its own total', async ({
  page,
}) => {
  const data = expensePage('partial', [row(), row(OTHER)]);
  await page.route('**/api/expenses?**', (route) =>
    route.fulfill({
      json: {
        ...data,
        rows: [row(), { ...row(OTHER), amount_eur: null }],
        summary: {
          purchase: {
            reviewed_total: { amount_eur: null, known_amount_minor: 9000, missing_amount_count: 1 },
          },
          amortization: data.summary.amortization,
        },
      },
    }),
  );
  await page.goto('/expenses?period=2026-Q3');
  await expect(page.locator('.quarter-totals strong')).toHaveText('90,00 €');
  await expect(page.locator('.quarter-partial')).toHaveText(/без суммы в EUR .*1/);
  const purchases = page.locator('[aria-labelledby="expenses-purchase"] header');
  await expect(purchases).toBeVisible();
  await expect(purchases).not.toContainText('за весь квартал');
  await expect(purchases).not.toContainText('Не хватает данных о сумме');
  await expect(page.locator('[aria-labelledby="expenses-amortization"] header')).toContainText(
    'за весь квартал: 0,00 €',
  );
});

test('quarter totals agree across registers and taxes, including a missing conversion', async ({
  page,
}) => {
  await page.route('**/api/bootstrap', async (route) => {
    const data = await (await route.fetch()).json();
    await route.fulfill({
      json: {
        ...data,
        periods: ['2026-Q3', '2026-Q2'].map((period_key) => ({ period_key, status: 'open' })),
      },
    });
  });
  const total = page.locator('.quarter-totals dd');
  await page.goto('/income?period=2026-Q3');
  await expect(total).toContainText('€');
  const income = await total.innerText();
  await page.locator('#transaction-search').fill('absent synthetic counterparty');
  await expect(page.locator('#transactions-table .empty-state')).toBeVisible();
  await expect(total).toHaveText(income);
  await page.locator('a[data-view="expenses"]').click();
  await expect(total).toContainText('без суммы в EUR');
  const expenses = await total.innerText();
  await page.locator('a[data-view="taxes"]').click();
  const values = page.locator('.quarter-breakdown dd');
  await expect(values).toHaveText([income, expenses, '—'], { useInnerText: true });
  await page.locator('#period-select').selectOption('2026-Q2');
  await expect(values).toHaveText(['0,00 €', '0,00 €', '0,00 €']);
});

test('quarter totals retry independently and reflow at phone width', async ({ page }) => {
  let failed = false;
  await page.route('**/api/quarter-totals?**', (route) => {
    if (!failed) {
      failed = true;
      return route.fulfill({ status: 503, json: { error: 'Unavailable' } });
    }
    return route.fulfill({
      json: {
        period: '2026-Q3',
        income: { known_amount_minor: 10000, missing_amount_count: 0 },
        expenses: { known_amount_minor: 12005, missing_amount_count: 0 },
        difference_minor: -2005,
      },
    });
  });
  await page.goto('/taxes?period=2026-Q3');
  await expect(page.locator('.tax-hero')).toBeVisible();
  await page.locator('.quarter-breakdown button').click();
  const summary = page.locator('.quarter-breakdown');
  await expect(summary.locator('dd')).toHaveText(['100,00 €', '120,05 €', '-20,05 €']);
  for (const [locale, label] of [
    ['ru', 'Разница до налогов'],
    ['en', 'Difference before tax'],
    ['es', 'Diferencia antes de impuestos'],
  ]) {
    await page.locator('[data-locale="' + locale + '"]').click();
    await expect(summary).toContainText(label);
    for (const width of [1280, 375]) {
      await page.setViewportSize({ width, height: 980 });
      const rows = await summary
        .locator('dt')
        .evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().top));
      expect(new Set(rows).size).toBe(width === 375 ? 3 : 1);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
        true,
      );
      await page.setViewportSize({ width: 1280, height: 980 });
    }
  }
});

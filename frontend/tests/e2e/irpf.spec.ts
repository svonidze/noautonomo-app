import { test, expect } from '@playwright/test';
import { register, calculation, shifted } from '../fixtures/irpf.ts';

test('income and taxes show both quarters for the same invoice and a separate FX line', async ({
  page,
}) => {
  await page.route('**/api/bootstrap', async (route) => {
    const data = await (await route.fetch()).json();
    await route.fulfill({
      json: {
        ...data,
        periods: ['2026-Q4', '2026-Q3'].map((period_key) => ({ period_key, status: 'open' })),
      },
    });
  });
  await page.route('**/api/quarter-totals?**', (route) => {
    const q = new URL(route.request().url()).searchParams.get('period');
    return route.fulfill({
      json:
        q === '2026-Q4'
          ? register
          : {
              ...register,
              period: q,
              irpf: { ...register.irpf, entries: [shifted], fx: [], income_minor: 148000 },
            },
    });
  });
  await page.route('**/api/transactions?**', (route) =>
    route.fulfill({
      json: route.request().url().includes('Q4')
        ? [
            {
              transaction_id: shifted.transaction_id,
              entry_type: 'income',
              transaction_date: shifted.register_date,
              period_key: register.period,
              lifecycle_status: 'posted',
              amount_eur: '1500.00',
              amount_original: '1500.00',
              currency: 'EUR',
              counterparty_name: shifted.counterparty,
              document_number: shifted.document_number,
              ui_context: { domain: 'transaction', state: 'posted', reasons: [] },
            },
          ]
        : [],
    }),
  );
  await page.route('**/api/taxes?**', (route) =>
    route.fulfill({
      json: {
        period: register.period,
        period_state: { phase: 'current' },
        obligations: [],
        irpf_calculation: calculation,
        tax_summary: {
          settlement_status: 'undetermined',
          estimated_payable_minor: 208220,
          unresolved_obligations: ['111'],
          forms: {
            '130': { estimated_payable_minor: 208220, settlement_status: 'undetermined' },
            '303': { estimated_payable_minor: 0, settlement_status: 'undetermined' },
          },
        },
        tax_forms: {
          modelo130: { display_state: 'preview', values: { '19': '2082.20' } },
          modelo303: { display_state: 'preview', values: { '71': '0.00' } },
        },
      },
    }),
  );
  await page.goto('/income?period=2026-Q4');
  const dates = page.locator('#transactions-table .income-dates');
  await expect(dates).toContainText('Работа за сентябрь 2026');
  await expect(dates).toContainText('Счет от 04 окт');
  await expect(dates).toContainText('28 дек');
  const cell = page.locator('#transactions-table .irpf-date');
  await expect(cell).toContainText('III квартал 2026');
  await expect(cell).toContainText('30 сент');
  await expect(cell).toContainText(/1\s?480,00/);
  await page.locator('#period-select').selectOption('2026-Q3');
  await expect(page.locator('.income-irpf-summary')).toContainText(
    'SYN-A7 из реестра за IV квартал',
  );
  await page.goto('/taxes?period=2026-Q4');
  const panel = page.locator('.irpf-breakdown');
  await expect(panel.locator('.irpf-moved')).toContainText('III квартал 2026');
  await expect(panel.locator('.irpf-transfer')).toContainText('IV квартал 2026');
  await expect(panel.locator('.irpf-transfer')).toContainText('III квартал 2026');
  const late = panel
    .locator('.irpf-line')
    .filter({ hasText: 'SYN-A7' })
    .filter({ has: page.locator('.income-dates') });
  await expect(late).toContainText('28 дек');
  await expect(late).toContainText('В другом квартале');
  const unknown = panel.locator('.irpf-line').filter({ has: page.locator('.income-date-unknown') });
  await expect(unknown).toContainText('Дата оплаты неизвестна');
  await expect(unknown).toContainText('Период работы не указан');
  await expect(unknown).toContainText('Дата признания не указана');
  await expect(unknown).toContainText('Счет от 03 ноя');
  await expect(unknown).toContainText('04 ноя');
  await expect(panel.locator('.irpf-comparison')).toHaveCount(0);
  await expect(panel.locator('.irpf-ledger-total')).toContainText(/13\s?040,00/);
  await expect(panel).toContainText('Курсовая прибыль');
  await expect(panel).toContainText('Курсовой убыток');
  await expect(panel).toContainText('10%');
  await expect(panel).toContainText(/3\s?000,00/);
  await expect(panel.locator('.irpf-math')).toContainText(/-1\s?500,00/);
  await expect(panel.locator('.irpf-math')).toContainText('+19,00');
  await expect(panel.locator('.irpf-math dd').last()).toHaveText(
    await page.locator('.tax-hero-copy > strong').innerText(),
  );
  for (const [language, label] of [
    ['ru', 'Как получилась сумма налога'],
    ['es', 'Cómo se calcula el impuesto'],
    ['en', 'How the tax is calculated'],
  ]) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.locator('[data-locale="' + language + '"]').click();
    await expect(panel.locator('h3')).toHaveText(label);
    for (const width of [1440, 375]) {
      await page.setViewportSize({ width, height: 900 });
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
      ).toBe(true);
    }
  }
});

test('filed totals stay separate from the current books and the tax result is unchanged', async ({
  page,
}) => {
  const period = '2026-Q3';
  const current = {
    ...register,
    period,
    irpf: {
      ...register.irpf!,
      entries: [],
      fx: [],
      income_minor: 1304000,
      ytd_expenses_minor: 562000,
    },
  };
  await page.route('**/api/quarter-totals?**', (route) => route.fulfill({ json: current }));
  await page.route('**/api/taxes?**', (route) =>
    route.fulfill({
      json: {
        period,
        period_state: { phase: 'past' },
        obligations: [],
        irpf_calculation: { ...calculation, source: 'filed', allowance_minor: null },
        tax_summary: {
          settlement_status: 'undetermined',
          filed_payable_minor: 208220,
          forms: { '130': { payable_minor: 208220 } },
        },
      },
    }),
  );
  await page.goto('/taxes?period=' + period);
  const comparison = page.locator('.irpf-comparison');
  await expect(comparison).toContainText('Подано');
  await expect(comparison).toContainText('В учете');
  await expect(comparison).toContainText('+10,00');
  await expect(comparison).toContainText('-10,00');
  await expect(comparison).not.toContainText('Доход с начала года');
  await expect(page.locator('.tax-hero-copy > strong')).toContainText(/2\s?082,20/);
  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
  ).toBe(true);
});

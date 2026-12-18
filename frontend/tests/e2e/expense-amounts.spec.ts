import { expect, test } from '@playwright/test';

test('original amounts, EUR conversion with clickable FX details, and manual review stay readable in both locales and at mobile width', async ({
  page,
}) => {
  const rows = [
    {
      transaction_id: 'synthetic-converted',
      amount_original: '99.00',
      original_currency: 'USD',
      amount_eur: '86.39',
      fx_rate: {
        fx_rate_id: 'fx-e2e-1',
        rate: '0.87262626',
        base_currency: 'USD',
        quote_currency: 'EUR',
        rate_date: '2026-04-11',
        rate_source: 'ecb',
        source_reference: 'https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A',
        provenance_kind: 'official',
        raw_observation: '2026-04-11,USD,1.145966',
        raw_observation_hash: 'a'.repeat(64),
      },
    },
    { transaction_id: 'synthetic-foreign', amount_original: '43.25', amount_eur: null },
    { transaction_id: 'synthetic-missing', amount_original: null, amount_eur: null },
    { transaction_id: 'synthetic-zero', amount_original: '0.00', amount_eur: null },
  ].map((row) => ({
    entry_type: 'expense',
    lifecycle_status: 'needs_review',
    expense_kind: 'purchase',
    transaction_date: '2026-04-11',
    period_key: '2026-Q2',
    currency: 'USD',
    description: 'Synthetic service',
    document_number: row.transaction_id,
    ui_context: {
      domain: 'transaction',
      state: 'needs_review',
      reasons: [{ code: 'document_classification_review' }],
    },
    ...row,
  }));
  const totals = { count: 0, amount_eur: '0.00', missing_amount_count: 0 };
  const summary = {
    posted: totals,
    approved: totals,
    future_approved: totals,
    reviewed_total: totals,
  };
  await page.route('**/api/expenses?*', (route) =>
    route.fulfill({
      json: {
        rows,
        as_of: '2026-04-20',
        view_revision: 'synthetic-amounts',
        has_more: false,
        next_offset: rows.length,
        matching_count: rows.length,
        matching_counts: { purchase: rows.length, amortization: 0 },
        period_counts: { purchase: rows.length, amortization: 0 },
        summary: { purchase: summary, amortization: summary },
      },
    }),
  );
  await page.goto('/expenses?period=2026-Q2');
  for (const locale of ['ru', 'en'] as const) {
    await page.setViewportSize({ width: 1280, height: 1100 });
    await page.locator(`[data-locale="${locale}"]`).click();
    for (const width of [1280, 375]) {
      await page.setViewportSize({ width, height: 1100 });
      const converted = page.locator('[data-transaction-id="synthetic-converted"]');
      const foreign = page.locator('[data-transaction-id="synthetic-foreign"]');
      const missing = page.locator('[data-transaction-id="synthetic-missing"]');
      const zero = page.locator('[data-transaction-id="synthetic-zero"]');
      await expect(converted.locator('td.amount').nth(0)).toHaveText(
        locale === 'ru' ? '99,00 USD' : '99.00 USD',
      );
      await expect(converted.locator('td.amount').nth(1)).toContainText(
        locale === 'ru' ? '86,39' : '86.39',
      );
      const rateButton = converted.locator('.fx-rate-button');
      await expect(rateButton).toHaveText(
        locale === 'ru' ? '1 USD = 0,8726 EUR' : '1 USD = 0.8726 EUR',
      );
      await rateButton.click();
      const fxDialog = page.locator('[data-fx-details-dialog]');
      await expect(fxDialog).toBeVisible();
      await expect(fxDialog).toContainText(
        locale === 'ru' ? '1 USD = 0,87262626 EUR' : '1 USD = 0.87262626 EUR',
      );
      await expect(fxDialog).toContainText(
        locale === 'ru' ? '1 EUR ≈ 1,1460 USD' : '1 EUR ≈ 1.1460 USD',
      );
      await page.keyboard.press('Escape');
      await expect(fxDialog).toHaveCount(0);
      await expect(rateButton).toBeFocused();

      await expect(foreign).toContainText(locale === 'ru' ? '43,25 USD' : '43.25 USD');
      await expect(foreign).toContainText(
        locale === 'ru' ? 'Курс в EUR не подтверждён' : 'EUR exchange rate is not confirmed',
      );
      await expect(foreign).toContainText(
        locale === 'ru' ? 'Подтвердите данные счета' : 'Confirm invoice details',
      );
      await expect(missing).toContainText(
        locale === 'ru' ? 'Не хватает данных о сумме' : 'Amount information is missing',
      );
      await expect(zero).toContainText(locale === 'ru' ? '0,00 USD' : '0.00 USD');
      for (const row of [converted, foreign, missing, zero])
        await expect(row.locator('.status-context [data-status-help]')).toHaveText(
          locale === 'ru' ? 'Почему' : 'Why',
        );
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
        true,
      );
      await page.screenshot({
        path: test.info().outputPath(`expense-table-${locale}-${width}.png`),
        fullPage: true,
      });
    }
  }
});

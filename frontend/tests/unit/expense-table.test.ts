import { createApp, nextTick } from 'vue';
import { afterEach, expect, test } from 'vitest';
import ExpenseTable from '../../src/features/transactions/ExpenseTable.vue';
import type { ExpenseKind, TransactionRow } from '../../src/features/transactions/model.ts';
import { setLocale, t } from '../../src/core/i18n.ts';
import { disposeHelp } from '../../src/vue/help.ts';

const cleanups: (() => void)[] = [];
afterEach(() => {
  cleanups.splice(0).forEach((cleanup) => cleanup());
  disposeHelp();
  setLocale('ru');
});
function mount(overrides: Partial<TransactionRow>, kind: ExpenseKind = 'purchase') {
  const row: TransactionRow = {
    transaction_id: 'synthetic-expense',
    entry_type: 'expense',
    lifecycle_status: 'needs_review',
    transaction_date: '2025-05-12',
    period_key: '2025-Q2',
    currency: 'USD',
    amount_original: '43.25',
    amount_eur: null,
    ui_context: {
      domain: 'transaction',
      state: 'needs_review',
      reasons: [{ code: 'document_classification_review' }],
    },
    ...overrides,
  };
  const root = document.createElement('div');
  document.body.append(root);
  const app = createApp(ExpenseTable, {
    rows: [row],
    kind,
    period: row.period_key,
    returnUrl: '/expenses',
    navigate() {},
  });
  app.mount(root);
  cleanups.push(() => {
    app.unmount();
    root.remove();
  });
  return Array.from(root.querySelectorAll('tbody td'));
}

test('an unfinished expense with a server review action links directly to the draft', () => {
  const id = '11111111-1111-4111-8111-111111111111';
  const cells = mount({
    transaction_id: id,
    lifecycle_status: 'needs_review',
    ui_context: {
      domain: 'transaction',
      state: 'needs_review',
      actions: [{ kind: 'review', transaction_id: id, period: '2025-Q2' }],
    },
  });
  expect(cells[2]!.querySelector('a')?.getAttribute('href')).toContain(
    `/review/${id}?period=2025-Q2`,
  );
  expect(cells[2]!.querySelector('[data-status-help]')).toBeNull();
});

test.each(['en', 'ru'] as const)(
  'original amounts, EUR amounts and FX uncertainty stay distinct in %s',
  async (locale) => {
    setLocale(locale);
    const foreignCells = mount({});
    expect(foreignCells[3]!.textContent?.trim()).toBe(locale === 'en' ? '43.25 USD' : '43,25 USD');
    expect(foreignCells[4]!.querySelector('strong')!.textContent).toBe('—');
    expect(foreignCells[4]!.textContent).toContain(t('expense.fxUnconfirmed', {}, locale));
    expect(foreignCells[4]!.textContent).not.toContain(t('expense.missing', {}, locale));
    expect(document.querySelector('.status-context small')!.textContent).toContain(
      t('help.reasons.document_classification_review.title', {}, locale),
    );
    const missingCells = mount({ amount_original: null });
    expect(missingCells[3]!.textContent?.trim()).toBe('—');
    expect(missingCells[4]!.querySelector('strong')!.textContent).toBe('—');
    expect(missingCells[4]!.textContent).toContain(t('expense.missing', {}, locale));
    expect(missingCells[4]!.textContent).not.toContain(t('expense.fxUnconfirmed', {}, locale));
    const zeroCells = mount({ amount_original: 0 });
    expect(zeroCells[3]!.textContent?.trim()).toBe(locale === 'en' ? '0.00 USD' : '0,00 USD');
    expect(zeroCells[4]!.textContent).toContain(t('expense.fxUnconfirmed', {}, locale));
    expect(zeroCells[4]!.textContent).not.toContain(t('expense.missing', {}, locale));
    const confirmedCells = mount({
      amount_eur: 0,
      fx_rate: {
        rate: '0.87262626',
        base_currency: 'USD',
        quote_currency: 'EUR',
        rate_date: '2025-05-12',
        rate_source: 'ecb',
      },
    });
    expect(confirmedCells[3]!.textContent?.trim()).toBe(
      locale === 'en' ? '43.25 USD' : '43,25 USD',
    );
    expect(confirmedCells[4]!.querySelector('strong')!.textContent).toMatch(/0[.,]00/);
    expect(confirmedCells[4]!.querySelector('strong')!.textContent).toContain('€');
    expect(confirmedCells[4]!.querySelector('.fx-rate-button')!.textContent?.trim()).toBe(
      locale === 'en' ? '1 USD = 0.8726 EUR' : '1 USD = 0,8726 EUR',
    );
    expect(confirmedCells[4]!.textContent).not.toContain(t('expense.fxUnconfirmed', {}, locale));
    const domesticCells = mount({ currency: 'EUR', amount_original: '0.00' });
    expect(domesticCells[3]!.textContent).toContain('€');
    expect(domesticCells[4]!.querySelector('strong')!.textContent).toContain('€');
    expect(domesticCells[4]!.querySelector('small')).toBeNull();
    expect(domesticCells[4]!.querySelector('.fx-rate-button')).toBeNull();
    const amortizationCells = mount({ deductible_irpf_eur: null }, 'amortization');
    expect(amortizationCells).toHaveLength(4);
    expect(amortizationCells[3]!.querySelector('strong')!.textContent).toBe('—');
    expect(amortizationCells[3]!.textContent).toContain(t('expense.missing', {}, locale));
    expect(amortizationCells[3]!.textContent).not.toContain('USD');

    setLocale(locale === 'en' ? 'ru' : 'en');
    await nextTick();
    expect(foreignCells[3]!.textContent?.trim()).toBe(locale === 'en' ? '43,25 USD' : '43.25 USD');
  },
);

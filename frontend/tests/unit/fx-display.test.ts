import { createApp, nextTick, type Component } from 'vue';
import { afterEach, expect, test } from 'vitest';
import FxRateTrigger from '../../src/components/FxRateTrigger.vue';
import IncomeTable from '../../src/features/transactions/IncomeTable.vue';
import RecentTransactions from '../../src/features/overview/RecentTransactions.vue';
import ContactOperations from '../../src/features/contacts/ContactOperations.vue';
import ReviewQueue from '../../src/features/posting/ReviewQueue.vue';
import PostingRows from '../../src/features/posting/PostingRows.vue';
import ReviewDocuments from '../../src/features/posting/ReviewDocuments.vue';
import {
  computeInverseRate,
  formatFxRateExact,
  formatFxRateShort,
  formatOriginalMoney,
  fxProvenanceLabel,
  fxSourceLabel,
  isSafeHttpUrl,
  type FxRateDetail,
} from '../../src/core/fx.ts';
import { setLocale } from '../../src/core/i18n.ts';
import { disposeHelp } from '../../src/vue/help.ts';

const cleanups: (() => void)[] = [];
afterEach(() => {
  cleanups.splice(0).forEach((cleanup) => cleanup());
  disposeHelp();
  setLocale('ru');
});

function mountComponent(component: Component, props: Record<string, unknown>) {
  const root = document.createElement('div');
  document.body.append(root);
  const app = createApp(component, props);
  app.mount(root);
  cleanups.push(() => {
    app.unmount();
    root.remove();
  });
  return root;
}

const ECB_FX: FxRateDetail = {
  fx_rate_id: 'fx-synthetic-1',
  rate: '0.87262626',
  base_currency: 'USD',
  quote_currency: 'EUR',
  rate_date: '2026-08-10',
  rate_source: 'ecb',
  source_reference: 'https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A',
  provenance_kind: 'official',
  raw_observation: '2026-08-10,USD,1.145966',
  raw_observation_hash: 'a'.repeat(64),
  verified_at: '2026-08-11T08:00:00Z',
  rule_version_id: 'rule-v1',
};

const SETTLEMENT_FX: FxRateDetail = {
  fx_rate_id: 'fx-synthetic-2',
  rate: '1.185',
  base_currency: 'GBP',
  quote_currency: 'EUR',
  rate_date: '2026-08-12',
  rate_source: 'actual_settlement',
  source_reference: 'Bank statement #SYN-42',
  provenance_kind: 'documented_settlement',
};

test('FX formatting helpers format short, exact, inverse rates and validate URLs safely', () => {
  expect(formatOriginalMoney('99.00', 'USD', 'ru')).toBe('99,00 USD');
  expect(formatOriginalMoney('99.00', 'USD', 'en')).toBe('99.00 USD');
  expect(formatOriginalMoney('121.00', 'EUR', 'ru')).toContain('121,00');
  expect(formatOriginalMoney('121.00', 'EUR', 'ru')).toContain('€');
  expect(formatFxRateShort(ECB_FX, 'ru')).toBe('1 USD = 0,8726 EUR');
  expect(formatFxRateShort(ECB_FX, 'en')).toBe('1 USD = 0.8726 EUR');
  expect(formatFxRateExact(ECB_FX, 'ru')).toBe('1 USD = 0,87262626 EUR');
  expect(computeInverseRate(ECB_FX.rate, 'en')).toBe('1.1460');
  expect(fxSourceLabel('ecb', 'ru')).toBe('Справочный курс ECB / Banco de España');
  expect(fxSourceLabel('actual_settlement', 'en')).toBe('Actual bank settlement rate');
  expect(fxProvenanceLabel('documented_settlement', 'es')).toBe('Liquidación bancaria documentada');
  expect(isSafeHttpUrl('https://data-api.ecb.europa.eu/test')).toBe(true);
  expect(isSafeHttpUrl('javascript:alert(1)')).toBe(false);
  expect(isSafeHttpUrl('Bank statement #SYN-42')).toBe(false);
});

test('FxRateTrigger opens native dialog with full rate provenance, updates on locale switch, and closes cleanly', async () => {
  setLocale('ru');
  const root = mountComponent(FxRateTrigger, {
    fx: ECB_FX,
    originalAmount: '99.00',
    originalCurrency: 'USD',
    eurAmount: '86.39',
  });
  const trigger = root.querySelector<HTMLButtonElement>('.fx-rate-button')!;
  expect(trigger.textContent?.trim()).toBe('1 USD = 0,8726 EUR');
  expect(document.querySelector('[data-fx-details-dialog]')).toBeNull();

  trigger.click();
  await nextTick();
  const dialog = document.querySelector<HTMLDialogElement>('[data-fx-details-dialog]')!;
  expect(dialog).not.toBeNull();
  expect(dialog.textContent).toContain('99,00 USD →');
  expect(dialog.textContent).toContain('86,39');
  expect(dialog.textContent).toContain('1 USD = 0,87262626 EUR');
  expect(dialog.textContent).toContain('1 EUR ≈ 1,1460 USD');
  expect(dialog.textContent).toContain('Справочный курс ECB / Banco de España');
  expect(dialog.textContent).toContain('Официальный справочный курс');
  const link = dialog.querySelector<HTMLAnchorElement>('a[target="_blank"]')!;
  expect(link.href).toBe(ECB_FX.source_reference);
  expect(link.rel).toBe('noreferrer');
  expect(dialog.querySelector('details.fx-technical-details')?.textContent).toContain(
    ECB_FX.raw_observation!,
  );

  setLocale('en');
  await nextTick();
  expect(dialog.textContent).toContain('Exchange rate details');
  expect(dialog.textContent).toContain('1 USD = 0.87262626 EUR');
  expect(trigger.textContent?.trim()).toBe('1 USD = 0.8726 EUR');

  dialog.querySelector<HTMLButtonElement>('.dialog-header button')!.click();
  await nextTick();
  expect(document.querySelector('[data-fx-details-dialog]')).toBeNull();
});

test('FxRateTrigger renders non-URL source references as plain text without anchor links', async () => {
  setLocale('en');
  const root = mountComponent(FxRateTrigger, {
    fx: SETTLEMENT_FX,
    originalAmount: '100.00',
    originalCurrency: 'GBP',
    eurAmount: '118.50',
  });
  root.querySelector<HTMLButtonElement>('.fx-rate-button')!.click();
  await nextTick();
  const dialog = document.querySelector<HTMLDialogElement>('[data-fx-details-dialog]')!;
  expect(dialog.textContent).toContain('Bank statement #SYN-42');
  expect(dialog.querySelector('a')).toBeNull();
});

test('all transaction tables render separate original-currency and EUR columns with clickable FX rate', () => {
  setLocale('ru');
  const txRow = {
    transaction_id: 'tx-usd-1',
    entry_type: 'income',
    lifecycle_status: 'posted',
    transaction_date: '2026-08-10',
    period_key: '2026-Q3',
    counterparty_name: 'Synthetic Client',
    description: 'Consulting',
    amount_original: '99.00',
    original_currency: 'USD',
    currency: 'USD',
    amount_eur: '86.39',
    fx_rate: ECB_FX,
    deductible_irpf_minor: 8639,
    deductible_vat_minor: 0,
    ui_context: { domain: 'transaction', state: 'posted', reasons: [] },
  };

  const income = mountComponent(IncomeTable, {
    rows: [txRow],
    target: null,
    query: '',
    copy() {},
  });
  expect(Array.from(income.querySelectorAll('th')).map((th) => th.textContent?.trim())).toContain(
    'В валюте оригинала',
  );
  expect(Array.from(income.querySelectorAll('th')).map((th) => th.textContent?.trim())).toContain(
    'Сумма в EUR',
  );
  const incomeAmountCells = income.querySelectorAll('tbody td.amount');
  expect(incomeAmountCells[0]!.textContent?.trim()).toBe('99,00 USD');
  expect(incomeAmountCells[1]!.textContent).toContain('86,39');
  expect(incomeAmountCells[1]!.querySelector('.fx-rate-button')!.textContent?.trim()).toBe(
    '1 USD = 0,8726 EUR',
  );

  const recent = mountComponent(RecentTransactions, {
    rows: [txRow],
    period: '2026-Q3',
    target: null,
    navigate() {},
    copy() {},
  });
  const recentAmountCells = recent.querySelectorAll('tbody td.amount');
  expect(recentAmountCells[0]!.textContent?.trim()).toBe('99,00 USD');
  expect(recentAmountCells[1]!.querySelector('.fx-rate-button')!.textContent?.trim()).toBe(
    '1 USD = 0,8726 EUR',
  );

  const contactOps = mountComponent(ContactOperations, {
    rows: [txRow],
    contactId: 'c-1',
    period: '2026-Q3',
    navigate() {},
  });
  const contactAmountCells = contactOps.querySelectorAll('tbody td.amount');
  expect(contactAmountCells[0]!.textContent?.trim()).toBe('99,00 USD');
  expect(contactAmountCells[1]!.querySelector('.fx-rate-button')!.textContent?.trim()).toBe(
    '1 USD = 0,8726 EUR',
  );

  const queue = mountComponent(ReviewQueue, {
    rows: [txRow],
    asOf: '2026-08-20',
    documents: 'allReviewed',
    context: {
      period: '2026-Q3',
      tab: 'queue',
      services: { request: async () => ({}), navigate() {} },
      settled() {},
      selectTab() {},
      refreshCalculation: async () => ({}),
      notify() {},
    },
  });
  const queueAmountCells = queue.querySelectorAll('tbody td.amount');
  expect(queueAmountCells[0]!.textContent?.trim()).toBe('99,00 USD');
  expect(queueAmountCells[1]!.querySelector('.fx-rate-button')!.textContent?.trim()).toBe(
    '1 USD = 0,8726 EUR',
  );

  const posting = mountComponent(PostingRows, {
    title: 'Готово',
    rows: [
      {
        reviewId: 'transaction:tx-usd-1',
        transactionId: 'tx-usd-1',
        expectedRowVersion: 1,
        transactionDate: '2026-08-10',
        entryType: 'expense',
        description: 'Synthetic Cloud',
        amountEur: '86.39',
        amountOriginal: '99.00',
        originalCurrency: 'USD',
        fxRate: ECB_FX,
        rowStatus: 'ready',
        previewBucket: 'ready',
        postingDeferredUntil: null,
        structuredReasons: [],
        documentId: null,
        message: '',
        reasons: [],
        cleanupApplied: false,
        cleanupBlocked: false,
        readyToPost: true,
      },
    ],
  });
  const postingAmountCells = posting.querySelectorAll('tbody td.amount');
  expect(postingAmountCells[0]!.textContent?.trim()).toBe('99,00 USD');
  expect(postingAmountCells[1]!.querySelector('.fx-rate-button')!.textContent?.trim()).toBe(
    '1 USD = 0,8726 EUR',
  );

  const docs = mountComponent(ReviewDocuments, {
    documents: [
      {
        document_id: 'doc-usd-1',
        issued_on: '2026-08-10',
        counterparty_name: 'Synthetic Cloud',
        document_number: 'SYN-USD-1',
        document_type: 'expense_invoice',
        lifecycle_status: 'received',
        currency: 'USD',
        total_original: '99.00',
        total_eur: null,
        source_available: false,
        ui_context: { domain: 'document', state: 'received', reasons: [] },
      },
    ],
    issues: [],
  });
  expect(docs.querySelector('tbody td.amount')!.textContent?.trim()).toBe('99,00 USD');
});

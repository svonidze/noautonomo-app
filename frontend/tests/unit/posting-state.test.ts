import { test, expect } from 'vitest';
import { item, preview, result, postItems } from '../../src/features/posting/normalize.ts';
import {
  postingState,
  markStale,
  clearRefresh,
  refreshToken,
} from '../../src/features/posting/state.ts';
import reference from '../fixtures/posting-expected.json' with { type: 'json' };
test('posting aliases, zero amounts and partial identities retain reviewed normalization', () => {
  for (const row of reference.items) expect(item(row.raw)).toEqual(row.expected);
  for (const row of reference.previews) expect(preview(row.raw, '2026-Q3')).toEqual(row.expected);
  const ready = reference.items.map((row) => item(row.raw));
  for (const row of reference.results) expect(result(row.raw, ready)).toEqual(row.expected);
  expect(postItems(ready)).toEqual(reference.postItems);
});
test('an earlier calculation cannot clear a newer or different-period stale marker', () => {
  postingState.stale.clear();
  const first = markStale('2026-Q2'),
    second = markStale('2026-Q2', 'Synthetic later write');
  markStale('2026-Q3');
  clearRefresh('2026-Q2', first);
  expect(refreshToken('2026-Q2')).toBe(second);
  clearRefresh('2026-Q3', second);
  expect(refreshToken('2026-Q3')).toBeDefined();
  clearRefresh('2026-Q2', second);
  expect(refreshToken('2026-Q2')).toBeUndefined();
  postingState.stale.clear();
});

test('stale refresh markers keep a re-translatable descriptor', async () => {
  const { messageText } = await import('../../src/core/i18n.ts');
  postingState.stale.clear();
  const marker = markStale('2026-Q2', { key: 'review.postInterrupted' });
  expect(messageText(marker.error, 'ru')).not.toBe(messageText(marker.error, 'en'));
  expect(messageText(markStale('2026-Q3', 'Synthetic raw text').error, 'en')).toBe(
    'Synthetic raw text',
  );
  postingState.stale.clear();
});

test('a preview item without a EUR amount stays empty, never zero; a known zero stays zero', () => {
  // The server's shape for a foreign-currency row without a rate (posting.py).
  const missing = {
    transaction_id: 'synthetic-usd',
    amount_eur: null,
    effective_amount_eur_minor: null,
    effective_amount_eur_formula: 'missing_foreign_exchange',
  };
  expect(item(missing).amountEur).toBe('');
  expect(item({ result: missing }).amountEur).toBe('');
  expect(
    item({ transaction_id: 'synthetic-zero', amount_eur: '0.00', effective_amount_eur_minor: 0 })
      .amountEur,
  ).toBe('0.00');
  expect(item({ transaction_id: 'synthetic-minor', effective_amount_eur_minor: 0 }).amountEur).toBe(
    '0',
  );
  const converted = item({
    transaction_id: 'synthetic-usd-fx',
    amount_original: '99.00',
    original_currency: 'usd',
    amount_eur: '86.39',
    fx_rate: {
      rate: '0.87262626',
      base_currency: 'USD',
      quote_currency: 'EUR',
      rate_date: '2026-08-10',
      rate_source: 'ecb',
    },
  });
  expect(converted.amountOriginal).toBe('99.00');
  expect(converted.originalCurrency).toBe('USD');
  expect(converted.fxRate?.rate).toBe('0.87262626');
});

test('a quarter without a row yet reads as open with nothing to post; a closed one stays closed', () => {
  // The server answers for a quarter a fresh ledger has not recorded into with status "missing".
  const empty = {
    period: '2026-Q4',
    period_status: 'missing',
    ready: [],
    deferred: [],
    blocked: [],
  };
  expect(preview(empty, '2026-Q4')).toMatchObject({
    period: '2026-Q4',
    periodStatus: 'open',
    ready: [],
    deferred: [],
    blocked: [],
  });
  expect(preview({ ...empty, period_status: 'closed' }, '2026-Q4').periodStatus).toBe('closed');
});

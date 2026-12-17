import { createApp, h, nextTick, reactive } from 'vue';
import { expect, onTestFinished, test, vi } from 'vitest';
import { eur } from '../../src/core/format.ts';
import { getLocale } from '../../src/core/i18n.ts';
import QuarterTotals from '../../src/features/transactions/QuarterTotals.vue';

const amount = (known_amount_minor: number) => ({ known_amount_minor, missing_amount_count: 0 });
const result = (period: string, income: number) => ({
  period,
  income: amount(income),
  expenses: amount(2000),
  difference_minor: income - 2000,
});

function mount(request: (url: string) => Promise<unknown>, view: 'income' | 'expense' | 'taxes') {
  const props = reactive({ view, period: '2026-Q3', purchase: amount(2000) });
  const root = document.createElement('div');
  const app = createApp({ render: () => h(QuarterTotals, { ...props, request }) });
  app.mount(root);
  onTestFinished(() => app.unmount());
  return {
    props,
    root,
    amounts: () => Array.from(root.querySelectorAll('dd strong'), (el) => el.textContent),
  };
}

test('a late quarter response cannot replace the selected quarter', async () => {
  let release!: (value: unknown) => void;
  const old = new Promise((resolve) => {
    release = resolve;
  });
  const request = vi.fn(async (url: string) =>
    url.endsWith('2026-Q3') ? old : result('2026-Q4', 10000),
  );
  const { props, amounts } = mount(request, 'taxes');
  props.period = '2026-Q4';
  const expected = [100, 20, 80].map((n) => eur(n, getLocale()));
  await vi.waitFor(() => expect(amounts()).toEqual(expected));
  expect(request).toHaveBeenLastCalledWith('/api/quarter-totals?period=2026-Q4');
  release(result('2026-Q3', 7000));
  await request.mock.results[0].value;
  await nextTick();
  expect(amounts()).toEqual(expected);
});

test('switching from expenses to income clears the purchase amount and retries the failed read', async () => {
  const request = vi
    .fn()
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce(result('2026-Q3', 5000));
  const { props, root, amounts } = mount(request, 'expense');
  expect(amounts()).toEqual([eur(20, getLocale())]);
  expect(request).not.toHaveBeenCalled();
  props.view = 'income';
  await vi.waitFor(() => expect(root.querySelector('[role="alert"]')).not.toBeNull());
  expect(amounts()).toEqual([]);
  root.querySelector('button')!.click();
  await vi.waitFor(() => expect(amounts()).toEqual([eur(50, getLocale())]));
  expect(root.querySelector('[role="alert"]')).toBeNull();
  expect(request.mock.calls).toEqual([
    ['/api/quarter-totals?period=2026-Q3'],
    ['/api/quarter-totals?period=2026-Q3'],
  ]);
});

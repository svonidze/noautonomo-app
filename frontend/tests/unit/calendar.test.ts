import { expect, test } from 'vitest';
import {
  range,
  addMonths,
  monthGrid,
  valid,
  net,
  type CalendarEvent,
} from '../../src/features/calendar/model.ts';
import { parseRoute, routeUrl } from '../../src/shell/routes.ts';

test('calendar route owns its dates, independently of accounting periods', () => {
  expect(parseRoute('/calendar')).toEqual({ view: 'calendar' });
  expect(routeUrl('calendar', '2026-Q4')).toBe('/calendar');
  expect(range('2027-01-01', 'week')).toEqual({ from: '2026-12-28', to: '2027-01-04' });
  expect(range('2027-12-31', 'quarter')).toEqual({ from: '2027-10-01', to: '2028-01-01' });
  expect(range('2027-03-28', 'day')).toEqual({ from: '2027-03-28', to: '2027-03-29' });
  expect(addMonths('2028-01-31', 1)).toBe('2028-02-29');
  expect(monthGrid('2027-02-01')).toHaveLength(28);
  expect(monthGrid('2027-05-01')).toHaveLength(42);
  expect(valid('2027-02-29')).toBe(false);
});
test('daily net ignores planned and unknown amounts and preserves a real zero', () => {
  const e: CalendarEvent = {
    date: '2027-01-01',
    id: 'example',
    category: 'income',
    kind: 'received',
    status: 'done',
    amount_minor: 1100,
    flow: 'in',
  };
  expect(net([e, { ...e, flow: 'out' }, { ...e, flow: 'due' }, { ...e, eur_minor: null }])).toEqual(
    { value: 0, present: true, missing: true },
  );
});

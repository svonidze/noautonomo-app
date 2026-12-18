import { localeTag } from '../../core/i18n.ts';
export const modes = ['quarter', 'month', 'week', 'day', 'list'] as const;
export type Mode = (typeof modes)[number];
export const categories = [
  'income',
  'expense',
  'tax',
  'reta',
  'cases',
  'expected',
  'documents',
] as const;
export const filters = ['all', 'upcoming', 'completed', 'attention', 'unpaidDocs'] as const;
export interface CalendarEvent {
  id: string;
  date: string | null;
  category: (typeof categories)[number];
  kind: string;
  status: string;
  amount_minor: number | null;
  eur_minor?: number | null;
  currency?: string;
  flow: 'in' | 'out' | 'due' | null;
  attention?: boolean;
  title?: string;
  number?: string;
  description?: string;
  form?: string;
  period?: string;
  document?: string;
  content?: string;
  transaction?: string;
  entry?: string;
  case?: string;
  recorded?: boolean;
  estimate?: boolean;
  overpaid?: number;
  official?: string;
  source?: string;
  checked?: string;
  applicability?: string;
}
export interface CalendarData {
  today: string;
  events: CalendarEvent[];
  upcoming: CalendarEvent[];
  attention: CalendarEvent[];
  missing_years: number[];
  totals: {
    in_minor: number;
    out_minor: number;
    net_minor: number;
    due_minor: number;
    unknown_due: number;
    missing_fx: number;
  };
}
export function localToday() {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid' }).format(new Date());
}
export const asDate = (date: string) => new Date(date + 'T00:00:00Z');
const iso = (date: Date) => date.toISOString().slice(0, 10);
export function valid(day: string | null): day is string {
  return (
    !!day &&
    /^20\d\d-\d\d-\d\d$/.test(day) &&
    Number.isFinite(+asDate(day)) &&
    iso(asDate(day)) === day
  );
}
export function shift(day: string, days: number) {
  const stamp = asDate(day);
  stamp.setUTCDate(stamp.getUTCDate() + days);
  return iso(stamp);
}
export function addMonths(day: string, months: number) {
  const stamp = asDate(day);
  const original = stamp.getUTCDate();
  stamp.setUTCMonth(stamp.getUTCMonth() + months + 1, 0);
  stamp.setUTCDate(Math.min(original, stamp.getUTCDate()));
  return iso(stamp);
}
export function range(date: string, mode: Mode) {
  if (mode === 'day') return { from: date, to: shift(date, 1) };
  if (mode === 'week') {
    const from = shift(date, -((asDate(date).getUTCDay() + 6) % 7));
    return { from, to: shift(from, 7) };
  }
  const first = date.slice(0, 7) + '-01';
  const from = mode === 'quarter' ? addMonths(first, -(asDate(first).getUTCMonth() % 3)) : first;
  return { from, to: addMonths(from, mode === 'quarter' ? 3 : 1) };
}
export function monthGrid(first: string) {
  const start = range(first, 'week').from;
  const count = (+asDate(addMonths(first, 1)) - +asDate(start)) / 86400000;
  return Array.from({ length: Math.ceil(count / 7) * 7 }, (_, i) => shift(start, i));
}
export function finished(event: CalendarEvent) {
  return ['done', 'zero', 'overpaid'].includes(event.status);
}
export const eventLegend = {
  positive: 'category.income',
  negative: 'category.expense',
  tax: 'category.tax',
  warning: 'legend.payments',
  neutral: 'legend.documents',
} as const;

export function tone(event: CalendarEvent): keyof typeof eventLegend {
  if (event.flow === 'in') return 'positive';
  if (event.flow === 'out') return 'negative';
  if (event.flow === 'due' || event.kind === 'funds') return 'warning';
  return event.category === 'tax' ? 'tax' : 'neutral';
}
export function net(events: CalendarEvent[]) {
  let value = 0,
    missing = false,
    present = false;
  for (const event of events) {
    if (event.flow !== 'in' && event.flow !== 'out') continue;
    const amount = event.eur_minor === undefined ? event.amount_minor : event.eur_minor;
    if (amount === null) missing = true;
    else {
      value += (event.flow === 'in' ? 1 : -1) * amount;
      present = true;
    }
  }
  return { value, present, missing };
}
export function link(event: CalendarEvent) {
  if (event.case) return '/government-cases?case=' + encodeURIComponent(event.case);
  if (event.entry?.startsWith('expense') && event.transaction)
    return '/expenses/' + encodeURIComponent(event.transaction);
  if (event.entry?.startsWith('income') && event.period)
    return (
      '/income?' +
      new URLSearchParams({ period: event.period, q: event.number || event.title || '' })
    );
  if (event.form && event.recorded !== false && event.period?.includes('-Q'))
    return '/taxes?period=' + encodeURIComponent(event.period);
  return '';
}

export function eventMoney(event: CalendarEvent, locale: string) {
  if (event.amount_minor == null) return '';
  const currency = event.currency || 'EUR';
  if (!/^[A-Z]{3}$/.test(currency)) return String(event.amount_minor / 100) + ' ' + currency;
  return new Intl.NumberFormat(localeTag(locale), { style: 'currency', currency }).format(
    event.amount_minor / 100,
  );
}

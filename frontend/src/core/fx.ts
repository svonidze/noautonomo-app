import { eur } from './format.ts';
import { formatMessage, localeTag, messageIds, type Locale } from './i18n.ts';

export type MoneyInput = number | string | null | undefined;

export interface FxRateDetail {
  fx_rate_id?: string | null;
  rate: string;
  base_currency: string;
  quote_currency: string;
  rate_date?: string | null;
  rate_source?: string | null;
  source_reference?: string | null;
  provenance_kind?: string | null;
  raw_observation?: string | null;
  raw_observation_hash?: string | null;
  verified_at?: string | null;
  rule_version_id?: string | null;
}

export function hasMoneyValue(value: unknown): value is number | string {
  return value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value));
}

export function effectiveCurrency(row: {
  original_currency?: string | null;
  currency?: string | null;
}): string {
  return String(row.original_currency || row.currency || '')
    .trim()
    .toUpperCase();
}

export function formatOriginalMoney(
  amount: MoneyInput,
  currency: string | null | undefined,
  locale: Locale,
): string {
  if (!hasMoneyValue(amount)) return '—';
  const code = String(currency || '')
    .trim()
    .toUpperCase();
  if (!code) return '—';
  if (code === 'EUR') return eur(amount, locale);
  const formatted = new Intl.NumberFormat(localeTag(locale), {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(amount));
  return `${formatted} ${code}`;
}

export function formatFxNumberShort(rate: string, locale: Locale): string {
  const numeric = Number(rate);
  if (!Number.isFinite(numeric) || numeric <= 0) return rate;
  return new Intl.NumberFormat(localeTag(locale), {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  }).format(numeric);
}

export function formatFxNumberExact(rate: string, locale: Locale): string {
  const trimmed = String(rate || '').trim();
  if (!/^\d+(?:\.\d+)?$/.test(trimmed)) return trimmed;
  const separator =
    new Intl.NumberFormat(localeTag(locale))
      .formatToParts(1.1)
      .find((part) => part.type === 'decimal')?.value || '.';
  return trimmed.replace('.', separator);
}

export function computeInverseRate(rate: string, locale: Locale): string | null {
  const numeric = Number(rate);
  if (!Number.isFinite(numeric) || numeric <= 0) return null;
  return new Intl.NumberFormat(localeTag(locale), {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  }).format(1 / numeric);
}

export function formatFxRateShort(fx: FxRateDetail, locale: Locale): string {
  return formatMessage(
    'fx.rateChip',
    {
      base: fx.base_currency.toUpperCase(),
      quote: (fx.quote_currency || 'EUR').toUpperCase(),
      rate: formatFxNumberShort(fx.rate, locale),
    },
    locale,
  );
}

export function formatFxRateExact(fx: FxRateDetail, locale: Locale): string {
  return formatMessage(
    'fx.rateChip',
    {
      base: fx.base_currency.toUpperCase(),
      quote: (fx.quote_currency || 'EUR').toUpperCase(),
      rate: formatFxNumberExact(fx.rate, locale),
    },
    locale,
  );
}

export function fxSourceLabel(rateSource: string | null | undefined, locale: Locale): string {
  const code = String(rateSource || '').trim();
  if (!code) return '—';
  const key = `fx.sources.${code}`;
  return messageIds.includes(key) ? formatMessage(key, {}, locale) : code;
}

export function fxProvenanceLabel(kind: string | null | undefined, locale: Locale): string {
  const code = String(kind || '').trim();
  if (!code) return '—';
  const key = `fx.provenance.${code}`;
  return messageIds.includes(key) ? formatMessage(key, {}, locale) : code;
}

export function isSafeHttpUrl(value: string | null | undefined): boolean {
  if (!value) return false;
  try {
    const parsed = new URL(value.trim());
    return parsed.protocol === 'https:' || parsed.protocol === 'http:';
  } catch {
    return false;
  }
}

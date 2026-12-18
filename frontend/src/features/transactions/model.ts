import type { HelpContext } from '../../vue/help.ts';
import type { ViewServices } from '../../vue/services.ts';
import type { FxRateDetail } from '../../core/fx.ts';
export type Amount = number | string | null;
export interface TransactionRow {
  transaction_id: string;
  entry_type: string;
  lifecycle_status: string;
  document_status?: string;
  transaction_date: string;
  created_at?: string | null;
  period_key: string;
  description?: string;
  counterparty_name?: string;
  document_id?: string;
  document_number?: string;
  document_issued_on?: string;
  amount_eur?: Amount;
  amount_original?: Amount;
  original_currency?: string;
  currency?: string;
  fx_rate?: FxRateDetail | null;
  document_amount_eur?: Amount;
  deductible_irpf_eur?: Amount;
  deductible_vat_eur?: Amount;
  deductible_irpf_minor?: number | null;
  deductible_vat_minor?: number | null;
  ui_context: HelpContext;
  expense_kind?: 'purchase' | 'amortization';
  is_future_dated?: boolean;
  asset_id?: string;
  asset_match_count?: number;
  asset_description?: string;
  asset_match_method?: string;
}
export type ExpenseKind = 'purchase' | 'amortization';
export interface QuarterAmount {
  known_amount_minor: number;
  missing_amount_count: number;
}
export interface QuarterTotals {
  irpf?: QuarterIrpf | null;
  period: string;
  income: QuarterAmount;
  expenses: QuarterAmount;
  difference_minor: number | null;
}
export interface ExpensePage {
  as_of: string;
  view_revision: string;
  rows: TransactionRow[];
  has_more: boolean;
  next_offset: number;
  matching_counts: Record<ExpenseKind, number>;
  period_counts: Record<ExpenseKind, number>;
  summary: Record<ExpenseKind, { reviewed_total: QuarterAmount & { amount_eur: Amount } }>;
}
export interface TransactionListContext {
  kind: 'income' | 'expense';
  period: string;
  query: string;
  copyTarget: string | null;
  services: ViewServices;
  queryChanged(query: string): void;
  settled(): void;
  copy(row: TransactionRow): void;
}
export const hasAmount = (value: unknown) => value !== null && value !== undefined && value !== '';
export const copyable = (row: TransactionRow, target: string | null) =>
  !!target &&
  row.entry_type === 'income' &&
  !!row.transaction_id &&
  !['duplicate', 'rejected', 'void'].includes(row.lifecycle_status) &&
  !['duplicate', 'rejected', 'void'].includes(row.document_status || '');
export const listUrl = (kind: 'expense' | 'income', period: string, query = '') =>
  `/${kind === 'expense' ? 'expenses' : 'income'}?${new URLSearchParams({ period, ...(kind === 'expense' && query ? { q: query } : {}) })}`;

export interface IrpfIncome {
  issued_on: string | null;
  service_on: string | null;
  payment_dates: string[];
  transaction_id: string;
  document_number: string;
  counterparty: string;
  register_date: string;
  register_period: string;
  register_minor: number;
  irpf_date: string;
  attributed: boolean;
  irpf_period: string;
  income_minor: number;
}
export interface QuarterIrpf {
  entries: IrpfIncome[];
  fx: { document_number: string; date: string; amount_minor: number }[];
  income_minor: number;
  expenses_minor: number;
  prior_income_minor: number;
  prior_expenses_minor: number;
  prior_allowance_minor: number;
  ytd_expenses_minor: number;
}

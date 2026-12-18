import type { ViewServices } from '../../vue/services.ts';
import type { UiMessage } from '../../core/i18n.ts';
import type { HelpContext } from '../../vue/help.ts';
import type { TransactionRow, Amount } from '../transactions/model.ts';
export interface OverviewContext {
  view: 'dashboard' | 'assets' | 'taxes';
  period: string;
  services: ViewServices;
  copyTarget: string | null;
  /** The server has a taxpayer profile (`profile_configured` in /api/bootstrap). */
  profileConfigured: boolean;
  settled(): void;
  refreshCalculation(): Promise<void>;
  /** Opens the intake dialog; absent while the server does not accept documents. */
  openIntake?(): void;
  copy(row: TransactionRow): void;
  notify(message: UiMessage | string, error?: boolean): void;
}
export interface Obligation {
  obligation_code: string;
  determination: string;
  filing_status: string;
  statutory_due_on?: string;
  direct_debit_cutoff_on?: string;
}
export interface FormView {
  form_code: string;
  display_state: string;
  filed_on?: string | null;
  values: Record<string, Amount>;
  headline_value?: Amount;
  headline_detail?: Amount;
  preview_as_of?: string | null;
  extraction_status?: string | null;
}
export interface TaxSummary {
  settlement_status?: string;
  estimated_payable_minor?: number | null;
  filed_payable_minor?: number | null;
  total_payable_minor?: number | null;
  total_confirmed_paid_minor?: number | null;
  outstanding_minor?: number | null;
  overpaid_minor?: number | null;
  calculated_as_of?: string | null;
  unresolved_obligations?: string[];
  unsupported_due_forms?: string[];
  calculation_source?: string;
  requires_reconciliation?: boolean;
  forms?: Record<string, TaxFormSummary>;
}
export interface TaxFormSummary {
  settlement_status?: string;
  estimated_payable_minor?: number | null;
  filing_status?: string;
  determination?: string;
  filed_on?: string;
  disposition?: string;
  carryforward_minor?: number | null;
  generated_credit_minor?: number | null;
  refund_requested_minor?: number | null;
  payable_minor?: number | null;
  statutory_due_on?: string;
  direct_debit_cutoff_on?: string;
}
export interface TaxesData {
  irpf_calculation?: IrpfCalculation | null;
  period: string;
  period_state?: { phase?: string };
  tax_summary?: TaxSummary;
  tax_forms?: Record<string, FormView>;
  obligations: Obligation[];
}
/** GET /api/reta-check: decision support, never part of tax cash due. */
export interface RetaCheck {
  year: number;
  through: string | null;
  status: string;
  reasons: string[];
  income: { monthly_average_minor: number | null } | null;
  bracket: { table: string; tramo: number; min_base_minor: number; max_base_minor: number } | null;
  boundary_sensitive: boolean | null;
  average_provisional_base_minor: number | null;
  estimated_additional_minor: number | null;
  estimated_refund_minor: number | null;
  additional_locked_in_minor: number | null;
  next_base_change: { effective_on: string; request_by: string } | null;
  elections: {
    effective_from: string;
    regime: string;
    monthly_base_minor: number | null;
    worker_kind: string;
    source_reference: string;
  }[];
}
export interface ExpenseScope {
  /** Null when any row lacks an amount; `known_amount_minor` then sums the rows that have one. */
  amount_eur?: Amount;
  known_amount_minor?: number;
  count?: number;
  missing_amount_count?: number;
}
export interface DashboardData {
  has_tax_attributions?: boolean;
  totals: {
    actual: {
      income_eur: Amount;
      income_transaction_count: number;
      /** `income_eur` counts rows without a EUR amount as zero; these name them. */
      income_known_amount_minor?: number;
      income_missing_amount_count?: number;
    };
    /** Approved, not yet posted; the known amount leaves out rows without a EUR amount. */
    forecast: {
      transaction_count?: number;
      income_transaction_count?: number;
      income_known_amount_minor?: number;
      income_missing_amount_count?: number;
    };
  };
  expense_summary: Record<
    'purchase' | 'amortization',
    { posted: ExpenseScope; approved: ExpenseScope; future_approved: ExpenseScope }
  >;
  obligations: Obligation[];
  tax_forms?: Record<string, FormView>;
  forecast_as_of?: string | null;
  posting_preview_summary?: Record<string, unknown>;
  /** Review queue by state: needs review, then approved rows by posting readiness. */
  posting_summary?: { needs_review: number; ready: number; later: number; blocked: number };
  recent_transactions: TransactionRow[];
  /** The six most urgent open questions; `open_issue_count` counts all of them. */
  open_issues: { ui_context: HelpContext }[];
  open_issue_count?: number;
  /** Review-queue rows of this quarter without a EUR amount. */
  missing_fx_count?: number;
  /** Of those, the approved rows: the missing rate blocks their posting. */
  missing_fx_blocked_count?: number;
  /** Any quarter has a posted row; until then the overview leads with its first steps. */
  ledger_has_postings?: boolean;
  /** This quarter's documents by lifecycle state. */
  document_counts?: Record<string, number>;
}
export interface AssetRow {
  asset_id: string;
  asset_code: string;
  description?: string;
  source_invoice_number?: string;
  placed_in_service_on?: string;
  cost_minor?: number | null;
  amortizable_base_minor?: number | null;
  business_use_percent?: Amount;
  annual_rate_percent?: Amount;
  ui_context: HelpContext & {
    amortization?: {
      count: number;
      rows: { include_in_books: boolean; entry_kind?: string }[];
      book_minor?: number | null;
      excluded_minor?: number | null;
      adjustment_minor?: number | null;
    };
  };
}
export interface ScheduleRow {
  amortization_entry_id: string;
  period_key: string;
  amount_minor: number;
  recognition_transaction_id?: string;
  recognition_on?: string;
  can_post: boolean;
  row_version: number;
}
export interface AssetScheduleData {
  native: boolean;
  rows: ScheduleRow[];
}

export interface IrpfCalculation {
  source: 'preview' | 'filed';
  boxes_minor: Record<'01' | '02' | '03' | '04' | '05' | '19', number> & { '06': number | null };
  previous_boxes_minor: { '01': number; '02': number } | null;
  allowance_minor: number | null;
  allowance_percent: number | null;
  allowance_cap_minor: number | null;
}

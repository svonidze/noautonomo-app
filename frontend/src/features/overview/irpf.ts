import type { QuarterTotals } from '../transactions/model.ts';
import type { IrpfCalculation } from './model.ts';

// The amounts and tax boxes come from the server. Only reconcile differences
// here, in cents, without reapplying percentages to rounded quarterly amounts.
export function reconcileIrpf(totals: QuarterTotals, calculation?: IrpfCalculation | null) {
  const ledger = totals.irpf;
  if (!ledger || !calculation || totals.difference_minor == null) return null;
  const { boxes_minor: b, previous_boxes_minor: prior, allowance_minor: allowance } = calculation;
  const income = totals.income.known_amount_minor;
  const expenses = totals.expenses.known_amount_minor;
  const beforeIncome = prior?.['01'] ?? ledger.prior_income_minor;
  const beforeExpenses = prior?.['02'] ?? ledger.prior_expenses_minor;
  const priorNet = beforeIncome - beforeExpenses;
  const incomeDelta = b['01'] - beforeIncome;
  const expenseDelta = b['02'] - beforeExpenses;
  const allowanceChange = allowance == null ? 0 : allowance - ledger.prior_allowance_minor;
  const moved = ledger.entries
    .filter((item) => item.register_period !== item.irpf_period)
    .map((item) => ({
      ...item,
      change: item.register_period === totals.period ? -item.register_minor : item.income_minor,
    }));
  const transfers = moved.reduce((n, item) => n + item.change, 0);
  const fxGain = ledger.fx.reduce((n, x) => n + Math.max(x.amount_minor, 0), 0);
  const fxLoss = ledger.fx.reduce((n, x) => n - Math.min(x.amount_minor, 0), 0);
  const preview = calculation.source === 'preview';
  const priorCostChange = preview ? ledger.prior_expenses_minor - beforeExpenses : 0;
  const priorRevenueChange = preview ? ledger.prior_income_minor - beforeIncome : 0;
  const withheld = b['06'] ?? 0;
  return {
    income,
    expenses,
    moved,
    fxGain,
    fxLoss,
    priorNet,
    priorCostChange,
    priorRevenueChange,
    incomeAdjustment: incomeDelta - income - transfers - fxGain - priorRevenueChange,
    expenseAdjustment: expenseDelta - expenses - allowanceChange - priorCostChange - fxLoss,
    allowanceChange,
    incomeDelta,
    expenseDelta,
    registerNet: totals.difference_minor,
    netChange: incomeDelta - expenseDelta,
    withheld,
    otherTax: b['19'] - (b['04'] - b['05'] - withheld),
    stale:
      preview &&
      (incomeDelta - priorRevenueChange !== ledger.income_minor ||
        (allowance != null &&
          expenseDelta - priorCostChange - allowanceChange !== ledger.expenses_minor)),
  };
}

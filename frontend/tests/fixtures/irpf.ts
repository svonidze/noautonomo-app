import type { QuarterTotals } from '../../src/features/transactions/model.ts';
import type { IrpfCalculation } from '../../src/features/overview/model.ts';

export const shifted = {
  transaction_id: '11111111-1111-4111-8111-111111111111',
  document_number: 'SYN-A7',
  issued_on: '2026-10-04',
  service_on: '2026-09-28',
  payment_dates: ['2026-12-28'],
  counterparty: 'Example Studio',
  register_date: '2026-10-04',
  register_period: '2026-Q4',
  register_minor: 150000,
  irpf_date: '2026-09-30',
  irpf_period: '2026-Q3',
  income_minor: 148000,
  attributed: true,
};
export const register: QuarterTotals = {
  period: '2026-Q4',
  income: { known_amount_minor: 1450000, missing_amount_count: 0 },
  expenses: { known_amount_minor: 60000, missing_amount_count: 0 },
  difference_minor: 1390000,
  irpf: {
    entries: [
      shifted,
      {
        ...shifted,
        transaction_id: '22222222-2222-4222-8222-222222222222',
        document_number: 'SYN-B8',
        issued_on: '2026-11-03',
        service_on: null,
        payment_dates: [],
        register_date: '2026-11-04',
        irpf_date: '2026-11-04',
        irpf_period: '2026-Q4',
        register_minor: 1300000,
        income_minor: 1300000,
        attributed: false,
      },
    ],
    fx: [
      { document_number: 'SYN-A7', date: '2026-10-18', amount_minor: 4000 },
      { document_number: 'SYN-B8', date: '2026-11-15', amount_minor: -1000 },
    ],
    income_minor: 1304000,
    expenses_minor: 61000,
    prior_income_minor: 2200000,
    prior_expenses_minor: 300000,
    prior_allowance_minor: 100000,
    ytd_expenses_minor: 561000,
  },
};
export const calculation: IrpfCalculation = {
  source: 'preview',
  boxes_minor: {
    '01': 3504000,
    '02': 561000,
    '03': 2943000,
    '04': 588600,
    '05': 380380,
    '06': 0,
    '19': 208220,
  },
  previous_boxes_minor: { '01': 2200000, '02': 298100 },
  allowance_minor: 300000,
  allowance_percent: 10,
  allowance_cap_minor: 300000,
};

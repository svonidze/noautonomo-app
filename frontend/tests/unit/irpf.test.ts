import { expect, test } from 'vitest';
import { reconcileIrpf } from '../../src/features/overview/irpf.ts';
import { calculation, register, shifted } from '../fixtures/irpf.ts';

test('quarter changes reconcile to the selected YTD return in cents', () => {
  const r = reconcileIrpf(register, calculation)!;
  expect(r).toMatchObject({
    incomeDelta: 1304000,
    expenseDelta: 262900,
    allowanceChange: 200000,
    priorCostChange: 1900,
    incomeAdjustment: 0,
    expenseAdjustment: 0,
    fxGain: 4000,
    fxLoss: 1000,
    netChange: 1041100,
    priorNet: 1901900,
    otherTax: 0,
    stale: false,
  });
  expect(r.moved.map((x) => x.change)).toEqual([-150000]);
  expect(r.netChange + r.priorNet).toBe(calculation.boxes_minor['03']);
  expect(r.registerNet + r.incomeDelta - r.income + r.expenses - r.expenseDelta).toBe(r.netChange);
});
test('incoming invoices use their IRPF amount and a filed return never invents an allowance', () => {
  const irpf = { ...register.irpf!, entries: [shifted], fx: [] };
  const r = reconcileIrpf(
    { ...register, period: '2026-Q3', irpf },
    { ...calculation, source: 'filed', allowance_minor: null },
  )!;
  expect(r.moved.map((x) => x.change)).toEqual([148000]);
  expect(r.stale).toBe(false);
  expect(r.allowanceChange).toBe(0);
});
test('partial registers, missing baselines and changed forecasts are distinct', () => {
  expect(reconcileIrpf({ ...register, difference_minor: null }, calculation)).toBeNull();
  expect(reconcileIrpf({ ...register, irpf: null }, calculation)).toBeNull();
  expect(reconcileIrpf(register, { ...calculation, previous_boxes_minor: null })).toMatchObject({
    priorNet: 1900000,
    priorCostChange: 0,
    stale: false,
  });
  expect(
    reconcileIrpf({ ...register, irpf: { ...register.irpf!, income_minor: 0 } }, calculation)
      ?.stale,
  ).toBe(true);
});

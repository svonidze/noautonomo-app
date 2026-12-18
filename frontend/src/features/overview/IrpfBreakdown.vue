<script setup lang="ts">
import { computed } from 'vue';
import { eur, formatDateText, formatPeriod } from '../../core/format.ts';
import { useLocale } from '../../vue/locale.ts';
import type { QuarterTotals } from '../transactions/model.ts';
import type { IrpfCalculation, TaxSummary } from './model.ts';
import { formPayment } from './presentation.ts';
import IncomeDates from '../transactions/IncomeDates.vue';
import { reconcileIrpf } from './irpf.ts';

const props = defineProps<{
  totals: QuarterTotals;
  calculation?: IrpfCalculation | null;
  summary?: TaxSummary;
}>();
const { t, locale } = useLocale();
const ledger = computed(() => props.totals.irpf);
const bridge = computed(() => reconcileIrpf(props.totals, props.calculation));
const money = (n: number) => eur(n / 100, locale.value);
const signed = (n: number) => (n > 0 ? '+' : '') + money(n);
const period = (key: string) => formatPeriod(key, locale.value);
const payment = computed(() => formPayment(props.summary?.forms?.['130']));
const iva = computed(() => formPayment(props.summary?.forms?.['303']));
const total = computed(
  () =>
    props.summary?.total_payable_minor ??
    props.summary?.estimated_payable_minor ??
    props.summary?.filed_payable_minor,
);
const comparison = computed(() => {
  const c = props.calculation,
    books = ledger.value;
  if (!books || c?.source !== 'filed' || books.ytd_expenses_minor == null) return [];
  const income = books.prior_income_minor + books.income_minor;
  return [
    { label: t('taxes.boxes.130.01'), filed: c.boxes_minor['01'], current: income },
    {
      label: t('taxes.boxes.130.02'),
      filed: c.boxes_minor['02'],
      current: books.ytd_expenses_minor,
    },
    {
      label: t('taxes.boxes.130.03'),
      filed: c.boxes_minor['03'],
      current: income - books.ytd_expenses_minor,
    },
  ].filter((row) => row.current !== row.filed);
});
const groups = computed(() => {
  const c = props.calculation,
    r = bridge.value;
  if (!r || !c) return [];
  const b = c.boxes_minor;
  const line = (label: string, value: number, style: 'total' | 'delta' | 'base' = 'delta') => ({
    label,
    value,
    style,
  });
  const income = [
    line(t('irpf.registerIncome'), r.income, 'base'),
    ...r.moved.map((item) =>
      line(
        t(item.register_period === props.totals.period ? 'irpf.movedOut' : 'irpf.movedIn', {
          invoice: item.document_number || item.counterparty,
          period: period(
            item.register_period === props.totals.period ? item.irpf_period : item.register_period,
          ),
        }),
        item.change,
      ),
    ),
    line(t('irpf.fxGain'), r.fxGain),
    line(t('irpf.incomeAdjustment'), r.incomeAdjustment),
    line(t('irpf.priorDifference'), r.priorRevenueChange),
    line(t('irpf.incomeChange'), r.incomeDelta, 'total'),
  ];
  const expenses = [
    line(t('irpf.registerExpenses'), r.expenses, 'base'),
    line(t('irpf.fxLoss'), r.fxLoss),
    line(
      t(c.source === 'filed' ? 'irpf.filedDifference' : 'irpf.expenseAdjustment'),
      r.expenseAdjustment,
    ),
    line(t('irpf.allowanceChange'), r.allowanceChange),
    line(t('irpf.priorDifference'), r.priorCostChange),
    line(t('irpf.expenseChange'), r.expenseDelta, 'total'),
  ];
  const net = [
    line(t('transactions.difference'), r.registerNet, 'base'),
    line(t('irpf.netIncomeAdjustment'), r.incomeDelta - r.income),
    line(t('irpf.netExpenseAdjustment'), r.expenses - r.expenseDelta),
    line(t('irpf.netChange'), r.netChange, 'total'),
    line(t('irpf.previousNet'), r.priorNet),
    line(t('taxes.boxes.130.03'), b['03'], 'total'),
  ];
  const tax = [
    line(t('taxes.boxes.130.04'), b['04'], 'base'),
    line(t('irpf.advances'), -b['05']),
    line(t('irpf.withheld'), -r.withheld),
    line(t('irpf.otherTax'), r.otherTax),
    line(t('irpf.result'), b['19'], 'total'),
  ];
  if (payment.value != null && iva.value != null && total.value === payment.value + iva.value) {
    if (payment.value !== b['19']) tax.push(line(t('dashboard.irpfLine'), payment.value, 'base'));
    tax.push(
      line(t('dashboard.ivaLine'), iva.value, 'base'),
      line(t('irpf.combined'), total.value, 'total'),
    );
  }
  return [income, expenses, net, tax].map((rows) =>
    rows.filter((row) => row.style !== 'delta' || row.value !== 0),
  );
});
</script>

<template>
  <section
    v-if="ledger && (ledger.entries.length || ledger.fx.length || bridge)"
    class="panel irpf-breakdown"
  >
    <h2>{{ t('irpf.title') }}</h2>
    <p>{{ t('irpf.scope') }}</p>
    <div v-if="ledger.entries.length || ledger.fx.length" class="irpf-invoices">
      <div class="irpf-line irpf-head">
        <span>{{ t('irpf.invoice') }}</span
        ><span>{{ t('irpf.register') }}</span
        ><span>{{ t('irpf.recognition') }}</span
        ><span>{{ t('irpf.inQuarter', { period: period(totals.period) }) }}</span>
      </div>
      <div v-for="row in ledger.entries" :key="row.transaction_id" class="irpf-line">
        <div>
          <strong>{{ row.document_number || '—' }}</strong
          ><small>{{ row.counterparty }}</small>
        </div>
        <div>
          {{ money(row.register_minor)
          }}<IncomeDates :item="row" :registered-on="row.register_date" />
        </div>
        <div :class="{ 'irpf-moved': row.irpf_period !== row.register_period }">
          <span class="irpf-mobile-label">{{ t('irpf.recognition') }}</span>
          {{ period(row.irpf_period)
          }}<small
            >{{ formatDateText(row.irpf_date, locale) }} · {{ money(row.income_minor) }}</small
          >
          <small>{{ t(row.attributed ? 'irpf.reviewedDate' : 'irpf.defaultDate') }}</small>
        </div>
        <strong
          ><span class="irpf-mobile-label">{{
            t('irpf.inQuarter', { period: period(totals.period) })
          }}</span
          >{{
            row.irpf_period === totals.period ? money(row.income_minor) : t('irpf.outside')
          }}</strong
        >
        <small v-if="row.register_period !== row.irpf_period" class="irpf-transfer">
          {{
            t('irpf.transfer', {
              register: period(row.register_period),
              tax: period(row.irpf_period),
            })
          }}
        </small>
      </div>
      <div v-for="(fx, index) in ledger.fx" :key="index" class="irpf-line">
        <div>
          {{ t(fx.amount_minor > 0 ? 'irpf.fxGain' : 'irpf.fxLoss')
          }}<small>{{ fx.document_number }}</small>
        </div>
        <div></div>
        <div>{{ formatDateText(fx.date, locale) }}</div>
        <strong
          >{{ signed(fx.amount_minor)
          }}<small v-if="fx.amount_minor < 0">{{ t('irpf.inExpenses') }}</small></strong
        >
      </div>
      <div class="irpf-ledger-total">
        <strong>{{ t('irpf.quarterIncome') }}</strong
        ><strong>{{ money(ledger.income_minor) }}</strong>
      </div>
    </div>
    <section v-if="comparison.length" class="irpf-comparison">
      <h3>{{ t('irpf.compareTitle') }}</h3>
      <div v-for="row in comparison" :key="row.label">
        <strong>{{ row.label }}</strong>
        <span>{{ t('irpf.filedAmount', { amount: money(row.filed) }) }}</span>
        <span>{{ t('irpf.bookAmount', { amount: money(row.current) }) }}</span>
        <strong>{{ t('irpf.change', { amount: signed(row.current - row.filed) }) }}</strong>
      </div>
      <p>{{ t('irpf.snapshotNote') }}</p>
    </section>
    <p v-if="bridge?.stale" class="period-note">{{ t('irpf.stale') }}</p>
    <template v-else-if="calculation && bridge">
      <h3>{{ t('irpf.how') }}</h3>
      <p>{{ t(calculation.source === 'filed' ? 'irpf.filed' : 'irpf.preview') }}</p>
      <p v-if="!calculation.previous_boxes_minor">{{ t('irpf.booksBaseline') }}</p>
      <div class="irpf-math">
        <div v-for="(group, i) in groups" :key="i">
          <h4>
            {{ i + 1 }}.
            {{ [t('nav.income'), t('nav.expenses'), t('irpf.net'), t('irpf.advance')][i] }}
          </h4>
          <dl>
            <div v-for="(row, n) in group" :key="n" :class="row.style">
              <dt>{{ row.label }}</dt>
              <dd>{{ row.style === 'delta' ? signed(row.value) : money(row.value) }}</dd>
            </div>
          </dl>
          <small
            v-if="
              i === 1 &&
              calculation.allowance_minor != null &&
              calculation.allowance_percent &&
              calculation.allowance_cap_minor
            "
            >{{
              t('irpf.allowance', {
                rate: String(calculation.allowance_percent),
                cap: money(calculation.allowance_cap_minor),
                prior: money(ledger.prior_allowance_minor),
                current: money(calculation.allowance_minor),
              })
            }}</small
          >
        </div>
      </div>
    </template>
    <p v-else-if="totals.difference_minor == null" class="period-note">
      {{ t('irpf.unavailable') }}
    </p>
  </section>
  <p v-else-if="ledger === null" class="period-note">{{ t('irpf.unavailable') }}</p>
</template>

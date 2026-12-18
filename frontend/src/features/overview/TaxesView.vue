<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
import { useLocale } from '../../vue/locale.ts';
import { eur, formatDateText, formatPeriod, isFuturePeriod } from '../../core/format.ts';
import { errorDescriptor, errorMessage } from '../../core/error-message.ts';
import { ApiError } from '../../core/http.ts';
import { formatMessage, message, messageIds } from '../../core/i18n.ts';
import ChartHost from '../../charts/ChartHost.vue';
import IrpfBreakdown from './IrpfBreakdown.vue';
import type { QuarterTotals as Totals } from '../transactions/model.ts';
import QuarterTotals from '../transactions/QuarterTotals.vue';
import TaxFormCard from './TaxFormCard.vue';
import RetaCheckCard from './RetaCheckCard.vue';
import { createFinancePresentation, formPayment } from './presentation.ts';
import type { OverviewContext, TaxesData } from './model.ts';
const props = defineProps<{ context: OverviewContext }>();
const { locale, t } = useLocale();
const register = shallowRef<Totals>();
const data = shallowRef<TaxesData>(),
  error = shallowRef<unknown>(),
  loading = ref(true),
  refreshing = ref(false);
let active = true,
  generation = 0;
onBeforeUnmount(() => {
  active = false;
  generation++;
});
async function load() {
  const revision = ++generation,
    context = props.context;
  loading.value = !data.value;
  error.value = undefined;
  try {
    const result = (await context.services.request(
      `/api/taxes?period=${encodeURIComponent(context.period)}`,
    )) as TaxesData;
    if (active && revision === generation) data.value = result;
  } catch (failure) {
    if (active && revision === generation) error.value = failure;
  } finally {
    if (active && revision === generation) {
      loading.value = false;
      context.settled();
    }
  }
}
watch(
  () => props.context,
  () => {
    data.value = undefined;
    void load();
  },
  { immediate: true },
);
async function refresh() {
  if (props.context.services.readOnly) return;
  if (refreshing.value) return;
  const revision = generation,
    context = props.context;
  refreshing.value = true;
  try {
    await context.refreshCalculation();
    if (active && revision === generation) {
      context.notify(
        message('refresh.done', { period: formatPeriod(context.period, locale.value) }),
      );
      await load();
    }
  } catch (failure) {
    if (active && revision === generation) context.notify(errorDescriptor(failure), true);
  } finally {
    if (active) refreshing.value = false;
  }
}
const p = computed(() => createFinancePresentation(locale.value));
const summary = computed(() => data.value?.tax_summary);
const headline = computed(() => p.value.taxHeadlineModel(data.value?.period_state, summary.value));
const showSubtotal = computed(
  () => summary.value?.settlement_status === 'undetermined' && headline.value.amount != null,
);
// A quarter that has not started has no calculation by design: no «Рассчитать» anywhere.
const future = computed(
  () => data.value?.period_state?.phase === 'future' || isFuturePeriod(props.context.period),
);
// No calculation exists yet for a started quarter: the headline cannot name an amount.
const uncalculated = computed(
  () =>
    !future.value &&
    ['attention', 'neutral'].includes(headline.value.tone) &&
    (['130', '303'] as const).every((code) => form(code).display_state === 'unavailable'),
);
const extraDue = computed(
  () =>
    data.value?.obligations.filter(
      (row) => row.determination === 'due' && !['130', '303'].includes(String(row.obligation_code)),
    ) || [],
);
const undecided = computed(
  () => data.value?.obligations.filter((row) => row.determination === 'unknown') || [],
);
const pendingCodes = computed(
  () => summary.value?.unresolved_obligations ?? undecided.value.map((row) => row.obligation_code),
);
const excludedCodes = computed(() => {
  if (!showSubtotal.value) return [];
  const missing = Object.entries(summary.value?.forms ?? {})
    .filter(([, row]) => formPayment(row) == null)
    .map(([code]) => code);
  return [...missing, ...(summary.value?.unsupported_due_forms ?? [])];
});
const unfiledEstimate = computed(
  () =>
    summary.value?.settlement_status === 'unfiled' && summary.value.estimated_payable_minor != null,
);
const other = computed(
  () =>
    data.value?.obligations.filter((row) => !['due', 'unknown'].includes(row.determination)) || [],
);
const money = (value?: number | null) => (value == null ? '—' : eur(value / 100, locale.value));
const statusLabel = (value: string) =>
  messageIds.includes(`statuses.labels.${value}`)
    ? formatMessage(`statuses.labels.${value}`, {}, locale.value)
    : value.replaceAll('_', ' ');
const form = (code: string) =>
  p.value.formCardData(
    data.value?.tax_forms?.[`modelo${code}`],
    data.value?.obligations.find((row) => String(row.obligation_code) === code),
  );
const forbidden = () => error.value instanceof ApiError && error.value.code === 'session_forbidden';
const retry = () => (forbidden() ? window.location.reload() : void load());
</script>
<template>
  <div v-if="loading" class="empty-state" role="status">{{ t('common.loading') }}</div>
  <div v-else-if="error" class="empty-state state-error" role="alert">
    <p>{{ t(forbidden() ? 'common.sessionExpired' : 'common.loadFailed') }}</p>
    <button class="secondary-button" @click="retry">
      {{ t(forbidden() ? 'common.reload' : 'common.retry') }}
    </button>
    <details>
      <summary>{{ t('issues.sourceDetails') }}</summary>
      <p>{{ errorMessage(error, locale) }}</p>
    </details>
  </div>
  <div v-else-if="data" class="tax-page">
    <section class="tax-hero" :class="`tax-hero-${headline.tone}`">
      <div class="tax-hero-copy">
        <span>{{ formatPeriod(data.period, locale) }}</span>
        <h2>{{ headline.label }}</h2>
        <strong v-if="headline.amount != null">{{ money(headline.amount) }}</strong>
        <p v-if="headline.detail">{{ headline.detail }}</p>
        <button
          v-if="uncalculated"
          type="button"
          class="secondary-button calculate-button"
          :disabled="refreshing"
          @click="refresh"
        >
          {{ t(refreshing ? 'common.calculating' : 'common.calculate') }}
        </button>
      </div>
      <div v-if="summary && data.period_state?.phase !== 'future'" class="tax-summary-facts">
        <template v-if="showSubtotal">
          <div v-for="code in ['130', '303']" :key="code">
            <span>{{ t(code === '130' ? 'dashboard.irpfLine' : 'dashboard.ivaLine') }}</span>
            <strong>{{ money(formPayment(summary.forms?.[code])) }}</strong>
          </div>
        </template>
        <div v-else>
          <span>{{ t('taxes.payable') }}</span
          ><strong>{{ money(summary.total_payable_minor) }}</strong>
        </div>
        <div>
          <span>{{ t('taxes.confirmedDebit') }}</span
          ><strong>{{ money(Number(summary.total_confirmed_paid_minor || 0)) }}</strong>
        </div>
        <div v-if="!showSubtotal">
          <span>{{
            t(Number(summary.overpaid_minor || 0) > 0 ? 'taxes.overpayment' : 'taxes.remaining')
          }}</span
          ><strong>{{
            money(
              Number(summary.overpaid_minor || 0) > 0
                ? summary.overpaid_minor
                : summary.outstanding_minor,
            )
          }}</strong>
        </div>
      </div>
    </section>
    <aside
      role="note"
      v-if="!future && (pendingCodes.length || excludedCodes.length || unfiledEstimate)"
      class="period-note tax-filing-warning"
    >
      <p v-if="unfiledEstimate">{{ t('taxes.unfiledDetail') }}</p>
      <p v-if="pendingCodes.length">
        {{ t('taxes.pendingReturns', { forms: pendingCodes.join(', ') }) }}
      </p>
      <p v-if="excludedCodes.length">
        {{ t('taxes.excludedReturns', { forms: excludedCodes.join(', ') }) }}
      </p>
    </aside>
    <p v-if="summary?.requires_reconciliation" class="period-note posting-warning">
      {{ t('taxes.amendedNotice') }}
    </p>
    <QuarterTotals
      :key="generation"
      view="taxes"
      :period="context.period"
      :request="context.services.request"
      @loaded="register = $event"
    />
    <IrpfBreakdown
      v-if="register && register.period === data.period && !future"
      :totals="register"
      :calculation="data.irpf_calculation"
      :summary="summary"
    />
    <div class="tax-form-grid">
      <TaxFormCard
        :read-only="context.services.readOnly"
        v-for="code in ['130', '303'] as const"
        :key="code"
        :code="code"
        :form="form(code)"
        :summary="summary?.forms?.[code]"
        :refreshing="refreshing"
        :future="future"
        @refresh="refresh"
      />
    </div>
    <template
      v-for="group in [
        { key: 'due', rows: extraDue, title: t('taxes.additionalDueForms'), open: true },
        { key: 'undecided', rows: undecided, title: t('taxes.undecidedForms'), open: true },
        { key: 'other', rows: other, title: t('taxes.otherForms'), open: false },
      ]"
      :key="group.key"
      ><details v-if="group.rows.length" class="panel tax-other-forms" :open="group.open">
        <summary>{{ group.title }}</summary>
        <ul>
          <li v-for="row in group.rows" :key="row.obligation_code">
            <strong>Modelo {{ row.obligation_code }}</strong
            ><span>{{
              row.determination === 'due'
                ? p.taxSettlementLabel('undetermined')
                : statusLabel(row.determination)
            }}</span
            ><time :datetime="row.statutory_due_on || ''">{{
              formatDateText(row.statutory_due_on, locale)
            }}</time>
          </li>
        </ul>
      </details></template
    >
    <RetaCheckCard :year="data.period.slice(0, 4)" :request="context.services.request" />
    <section class="panel tax-analytics-panel">
      <header class="panel-header">
        <h2>{{ t('taxes.additionalAnalytics') }}</h2>
      </header>
      <ChartHost
        id="chart-ytd-comparison"
        kind="yearComparison"
        :period="context.period"
        :request="context.services.request"
      />
    </section>
  </div>
</template>

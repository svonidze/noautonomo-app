<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue';
import { eur } from '../../core/format.ts';
import { useLocale } from '../../vue/locale.ts';
import type { QuarterAmount, QuarterTotals } from './model.ts';

const props = defineProps<{
  view: 'income' | 'expense' | 'taxes';
  period: string;
  request: (url: string) => Promise<unknown>;
  purchase?: QuarterAmount;
}>();
const { locale, t } = useLocale();
const emit = defineEmits<{ loaded: [data: QuarterTotals | undefined] }>();
const totals = shallowRef<QuarterTotals>();
const failed = ref(false);
const retry = ref(0);
watch(
  [() => props.period, () => props.view, retry],
  async ([period, view], _, onCleanup) => {
    totals.value = undefined;
    emit('loaded', undefined);
    failed.value = false;
    // The paginated register already includes the full quarter in the same read as its rows.
    if (view === 'expense') return;
    let current = true;
    onCleanup(() => {
      current = false;
    });
    try {
      const result = (await props.request(
        '/api/quarter-totals?period=' + encodeURIComponent(period),
      )) as QuarterTotals;
      if (current && result.period !== period) {
        failed.value = true;
        return;
      }
      if (current) {
        totals.value = result;
        emit('loaded', result);
      }
    } catch {
      if (current) failed.value = true;
    }
  },
  { immediate: true },
);
const figures = computed(() => {
  const { view, purchase } = props;
  if (view === 'expense') return purchase ? [{ label: 'nav.expenses' as const, ...purchase }] : [];
  if (!totals.value) return [];
  const { income, expenses, difference_minor } = totals.value;
  const rows = [{ label: 'nav.income' as const, ...income }];
  if (view === 'income') return rows;
  return [
    ...rows,
    { label: 'nav.expenses' as const, ...expenses },
    {
      label: 'transactions.difference' as const,
      known_amount_minor: difference_minor,
      missing_amount_count: 0,
    },
  ];
});
</script>

<template>
  <div class="quarter-totals" :class="{ 'panel quarter-breakdown': view === 'taxes' }">
    <div v-if="failed" role="alert">
      {{ t('transactions.totalsFailed') }}
      <button class="text-button" @click="retry++">{{ t('common.retry') }}</button>
    </div>
    <template v-else-if="figures.length">
      <dl>
        <div v-for="row in figures" :key="row.label">
          <dt :class="{ 'visually-hidden': view === 'expense' }">
            {{ t(view === 'income' ? 'irpf.registerIncome' : row.label) }}
          </dt>
          <dd>
            <strong>{{
              eur(row.known_amount_minor == null ? null : row.known_amount_minor / 100, locale)
            }}</strong>
            <small v-if="row.missing_amount_count" class="quarter-partial">
              {{ t('transactions.missingAmounts', { count: row.missing_amount_count }) }}
            </small>
          </dd>
        </div>
      </dl>
      <small>{{
        t(view === 'income' ? 'transactions.incomeScope' : 'transactions.expenseScope')
      }}</small>
    </template>
    <span v-else-if="view !== 'expense'" role="status">{{ t('common.loading') }}</span>
  </div>
</template>

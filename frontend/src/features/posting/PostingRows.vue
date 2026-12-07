<script setup lang="ts">
import { onMounted } from 'vue';
import { useLocale } from '../../vue/locale.ts';
import { helpAdapter } from '../../vue/help.ts';
import { codeLabel, formatDateText } from '../../core/format.ts';
import AmountEurCell from '../../components/AmountEurCell.vue';
import AmountOriginalCell from '../../components/AmountOriginalCell.vue';
import StatusCell from '../../components/StatusCell.vue';
import TermHelp from '../../components/TermHelp.vue';
import { helpContext } from './normalize.ts';
import type { PostingItem } from './model.ts';
/** `anchored`: the posting tab's own lists give each row the id `posting-row-<transaction id>`; the
 * dialog and the results reuse rows of those lists, so they stay without ids. `target` is the id
 * the address names; `actions` are the server's actions per transaction id. */
const props = defineProps<{
  title: string;
  rows: PostingItem[];
  anchored?: boolean;
  target?: string;
  actions?: ReadonlyMap<string, unknown>;
}>();
const { locale, t } = useLocale();
const help = helpAdapter();
const anchor = (row: PostingItem) =>
  props.anchored && row.transactionId ? `posting-row-${row.transactionId}` : undefined;
const targeted = (row: PostingItem) => !!props.target && anchor(row) === props.target;
// A router (pushState) navigation does not update `:target`, so the named row is marked, scrolled
// into view and focused here.
onMounted(() => {
  const row = props.rows.some(targeted) ? document.getElementById(props.target!) : null;
  row?.scrollIntoView({ block: 'center' });
  row?.focus({ preventScroll: true });
});
const explanation = (row: PostingItem) => {
  void locale.value;
  if (row.structuredReasons.length)
    return row.structuredReasons.map((reason) => help.text(help.reasonInfo(reason)[0])).join(' · ');
  // A ready or posted row has nothing to explain.
  return ['ready', 'posted'].includes(row.previewBucket || row.rowStatus)
    ? ''
    : t('issues.default');
};
</script>
<template>
  <div v-if="rows.length">
    <h3 class="posting-section-label">{{ title }}</h3>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>{{ t('transactions.date') }}</th>
            <th>{{ t('transactions.counterpartyDocument') }}</th>
            <th>{{ t('transactions.status') }} <TermHelp term="posting" /></th>
            <th>{{ t('transactions.originalAmount') }}</th>
            <th>{{ t('transactions.amountEur') }}</th>
            <th>{{ t('review.postingResultMessage') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(row, index) in rows"
            :key="`${row.transactionId || row.reviewId}:${index}`"
            :id="anchor(row)"
            :class="{ 'posting-row-target': targeted(row) }"
            :tabindex="targeted(row) ? -1 : undefined"
          >
            <td :data-label="t('transactions.date')">
              {{ formatDateText(row.transactionDate, locale) }}
            </td>
            <td class="cell-primary" :data-label="t('transactions.counterpartyDocument')">
              <strong>{{
                row.description || row.reviewId || row.transactionId || t('common.noId')
              }}</strong
              ><small>{{ codeLabel('transactions.types', row.entryType, locale) || '—' }}</small>
            </td>
            <td :data-label="t('transactions.status')">
              <StatusCell :context="helpContext(row, actions?.get(row.transactionId))" />
            </td>
            <td class="amount" :data-label="t('transactions.originalAmount')">
              <AmountOriginalCell
                :amount-original="row.amountOriginal"
                :amount-eur="row.amountEur"
                :currency="row.originalCurrency"
              />
            </td>
            <td class="amount" :data-label="t('transactions.amountEur')">
              <AmountEurCell
                :amount-eur="row.amountEur"
                :amount-original="row.amountOriginal"
                :currency="row.originalCurrency"
                :fx-rate="row.fxRate"
                missing-hint="posting"
              />
            </td>
            <td class="posting-result-message" :data-label="t('review.postingResultMessage')">
              {{ explanation(row) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

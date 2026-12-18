<script setup lang="ts">
import { computed } from 'vue';
import { type ViewServices, documentHref } from '../../vue/services.ts';
import { useLocale } from '../../vue/locale.ts';
import { eur, formatDateText, formatPeriod } from '../../core/format.ts';
import { effectiveCurrency } from '../../core/fx.ts';
import AmountEurCell from '../../components/AmountEurCell.vue';
import AmountOriginalCell from '../../components/AmountOriginalCell.vue';
import StatusCell from '../../components/StatusCell.vue';
import IncomeDates from './IncomeDates.vue';
import TermHelp from '../../components/TermHelp.vue';
import { copyable, type TransactionRow, type QuarterIrpf } from './model.ts';
const props = defineProps<{
  services?: ViewServices;
  rows: TransactionRow[];
  target: string | null;
  irpf?: QuarterIrpf | null;
  query: string;
  copy: (row: TransactionRow) => void;
}>();
const { locale, t } = useLocale();
const displayRows = computed(() => {
  const recognition = new Map(props.irpf?.entries.map((item) => [item.transaction_id, item]));
  return props.rows.map((row) => ({ row, item: recognition.get(row.transaction_id) }));
});
function copy(row: TransactionRow) {
  if (props.services?.readOnly) return;
  props.copy(row);
}
const minor = (value: number | null | undefined) =>
  value == null ? t('help.words.missing') : eur(value / 100, locale.value);
</script>
<template>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>{{ t('irpf.dates') }}</th>
          <th>{{ t('transactions.counterpartyDocument') }}</th>
          <th>{{ t('transactions.status') }} <TermHelp term="posting" /></th>
          <th>{{ t('transactions.originalAmount') }}</th>
          <th>{{ t('transactions.amountEur') }}</th>
          <th>{{ t('irpf.recognition') }} <TermHelp term="IRPF" /></th>
          <th>IVA <TermHelp term="IVA" /></th>
          <th>
            <span class="visually-hidden">{{ t('tables.actions') }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="{ row, item } in displayRows"
          :key="row.transaction_id"
          :data-transaction-id="row.transaction_id"
        >
          <td :data-label="t('irpf.dates')">
            <IncomeDates
              :item="item"
              :issued-on="row.document_issued_on"
              :registered-on="row.transaction_date"
            />
          </td>
          <td class="cell-primary" :data-label="t('transactions.counterpartyDocument')">
            <strong>{{
              row.counterparty_name || row.description || t('transactions.noCounterparty')
            }}</strong
            ><small>{{ row.document_number || row.description || '' }}</small>
          </td>
          <td :data-label="t('transactions.status')"><StatusCell :context="row.ui_context" /></td>
          <td class="amount" :data-label="t('transactions.originalAmount')">
            <AmountOriginalCell
              :amount-original="row.amount_original"
              :amount-eur="row.amount_eur"
              :currency="effectiveCurrency(row)"
            />
          </td>
          <td class="amount" :data-label="t('transactions.amountEur')">
            <AmountEurCell
              :amount-eur="row.amount_eur"
              :amount-original="row.amount_original"
              :currency="effectiveCurrency(row)"
              :fx-rate="row.fx_rate"
              missing-hint="expense"
            />
          </td>
          <td class="irpf-date" :data-label="t('irpf.recognition')">
            <template v-if="item">
              <strong :class="{ 'irpf-moved': item.irpf_period !== row.period_key }">{{
                formatPeriod(item.irpf_period, locale)
              }}</strong>
              <small
                >{{ formatDateText(item.irpf_date, locale) }} ·
                {{ minor(item.income_minor) }}</small
              >
              <small>{{ t(item.attributed ? 'irpf.reviewedDate' : 'irpf.defaultDate') }}</small>
              <small v-if="item.irpf_period !== row.period_key" class="irpf-moved">{{
                t('irpf.otherPeriod')
              }}</small>
            </template>
            <span v-else>—</span>
          </td>
          <td class="amount" data-label="IVA">{{ minor(row.deductible_vat_minor) }}</td>
          <td>
            <div class="transaction-actions">
              <a
                v-if="row.document_id"
                class="text-button"
                :href="documentHref(services, row.document_id)"
                target="_blank"
                rel="noreferrer"
                >{{ t('common.openDocument') }}</a
              ><button
                v-if="copyable(row, target)"
                type="button"
                class="copy-action-button"
                :data-copy-transaction-id="row.transaction_id"
                :disabled="services?.readOnly"
                :title="
                  services?.readOnly
                    ? t('demo.readOnlyReason')
                    : t('common.copyToPeriod', { period: formatPeriod(target, locale) })
                "
                :aria-label="t('common.copyToPeriod', { period: formatPeriod(target, locale) })"
                @click="copy(row)"
              >
                <svg
                  class="copy-action-icon"
                  width="20"
                  height="20"
                  viewBox="0 0 20 20"
                  aria-hidden="true"
                  focusable="false"
                >
                  <path
                    d="M7.75 2.75h6a2.5 2.5 0 0 1 2.5 2.5v6"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                  <rect
                    x="5.25"
                    y="5.25"
                    width="9.5"
                    height="11"
                    rx="2.5"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.5"
                  />
                  <path
                    d="M5.25 8.25h-1a2.5 2.5 0 0 1-2.5-2.5v-1a2.5 2.5 0 0 1 2.5-2.5h6.5"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td colspan="8">
            <div class="empty-state">
              {{ t(query.trim() ? 'transactions.noMatches' : 'transactions.incomeEmpty') }}
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

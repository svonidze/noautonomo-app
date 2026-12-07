<script setup lang="ts">
import { useLocale } from '../../vue/locale.ts';
import { formatDateText } from '../../core/format.ts';
import { effectiveCurrency } from '../../core/fx.ts';
import { followSpaLink, type ViewServices, documentHref, viewHref } from '../../vue/services.ts';
import AmountEurCell from '../../components/AmountEurCell.vue';
import AmountOriginalCell from '../../components/AmountOriginalCell.vue';
import StatusCell from '../../components/StatusCell.vue';
import { contactUrl, type ContactOperation } from './model.ts';
const props = defineProps<{
  services?: ViewServices;
  rows: ContactOperation[];
  contactId: string;
  period: string;
  navigate: (url: string) => void;
}>();
const { locale, t } = useLocale();
const keys = [
  'transactions.date',
  'contacts.operationType',
  'contacts.description',
  'contacts.sourceDocument',
  'transactions.status',
  'transactions.originalAmount',
  'transactions.amountEur',
] as const;
const expenseUrl = (row: ContactOperation) =>
  `/expenses/${encodeURIComponent(row.transaction_id)}?${new URLSearchParams({ period: row.period_key, returnTo: contactUrl(props.contactId, props.period) })}`;
const sourceAvailable = (row: ContactOperation) =>
  row.ui_context.documents?.some(
    (document) => document.document_id === row.document_id && document.available,
  );
const navigate = (event: MouseEvent) => followSpaLink(event, props.navigate);
</script>
<template>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th v-for="key in keys" :key="key">{{ t(key) }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.transaction_id">
          <td :data-label="t(keys[0])">{{ formatDateText(row.transaction_date, locale) }}</td>
          <td :data-label="t(keys[1])">
            {{
              row.entry_type === 'income'
                ? t('nav.income')
                : row.entry_type === 'expense'
                  ? t('nav.expenses')
                  : row.entry_type
            }}
          </td>
          <td class="cell-primary" :data-label="t(keys[2])">
            <a
              v-if="row.entry_type === 'expense'"
              :href="viewHref(services, expenseUrl(row))"
              @click="navigate"
              >{{ row.description || t('expense.title') }}</a
            ><template v-else>{{ row.description || '—' }}</template>
          </td>
          <td :data-label="t(keys[3])">
            <a
              v-if="sourceAvailable(row)"
              :href="documentHref(services, row.document_id!)"
              target="_blank"
              rel="noreferrer"
              >{{ row.document_number || t('common.openDocument') }}</a
            ><template v-else>{{ row.document_number || '—' }}</template>
          </td>
          <td :data-label="t(keys[4])">
            <StatusCell :context="row.ui_context" /><template v-if="row.entry_type === 'expense'"
              ><small v-if="row.lifecycle_status === 'approved'" class="expense-note">{{
                t('expense.unposted')
              }}</small
              ><small v-if="row.is_future_dated === true" class="expense-note">{{
                t('expense.future', { date: formatDateText(row.transaction_date, locale) })
              }}</small></template
            >
          </td>
          <td class="amount" :data-label="t(keys[5])">
            <AmountOriginalCell
              :amount-original="row.amount_original"
              :amount-eur="row.amount_eur"
              :currency="effectiveCurrency(row)"
              :amortization="row.expense_kind === 'amortization'"
            />
          </td>
          <td class="amount" :data-label="t(keys[6])">
            <AmountEurCell
              :amount-eur="row.amount_eur"
              :amount-original="row.amount_original"
              :currency="effectiveCurrency(row)"
              :fx-rate="row.fx_rate"
              :amortization="row.expense_kind === 'amortization'"
              :amortization-amount-eur="row.deductible_irpf_eur"
              missing-hint="expense"
            />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

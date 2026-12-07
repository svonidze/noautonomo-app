<script setup lang="ts">
import { type ViewServices, documentHref } from '../../vue/services.ts';
import { useLocale } from '../../vue/locale.ts';
import { eur, formatDateText, formatPeriod } from '../../core/format.ts';
import { effectiveCurrency } from '../../core/fx.ts';
import AmountEurCell from '../../components/AmountEurCell.vue';
import AmountOriginalCell from '../../components/AmountOriginalCell.vue';
import StatusCell from '../../components/StatusCell.vue';
import TermHelp from '../../components/TermHelp.vue';
import DocumentLabel from '../transactions/DocumentLabel.vue';
import { copyable, hasAmount, type TransactionRow } from '../transactions/model.ts';
const props = defineProps<{
  services?: ViewServices;
  rows: TransactionRow[];
  period: string;
  target: string | null;
  navigate: (url: string) => void;
  copy: (row: TransactionRow) => void;
}>();
const { locale, t } = useLocale();
function copy(row: TransactionRow) {
  if (props.services?.readOnly) return;
  props.copy(row);
}
const date = (value?: string) => formatDateText(value, locale.value);
const minor = (value?: number | null) =>
  value == null ? t('help.words.missing') : eur(value / 100, locale.value);
const matched = (row: TransactionRow) => row.asset_match_count === 1 && row.asset_id;
const sourceUrl = () => `/dashboard?period=${encodeURIComponent(props.period)}`;
</script>
<template>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>{{ t('transactions.date') }}</th>
          <th>{{ t('transactions.counterpartyDocument') }}</th>
          <th>{{ t('transactions.status') }} <TermHelp term="posting" /></th>
          <th>{{ t('transactions.originalAmount') }}</th>
          <th>{{ t('transactions.amountEur') }}</th>
          <th>{{ t('transactions.irpfDeduction') }} <TermHelp term="IRPF" /></th>
          <th>IVA <TermHelp term="IVA" /></th>
          <th>
            <span class="visually-hidden">{{ t('tables.actions') }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.transaction_id" :data-transaction-id="row.transaction_id">
          <td :data-label="t('transactions.date')">
            <template v-if="row.expense_kind === 'amortization'"
              ><strong>{{ formatPeriod(row.period_key, locale) || '—' }}</strong
              ><small class="expense-note"
                >{{ t('expense.recognitionDate') }}: {{ date(row.transaction_date) }}</small
              ></template
            ><template v-else>{{ date(row.transaction_date) }}</template>
          </td>
          <td class="cell-primary" :data-label="t('transactions.counterpartyDocument')">
            <template v-if="row.expense_kind === 'amortization'"
              ><strong>{{
                matched(row) ? row.asset_description || t('nav.assets') : t('expense.unmatched')
              }}</strong
              ><small>{{ row.counterparty_name || row.description || '' }}</small
              ><small
                ><DocumentLabel
                  :services="services"
                  :row="row"
                  :period="period"
                  :return-url="sourceUrl()"
                  :navigate="navigate"
                /><template v-if="row.document_issued_on">
                  · {{ t('expense.sourceDate', { date: date(row.document_issued_on) }) }}</template
                ></small
              ><small>{{
                t(
                  hasAmount(row.document_amount_eur)
                    ? 'expense.sourceAmount'
                    : 'expense.recordedAmount',
                  {
                    amount: eur(
                      hasAmount(row.document_amount_eur) ? row.document_amount_eur : row.amount_eur,
                      locale,
                    ),
                  },
                )
              }}</small
              ><small v-if="matched(row) && row.asset_match_method === 'inferred'">{{
                t('expense.inferred')
              }}</small></template
            >
            <template v-else
              ><strong>{{
                row.counterparty_name || row.description || t('transactions.noCounterparty')
              }}</strong
              ><small
                ><DocumentLabel
                  :services="services"
                  :row="row"
                  :period="period"
                  :return-url="sourceUrl()"
                  :navigate="navigate" /></small
            ></template>
          </td>
          <td :data-label="t('transactions.status')">
            <StatusCell :context="row.ui_context" /><template v-if="row.entry_type === 'expense'"
              ><small v-if="row.lifecycle_status === 'approved'" class="expense-note">{{
                t('expense.unposted')
              }}</small
              ><small v-if="row.is_future_dated === true" class="expense-note">{{
                t('expense.future', { date: date(row.transaction_date) })
              }}</small></template
            >
          </td>
          <td class="amount" :data-label="t('transactions.originalAmount')">
            <AmountOriginalCell
              :amount-original="row.amount_original"
              :amount-eur="row.amount_eur"
              :currency="effectiveCurrency(row)"
              :amortization="row.expense_kind === 'amortization'"
            />
          </td>
          <td class="amount" :data-label="t('transactions.amountEur')">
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
          <td class="amount" :data-label="t('transactions.irpfDeduction')">
            {{
              row.expense_kind === 'amortization'
                ? t('expense.inAmount')
                : minor(row.deductible_irpf_minor)
            }}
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
            <div class="empty-state">{{ t('dashboard.recentEmpty') }}</div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

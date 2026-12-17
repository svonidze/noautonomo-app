<script setup lang="ts">
import { computed } from 'vue';
import { useLocale } from '../../vue/locale.ts';
import { eur, formatDateText, formatPeriod } from '../../core/format.ts';
import { effectiveCurrency } from '../../core/fx.ts';
import { helpAdapter } from '../../vue/help.ts';
import { followSpaLink, type ViewServices, documentHref, viewHref } from '../../vue/services.ts';
import AmountEurCell from '../../components/AmountEurCell.vue';
import AmountOriginalCell from '../../components/AmountOriginalCell.vue';
import StatusCell from '../../components/StatusCell.vue';
import DocumentLabel from './DocumentLabel.vue';
import { hasAmount, type TransactionRow, type ExpenseKind } from './model.ts';
const props = defineProps<{
  services?: ViewServices;
  rows: TransactionRow[];
  kind: ExpenseKind;
  period: string;
  returnUrl: string;
  navigate: (url: string) => void;
}>();
const { locale, t } = useLocale();
const amortization = computed(() => props.kind === 'amortization');
const headers = computed(() =>
  amortization.value
    ? [
        t('expense.assetDocument'),
        t('expense.periodDate'),
        t('transactions.status'),
        t('expense.quarterAmount'),
      ]
    : [
        t('expense.invoiceAndRecognition'),
        t('transactions.counterpartyDocument'),
        t('transactions.status'),
        t('transactions.originalAmount'),
        t('transactions.amountEur'),
        t('transactions.irpfDeduction'),
        'IVA',
      ],
);
const date = (value?: string) => formatDateText(value, locale.value);
const money = (value: unknown) => eur(value, locale.value);
const matched = (row: TransactionRow) => row.asset_match_count === 1 && row.asset_id;
const reviewLinks = computed(() => {
  const links: Record<string, string> = {};
  if (amortization.value || props.services?.readOnly) return links;
  for (const row of props.rows) {
    if (row.ui_context.state !== 'needs_review') continue;
    const action = helpAdapter().reviewAction(row.ui_context);
    if (action) {
      const query = new URLSearchParams({
        period: action.period || props.period,
        returnTo: props.returnUrl,
      });
      links[row.transaction_id] = `/review/${encodeURIComponent(action.transaction_id)}?${query}`;
    }
  }
  return links;
});
</script>
<template>
  <div class="table-wrap">
    <table class="expense-table" role="table">
      <thead role="rowgroup">
        <tr role="row">
          <th v-for="label in headers" :key="label" scope="col" role="columnheader">{{ label }}</th>
        </tr>
      </thead>
      <tbody role="rowgroup">
        <tr
          v-for="row in rows"
          :key="row.transaction_id"
          role="row"
          :data-transaction-id="row.transaction_id"
        >
          <td v-if="!amortization" role="cell" :data-label="headers[0]">
            <div>
              <div v-if="row.document_issued_on">
                {{ t('expense.sourceDate', { date: date(row.document_issued_on) }) }}
              </div>
              <small :class="{ 'expense-note': row.document_issued_on }">{{
                t('expense.recognizedOn', { date: date(row.transaction_date) })
              }}</small>
            </div>
          </td>
          <td role="cell" :data-label="headers[amortization ? 0 : 1]" class="expense-primary">
            <div>
              <template v-if="amortization"
                ><strong>{{
                  matched(row) ? row.asset_description || t('nav.assets') : t('expense.unmatched')
                }}</strong
                ><small>{{ row.counterparty_name || row.description || '' }}</small
                ><small
                  ><DocumentLabel
                    :services="services"
                    :row="row"
                    :period="period"
                    :return-url="returnUrl"
                    :navigate="navigate"
                  /><template v-if="row.document_issued_on">
                    ·
                    {{ t('expense.sourceDate', { date: date(row.document_issued_on) }) }}</template
                  ></small
                ><small>{{
                  t(
                    hasAmount(row.document_amount_eur)
                      ? 'expense.sourceAmount'
                      : 'expense.recordedAmount',
                    {
                      amount: money(
                        hasAmount(row.document_amount_eur)
                          ? row.document_amount_eur
                          : row.amount_eur,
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
                    :return-url="returnUrl"
                    :navigate="navigate" /></small
                ><small
                  v-if="
                    hasAmount(row.document_amount_eur) && row.document_amount_eur !== row.amount_eur
                  "
                  >{{
                    t('expense.sourceAmount', { amount: money(row.document_amount_eur) })
                  }}</small
                ></template
              >
              <div class="transaction-actions">
                <a
                  v-if="row.document_id"
                  class="text-button"
                  :href="documentHref(services, row.document_id)"
                  target="_blank"
                  rel="noreferrer"
                  >{{ t('common.openDocument') }}</a
                ><a
                  v-if="matched(row)"
                  class="text-button"
                  :href="viewHref(services, '/assets')"
                  @click="followSpaLink($event, navigate)"
                  >{{ t('nav.assets') }}</a
                >
              </div>
            </div>
          </td>
          <td v-if="amortization" role="cell" :data-label="headers[1]">
            <div>
              <strong>{{ formatPeriod(row.period_key, locale) || '—' }}</strong
              ><small class="expense-note"
                >{{ t('expense.recognitionDate') }}: {{ date(row.transaction_date) }}</small
              >
            </div>
          </td>
          <td role="cell" :data-label="headers[2]">
            <div>
              <StatusCell
                :context="row.ui_context"
                :label="reviewLinks[row.transaction_id] ? t('expense.reviewDraft') : undefined"
                :bare="!!reviewLinks[row.transaction_id]"
              />
              <a
                v-if="reviewLinks[row.transaction_id]"
                class="text-button"
                :href="viewHref(services, reviewLinks[row.transaction_id])"
                @click="followSpaLink($event, navigate)"
                >{{ t('expense.reviewAction') }}</a
              ><small v-if="row.lifecycle_status === 'approved'" class="expense-note">{{
                t('expense.unposted')
              }}</small
              ><small v-if="row.is_future_dated === true" class="expense-note">{{
                t('expense.future', { date: date(row.transaction_date) })
              }}</small>
            </div>
          </td>
          <td v-if="amortization" role="cell" :data-label="headers[3]">
            <div>
              <strong>{{ money(row.deductible_irpf_eur) }}</strong
              ><small v-if="!hasAmount(row.deductible_irpf_eur)" class="expense-note">{{
                t('expense.missing')
              }}</small
              ><small
                v-if="hasAmount(row.deductible_vat_eur) && Number(row.deductible_vat_eur) !== 0"
                class="expense-note"
                >IVA: {{ money(row.deductible_vat_eur) }}</small
              >
            </div>
          </td>
          <template v-else
            ><td role="cell" class="amount" :data-label="headers[3]">
              <div>
                <AmountOriginalCell
                  :amount-original="row.amount_original"
                  :amount-eur="row.amount_eur"
                  :currency="effectiveCurrency(row)"
                />
              </div>
            </td>
            <td role="cell" class="amount" :data-label="headers[4]">
              <AmountEurCell
                :amount-eur="row.amount_eur"
                :amount-original="row.amount_original"
                :currency="effectiveCurrency(row)"
                :fx-rate="row.fx_rate"
                emphasize
                missing-hint="expense"
              />
            </td>
            <td role="cell" class="amount" :data-label="headers[5]">
              <div>{{ money(row.deductible_irpf_eur) }}</div>
            </td>
            <td role="cell" class="amount" data-label="IVA">
              <div>{{ money(row.deductible_vat_eur) }}</div>
            </td></template
          >
        </tr>
      </tbody>
    </table>
  </div>
</template>

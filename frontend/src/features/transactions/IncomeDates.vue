<script setup lang="ts">
import { formatDateText } from '../../core/format.ts';
import { localeTag } from '../../core/i18n.ts';
import { useLocale } from '../../vue/locale.ts';
import type { IrpfIncome } from './model.ts';

defineProps<{ item?: IrpfIncome; issuedOn?: string | null; registeredOn: string }>();
const { locale, t } = useLocale();
const month = (day: string) =>
  new Intl.DateTimeFormat(localeTag(locale.value), {
    month: 'long',
    year: 'numeric',
  }).format(new Date(day + 'T12:00:00'));
</script>
<template>
  <div class="income-dates">
    <strong v-if="item?.service_on">{{
      t('irpf.workMonth', { month: month(item.service_on) })
    }}</strong>
    <span v-else>{{ t('irpf.workUnknown') }}</span>
    <span v-if="item?.issued_on || issuedOn">{{
      t('irpf.issued', { date: formatDateText(item?.issued_on || issuedOn, locale) })
    }}</span>
    <span v-else>{{ t('irpf.issueUnknown') }}</span>
    <span v-if="registeredOn !== (item?.issued_on || issuedOn)">{{
      t('irpf.registered', { date: formatDateText(registeredOn, locale) })
    }}</span>
    <span v-if="item?.payment_dates?.length">{{
      t('irpf.received', {
        dates: item.payment_dates.map((day) => formatDateText(day, locale)).join(', '),
      })
    }}</span>
    <span v-else class="income-date-unknown">{{ t('irpf.paymentUnknown') }}</span>
  </div>
</template>

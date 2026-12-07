<script setup lang="ts">
import { computed } from 'vue';
import { useLocale } from '../vue/locale.ts';
import { eur } from '../core/format.ts';
import { formatOriginalMoney, hasMoneyValue, type MoneyInput } from '../core/fx.ts';

const props = defineProps<{
  amountOriginal?: MoneyInput;
  amountEur?: MoneyInput;
  currency?: string | null;
  amortization?: boolean;
}>();

const { locale } = useLocale();
const text = computed(() => {
  if (props.amortization) return '—';
  const code = String(props.currency || '')
    .trim()
    .toUpperCase();
  if (hasMoneyValue(props.amountOriginal) && code) {
    return formatOriginalMoney(props.amountOriginal, code, locale.value);
  }
  if (code === 'EUR' && hasMoneyValue(props.amountEur)) {
    return eur(props.amountEur, locale.value);
  }
  return '—';
});
</script>

<template>
  <span class="amount-original-value">{{ text }}</span>
</template>

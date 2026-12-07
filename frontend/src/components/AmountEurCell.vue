<script setup lang="ts">
import { computed } from 'vue';
import { useLocale } from '../vue/locale.ts';
import { eur } from '../core/format.ts';
import { hasMoneyValue, type FxRateDetail, type MoneyInput } from '../core/fx.ts';
import FxRateTrigger from './FxRateTrigger.vue';

const props = defineProps<{
  amountEur?: MoneyInput;
  amountOriginal?: MoneyInput;
  currency?: string | null;
  fxRate?: FxRateDetail | null;
  amortization?: boolean;
  amortizationAmountEur?: MoneyInput;
  emphasize?: boolean;
  missingHint?: 'expense' | 'posting' | 'none';
}>();

const { locale, t } = useLocale();
const code = computed(() =>
  String(props.currency || '')
    .trim()
    .toUpperCase(),
);
const isForeign = computed(() => Boolean(code.value && code.value !== 'EUR'));
const hasOriginal = computed(() => hasMoneyValue(props.amountOriginal));
const effectiveEur = computed<MoneyInput>(() => {
  if (hasMoneyValue(props.amountEur)) return props.amountEur;
  if (code.value === 'EUR' && hasOriginal.value) return props.amountOriginal;
  return null;
});
const hasEur = computed(() => hasMoneyValue(effectiveEur.value));
const primaryText = computed(() => {
  if (props.amortization) return eur(props.amortizationAmountEur, locale.value);
  return hasEur.value ? eur(effectiveEur.value, locale.value) : '—';
});
const showRate = computed(
  () => !props.amortization && isForeign.value && hasEur.value && Boolean(props.fxRate?.rate),
);
const noteText = computed(() => {
  if (props.amortization) return t('expense.quarterAmount');
  if (hasEur.value) return '';
  if (props.missingHint === 'posting') {
    return isForeign.value ? t('expense.fxUnconfirmed') : t('review.noEurAmount');
  }
  if (isForeign.value && hasOriginal.value) return t('expense.fxUnconfirmed');
  if (!hasOriginal.value && props.missingHint !== 'none') return t('expense.missing');
  return '';
});
</script>

<template>
  <div class="amount-eur-stack">
    <strong v-if="emphasize">{{ primaryText }}</strong
    ><span v-else>{{ primaryText }}</span>
    <span v-if="showRate" class="fx-rate-note">
      <FxRateTrigger
        :fx="fxRate!"
        :original-amount="amountOriginal"
        :original-currency="code"
        :eur-amount="amountEur"
      />
    </span>
    <small v-else-if="noteText" class="expense-note">{{ noteText }}</small>
  </div>
</template>

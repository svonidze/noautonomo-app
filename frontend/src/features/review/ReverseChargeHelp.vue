<script setup lang="ts">
import { useLocale } from '../../vue/locale.ts';

const { t } = useLocale();
</script>

<template>
  <details class="reverse-charge-help">
    <summary>{{ t('fields.reverseCharge') }}</summary>
    <p>{{ t('workflow.reverseChargeExplanation') }}</p>
  </details>
</template>

<style scoped>
.reverse-charge-help {
  margin-block: 0.5rem;
  max-inline-size: 65ch;
}
.reverse-charge-help summary {
  cursor: pointer;
}
.reverse-charge-help p {
  margin-block: 0.375rem 0;
}
</style>

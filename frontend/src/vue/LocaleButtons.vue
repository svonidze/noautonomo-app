<script setup lang="ts">
import type { LocaleSpec } from '../core/i18n.ts';
import { useLocale } from './locale.ts';
defineProps<{ locales: readonly LocaleSpec[] }>();
const emit = defineEmits<{ change: [code: string] }>();
const { t, locale } = useLocale();
</script>
<template>
  <div class="locale-control" role="group" :aria-label="t('locale.aria')">
    <button
      v-for="item in locales"
      :key="item.code"
      type="button"
      :data-locale="item.code"
      :class="{ active: locale === item.code }"
      :aria-pressed="locale === item.code"
      @click="emit('change', item.code)"
    >
      {{ item.code.toUpperCase() }}
    </button>
  </div>
</template>

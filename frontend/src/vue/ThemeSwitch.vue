<script setup lang="ts">
import InterfaceIcon from './InterfaceIcon.vue';
import { useLocale } from './locale.ts';
import { darkTheme, setDarkTheme } from './theme.ts';
const { t } = useLocale();
</script>

<template>
  <div class="theme-switch" role="group" :aria-label="t('settings.form.theme')">
    <button
      type="button"
      :aria-pressed="!darkTheme"
      :aria-label="t('settings.form.lightTheme')"
      :title="t('settings.form.lightTheme')"
      @click="setDarkTheme(false)"
    >
      <InterfaceIcon name="sun" />
    </button>
    <button
      type="button"
      :aria-pressed="darkTheme"
      :aria-label="t('settings.form.darkTheme')"
      :title="t('settings.form.darkTheme')"
      @click="setDarkTheme(true)"
    >
      <InterfaceIcon name="moon" />
    </button>
  </div>
</template>

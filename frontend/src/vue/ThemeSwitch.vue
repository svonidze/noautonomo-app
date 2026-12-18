<script setup lang="ts">
import { useLocale } from './locale.ts';
import { darkTheme, toggleTheme } from './theme.ts';
const { t } = useLocale();
</script>

<template>
  <label class="theme-switch">
    <input type="checkbox" role="switch" :checked="darkTheme" @change="toggleTheme" />
    {{ t('settings.form.darkTheme') }}
  </label>
</template>

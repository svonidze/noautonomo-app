import { readonly, ref } from 'vue';

const key = 'autonomo.ui.theme';
const dark = ref(false);
export const darkTheme = readonly(dark);

function apply(enabled: boolean) {
  dark.value = enabled;
  document.documentElement.dataset.theme = enabled ? 'dark' : 'light';
}

export function initializeTheme() {
  try {
    apply(localStorage.getItem(key) === 'dark');
  } catch {
    apply(false);
  }
}

export function setDarkTheme(enabled: boolean) {
  if (enabled === dark.value) return;
  apply(enabled);
  try {
    localStorage.setItem(key, dark.value ? 'dark' : 'light');
  } catch {
    // The preference still applies while this page is open.
  }
}

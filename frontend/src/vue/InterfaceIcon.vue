<script lang="ts">
const paths = {
  dashboard: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  calendar:
    'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z M7 3v4 M17 3v4 M3 10h18 M8 15h2',
  income: 'M4 17l6-6 4 4 7-9 M14 6h7v7',
  expenses: 'M4 7l6 6 4-4 7 9 M14 18h7v-7',
  review: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6',
  assets: 'M12 2l9 5v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5',
  taxes: 'M5 19L19 5 M10 7a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M20 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  contacts:
    'M13 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M2 20v-1a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v1 M17 4a4 4 0 0 1 0 8 M19 15a4 4 0 0 1 3 4v1',
  'government-cases': 'M3 9h18l-9-6z M5 12v6 M12 12v6 M19 12v6 M2 21h20',
  'aeat-documents': 'M5 3h9l5 5v13H5z M14 3v5h5 M9 12h6 M9 16h6',
  settings:
    'M10 2h4l.6 2.5 1.8.8L18.6 4l1.4 1.4-1.3 2.2.8 1.8L22 10v4l-2.5.6-.8 1.8 1.3 2.2-1.4 1.4-2.2-1.3-1.8.8L14 22h-4l-.6-2.5-1.8-.8L5.4 20 4 18.6l1.3-2.2-.8-1.8L2 14v-4l2.5-.6.8-1.8L4 5.4 5.4 4l2.2 1.3 1.8-.8z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
  sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5L19 19 M5 19l1.5-1.5 M17.5 6.5L19 5',
  moon: 'M21 13a9 9 0 1 1-10-10 7.5 7.5 0 0 0 10 10z',
  collapse: 'M3 4h18v16H3z M9 4v16 M16 9l-3 3 3 3',
  expand: 'M3 4h18v16H3z M9 4v16 M14 9l3 3-3 3',
};
</script>
<script setup lang="ts">
defineProps<{ name: keyof typeof paths }>();
</script>
<template>
  <svg
    aria-hidden="true"
    width="20"
    height="20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
  >
    <path :d="paths[name]" />
  </svg>
</template>

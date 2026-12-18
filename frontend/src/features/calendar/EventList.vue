<script setup lang="ts">
import { computed } from 'vue';
import { useLocale } from '../../vue/locale.ts';
import { formatMessage } from '../../core/i18n.ts';
import { formatDateText, formatPeriod } from '../../core/format.ts';
import { eventMoney, tone, type CalendarEvent } from './model.ts';

const props = defineProps<{ events: CalendarEvent[]; sortable?: boolean; reverse?: boolean }>();
defineEmits<{ open: [value: CalendarEvent]; sort: [] }>();
const { locale, t } = useLocale();
const rows = computed(() => (props.reverse ? [...props.events].reverse() : props.events));
</script>
<template>
  <p v-if="!rows.length" class="cal-muted">{{ t('calendar.empty') }}</p>
  <div v-else class="cal-list">
    <div class="cal-columns cal-head">
      <button v-if="sortable" type="button" @click="$emit('sort')">
        {{ t('calendar.date') }} {{ reverse ? '↓' : '↑' }}
      </button>
      <span v-else>{{ t('calendar.date') }}</span
      ><span>{{ t('calendar.event') }}</span
      ><span>{{ t('calendar.status') }}</span
      ><span>{{ t('calendar.amount') }}</span>
    </div>
    <button
      v-for="e in rows"
      :key="e.id"
      type="button"
      class="cal-columns cal-row"
      :class="tone(e)"
      @click="$emit('open', e)"
    >
      <span>{{ e.date ? formatDateText(e.date, locale) : t('calendar.noDate') }}</span>
      <span
        ><strong
          >{{ formatMessage('calendar.kind.' + e.kind, {}, locale) }}
          {{ e.form ? ' · Modelo ' + e.form : '' }}</strong
        >
        <small>{{
          [e.title, e.number, e.period && formatPeriod(e.period, locale)]
            .filter(Boolean)
            .join(' · ')
        }}</small></span
      >
      <span
        >{{ formatMessage('calendar.state.' + e.status, {}, locale)
        }}<small v-if="e.estimate">{{ t('calendar.state.estimate') }}</small></span
      >
      <strong
        >{{ e.flow === 'out' ? '−' : e.flow === 'in' ? '+' : ''
        }}{{
          eventMoney(e, locale) || (e.flow === 'due' ? t('calendar.unknownAmount') : '')
        }}</strong
      >
    </button>
  </div>
</template>

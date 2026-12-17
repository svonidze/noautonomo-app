<script setup lang="ts">
import { computed, ref, shallowRef, onBeforeUnmount } from 'vue';
import { useLocale } from '../../vue/locale.ts';
import { formatMessage, localeTag } from '../../core/i18n.ts';
import { eur, formatDateText, formatPeriod } from '../../core/format.ts';
import { followSpaLink, type ViewServices } from '../../vue/services.ts';
import {
  eventMoney,
  modes,
  filters,
  categories,
  type Mode,
  type CalendarData,
  type CalendarEvent,
  asDate,
  shift,
  range,
  valid,
  localToday,
  addMonths,
  monthGrid,
  tone,
  net,
  finished,
  link,
} from './model.ts';
import EventList from './EventList.vue';
import './calendar.css';

const { context } = defineProps<{
  context: {
    services: ViewServices;
    query: URLSearchParams;
    settled: () => void;
    replacePresentation: (url: string) => Promise<void>;
  };
}>();
const { locale, t } = useLocale();
const label = (key: string) => formatMessage('calendar.' + key, {}, locale.value);
const query = context.query;
const mode = modes.find((m) => m === query.get('view')) || 'month';
const anchor = query.get('date');
const selected = ref(valid(anchor) ? anchor : localToday());
const first = query.get('from'),
  until = query.get('to');
const interval =
  mode === 'list' &&
  valid(first) &&
  valid(until) &&
  first < until &&
  +asDate(until) - +asDate(first) <= 3660 * 86400000
    ? { from: first, to: until }
    : range(selected.value, mode);
const { from, to } = interval;
if (selected.value < from || selected.value >= to) selected.value = from;
const start = ref(from),
  end = ref(shift(to, -1));
const category = ref(categories.find((c) => c === query.get('category')) || 'all');
const filter = ref(filters.find((f) => f === query.get('status')) || 'all');
const search = ref(query.get('q') || '');
const reverse = ref(query.get('sort') === 'desc');
const data = shallowRef<CalendarData>();
const failed = ref(false);
const detail = shallowRef<CalendarEvent>();
const dialog = ref<HTMLDialogElement>();
const focus = ref<'7' | '30' | 'attention' | ''>('');
const today = computed(() => data.value?.today || localToday());
let active = true;
onBeforeUnmount(() => {
  active = false;
});
async function load() {
  failed.value = false;
  try {
    const result = (await context.services.request(
      '/api/calendar?' + new URLSearchParams({ from, to }),
    )) as CalendarData;
    if (active) data.value = result;
  } catch {
    if (active) failed.value = true;
  } finally {
    if (active) context.settled();
  }
}
function url(view: Mode, date: string, span = range(date, view)) {
  const params = new URLSearchParams({ view, date, ...span });
  if (category.value !== 'all') params.set('category', category.value);
  if (filter.value !== 'all') params.set('status', filter.value);
  if (search.value) params.set('q', search.value);
  if (reverse.value) params.set('sort', 'desc');
  return '/calendar?' + params;
}
function remember() {
  void context.replacePresentation(url(mode, selected.value, interval));
}
function go(
  view: Mode,
  date = selected.value,
  span = view === 'list' ? interval : range(date, view),
) {
  if (!valid(date)) return;
  context.services.navigate(url(view, date, span));
}
function jump(event: Event) {
  const date = (event.target as HTMLInputElement).value;
  if (valid(date)) go(mode, date, range(date, mode));
}
function move(step: number) {
  if (mode === 'list') {
    const d = (step * (+asDate(to) - +asDate(from))) / 86400000;
    go(mode, shift(selected.value, d), { from: shift(from, d), to: shift(to, d) });
  } else if (mode === 'day' || mode === 'week')
    go(mode, shift(selected.value, step * (mode === 'day' ? 1 : 7)));
  else go(mode, addMonths(selected.value, step * (mode === 'quarter' ? 3 : 1)));
}
const rangeValid = computed(
  () =>
    valid(start.value) &&
    valid(end.value) &&
    start.value <= end.value &&
    +asDate(end.value) - +asDate(start.value) < 3660 * 86400000,
);
function apply() {
  if (rangeValid.value) go('list', start.value, { from: start.value, to: shift(end.value, 1) });
}
function open(event: CalendarEvent) {
  detail.value = event;
  dialog.value?.showModal();
}
function dayText(day: string, options: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat(localeTag(locale.value), { timeZone: 'UTC', ...options }).format(
    asDate(day),
  );
}
const monthName = (day: string) => dayText(day, { month: 'long', year: 'numeric' });
const heading = computed(() => {
  if (mode === 'month') return monthName(from);
  if (mode === 'quarter')
    return formatPeriod(
      from.slice(0, 4) + '-Q' + (Math.floor(asDate(from).getUTCMonth() / 3) + 1),
      locale.value,
    );
  if (mode === 'day') return dayText(from, { dateStyle: 'full' });
  return [from, shift(to, -1)].map((d) => formatDateText(d, locale.value)).join(' – ');
});
const visible = computed(() =>
  (data.value?.events || []).filter((e) => {
    if (category.value !== 'all' && category.value !== e.category) return false;
    if (
      filter.value === 'upcoming' &&
      (!e.date || e.date < today.value || finished(e) || e.category === 'documents')
    )
      return false;
    if (filter.value === 'completed' && !finished(e)) return false;
    if (filter.value === 'attention' && !e.attention && e.status !== 'verify') return false;
    if (filter.value === 'unpaidDocs' && e.status !== 'unknownDate') return false;
    return [e.date, label('kind.' + e.kind), e.title, e.form, e.number, e.period, e.description]
      .join(' ')
      .toLowerCase()
      .includes(search.value.trim().toLowerCase());
  }),
);
const days = computed(() => {
  const map = new Map<string, CalendarEvent[]>();
  for (const e of visible.value)
    if (e.date) {
      if (!map.has(e.date)) map.set(e.date, []);
      map.get(e.date)!.push(e);
    }
  return map;
});
const events = (date: string) => days.value.get(date) || [];
const months = Array.from({ length: mode === 'quarter' ? 3 : 1 }, (_, i) => addMonths(from, i));
const weekday = computed(() =>
  Array.from({ length: 7 }, (_, i) => dayText(shift('2026-01-05', i), { weekday: 'short' })),
);
function balance(items: CalendarEvent[]) {
  const n = net(items);
  return (
    (n.present ? (n.value > 0 ? '+' : '') + eur(n.value / 100, locale.value) : '') +
    (n.missing ? ' *' : '')
  );
}
function horizon(n: number) {
  return (data.value?.upcoming || []).filter((e) => e.date && e.date < shift(today.value, n));
}
function reserve(n: number) {
  const due = horizon(n).filter((e) => e.flow === 'due');
  const value = due.reduce((sum, e) => sum + (e.amount_minor ?? 0), 0);
  const unknown = due.filter((e) => e.amount_minor === null).length;
  return (
    (due.length > unknown ? eur(value / 100, locale.value) : '') +
    (unknown ? (due.length > unknown ? ' · ' : '') + t('calendar.missing', { count: unknown }) : '')
  );
}
function pick(date: string) {
  selected.value = date;
  remember();
}
function tones(items: CalendarEvent[]) {
  return [...new Set(items.map(tone))];
}
remember();
void load();
</script>
<template>
  <section class="financial-calendar">
    <div class="cal-bar">
      <div class="cal-switch">
        <button
          v-for="m in modes"
          :key="m"
          :data-mode="m"
          :aria-pressed="mode === m"
          @click="go(m)"
        >
          {{ label(m) }}
        </button>
      </div>
      <div class="cal-step">
        <input
          v-if="mode !== 'list'"
          type="date"
          :value="selected"
          :aria-label="t('calendar.date')"
          @change="jump"
        />
        <button :aria-label="t('calendar.prev')" @click="move(-1)">‹</button>
        <button @click="go(mode, today, range(today, mode))">{{ t('calendar.today') }}</button>
        <button :aria-label="t('calendar.next')" @click="move(1)">›</button>
      </div>
    </div>
    <div v-if="failed" role="alert">
      {{ t('common.loadFailed') }}
      <button class="secondary-button" @click="load">{{ t('common.retry') }}</button>
    </div>
    <p v-else-if="!data" role="status">{{ t('common.loading') }}</p>
    <template v-else>
      <div class="cal-stats">
        <div v-for="key in ['in_minor', 'out_minor', 'net_minor', 'due_minor'] as const" :key="key">
          <span>{{ label(key) }}</span>
          <strong>{{
            key === 'due_minor' && data.totals.unknown_due && !data.totals.due_minor
              ? t('calendar.unknownAmount')
              : eur(data.totals[key] / 100, locale)
          }}</strong>
          <small v-if="key === 'due_minor' && data.totals.unknown_due">{{
            t('calendar.missing', { count: data.totals.unknown_due })
          }}</small>
        </div>
      </div>
      <small v-if="data.events.some((e) => e.estimate)">{{ t('calendar.estimatedTotal') }}</small>
      <small v-if="data.totals.missing_fx"
        >* {{ t('calendar.fx', { count: data.totals.missing_fx }) }}</small
      >
      <div class="cal-alerts">
        <button
          v-for="n in ['7', '30', 'attention'] as const"
          :key="n"
          :aria-expanded="focus === n"
          @click="focus = focus === n ? '' : n"
        >
          <strong
            >{{ label(n === 'attention' ? n : 'next' + n) }} ·
            {{ n === 'attention' ? data.attention.length : horizon(+n).length }}</strong
          >
          <span v-if="n !== 'attention'">{{ reserve(+n) }}</span
          ><span aria-hidden="true">{{ focus === n ? '−' : '+' }}</span>
        </button>
      </div>
      <EventList
        v-if="focus"
        :events="focus === 'attention' ? data.attention : horizon(+focus)"
        @open="open"
      />
      <div v-if="data.missing_years.length" class="cal-alert">
        {{ t('calendar.noCalendar', { years: data.missing_years.join(', ') }) }}
      </div>
      <div class="cal-panel">
        <div class="cal-bar">
          <h2>{{ heading }}</h2>
          <div class="cal-fields">
            <input
              v-if="mode === 'list'"
              v-model="search"
              type="search"
              :placeholder="t('calendar.search')"
              :aria-label="t('calendar.search')"
              @input="remember"
            />
            <select v-model="category" :aria-label="t('calendar.category')" @change="remember">
              <option value="all">{{ t('calendar.every') }}</option>
              <option v-for="item in categories" :key="item" :value="item">
                {{ label('category.' + item) }}
              </option>
            </select>
            <select v-model="filter" :aria-label="t('calendar.status')" @change="remember">
              <option v-for="item in filters" :key="item" :value="item">
                {{ label('filter.' + item) }}
              </option>
            </select>
          </div>
        </div>
        <form v-if="mode === 'list'" class="cal-fields" @submit.prevent="apply">
          <label>{{ t('calendar.from') }} <input v-model="start" type="date" required /></label>
          <label>{{ t('calendar.to') }} <input v-model="end" type="date" required /></label>
          <button class="secondary-button" :disabled="!rangeValid">
            {{ t('calendar.apply') }}
          </button>
          <small v-if="!rangeValid">{{ t('calendar.badRange') }}</small>
        </form>
        <p v-if="search && mode !== 'list'">
          {{ t('calendar.search') }} · {{ search }}
          <button
            class="secondary-button"
            @click="
              search = '';
              remember();
            "
          >
            {{ t('calendar.reset') }}
          </button>
        </p>
        <div
          v-if="mode === 'quarter' || mode === 'month'"
          class="cal-months"
          :class="{ compact: mode === 'quarter' }"
        >
          <section v-for="month in months" :key="month">
            <button
              v-if="mode === 'quarter'"
              class="cal-month-name"
              @click="go('month', selected.startsWith(month.slice(0, 7)) ? selected : month)"
            >
              {{ monthName(month) }}
              <small>{{
                balance(visible.filter((e) => e.date?.startsWith(month.slice(0, 7))))
              }}</small>
            </button>
            <div class="cal-grid">
              <span v-for="name in weekday" :key="name" class="cal-weekday">{{ name }}</span>
              <template v-for="date in monthGrid(month)" :key="date">
                <div v-if="date.slice(0, 7) !== month.slice(0, 7)" class="cal-blank"></div>
                <div
                  v-else
                  class="cal-cell"
                  :class="{ chosen: date === selected, current: date === today }"
                >
                  <button
                    class="cal-day"
                    :data-day="date"
                    :aria-pressed="selected === date"
                    :aria-label="formatDateText(date, locale) + ' · ' + events(date).length"
                    @click="pick(date)"
                  >
                    <span>{{ +date.slice(-2) }}</span>
                    <small v-if="events(date).length" class="cal-count">{{
                      events(date).length
                    }}</small>
                    <span class="cal-dots"
                      ><i v-for="color in tones(events(date))" :key="color" :class="color"></i
                    ></span>
                  </button>
                  <div v-if="mode === 'month'" class="cal-preview">
                    <button
                      v-for="e in events(date).slice(0, 2)"
                      :key="e.id"
                      :class="tone(e)"
                      @click="open(e)"
                    >
                      {{ e.form ? e.form + ' · ' : '' }}{{ label('kind.' + e.kind)
                      }}<strong v-if="e.flow && e.amount_minor != null">{{
                        (e.flow === 'out' ? '−' : '') + eventMoney(e, locale)
                      }}</strong>
                    </button>
                    <button v-if="events(date).length > 2" @click="pick(date)">
                      {{ t('calendar.more', { count: events(date).length - 2 }) }}
                    </button>
                  </div>
                </div>
              </template>
            </div>
          </section>
        </div>
        <div v-else-if="mode === 'week'" class="cal-week">
          <button
            v-for="n in 7"
            :key="n"
            :aria-pressed="selected === shift(from, n - 1)"
            @click="pick(shift(from, n - 1))"
          >
            <strong>{{ weekday[n - 1] }} {{ +shift(from, n - 1).slice(-2) }}</strong>
            <small>{{ events(shift(from, n - 1)).length }}</small>
            <span>{{ balance(events(shift(from, n - 1))) }}</span>
          </button>
        </div>
        <div v-if="mode === 'month' || mode === 'quarter'" class="cal-legend">
          <span
            v-for="(key, color) in {
              positive: 'category.income',
              negative: 'category.expense',
              tax: 'category.tax',
              warning: 'kind.pay',
              neutral: 'other',
            }"
            :class="color"
            :key="color"
            >{{ label(key) }}</span
          >
        </div>
        <div v-if="!['list', 'day'].includes(mode)" class="cal-bar cal-selected">
          <h3>{{ formatDateText(selected, locale) }} {{ balance(events(selected)) }}</h3>
          <button class="secondary-button" @click="go('day')">{{ t('calendar.openDay') }}</button>
        </div>
        <EventList
          :events="mode === 'list' || mode === 'week' ? visible : events(selected)"
          :sortable="mode === 'list'"
          :reverse="mode === 'list' && reverse"
          @sort="
            reverse = !reverse;
            remember();
          "
          @open="open"
        />
      </div>
      <p class="cal-muted">{{ t('calendar.note') }}</p>
    </template>
    <dialog ref="dialog" class="cal-detail" aria-labelledby="cal-detail-title">
      <template v-if="detail">
        <div class="cal-bar">
          <h2 id="cal-detail-title">
            {{ label('kind.' + detail.kind) }} {{ detail.form ? ' · Modelo ' + detail.form : '' }}
          </h2>
          <button class="secondary-button" @click="dialog?.close()">{{ t('common.close') }}</button>
        </div>
        <p>
          {{ detail.date ? formatDateText(detail.date, locale) : t('calendar.noDate') }} ·
          {{ label('state.' + detail.status) }}
        </p>
        <strong v-if="detail.amount_minor != null"
          >{{ eventMoney(detail, locale) }}
          {{ detail.estimate ? t('calendar.state.estimate') : '' }}</strong
        >
        <p v-else-if="detail.flow === 'due'">{{ t('calendar.unknownAmount') }}</p>
        <p v-if="detail.overpaid">
          {{ t('calendar.state.overpaid') }} · {{ eur(detail.overpaid / 100, locale) }}
        </p>
        <p v-if="detail.period">{{ formatPeriod(detail.period, locale) }}</p>
        <p v-if="detail.title || detail.number">{{ detail.title }} {{ detail.number }}</p>
        <p v-if="detail.description">{{ detail.description }}</p>
        <p v-if="detail.applicability === 'unknown'">{{ t('calendar.applicability') }}</p>
        <p v-if="detail.official">
          {{ t('calendar.conflict') }} {{ formatDateText(detail.official, locale) }}
        </p>
        <p v-if="detail.kind === 'cutoff'">{{ t('calendar.cutoffHint') }}</p>
        <p v-if="detail.category === 'reta' && detail.status === 'estimate'">
          {{ t('calendar.retaHint') }}
        </p>
        <p v-if="detail.flow === 'in' || detail.flow === 'out'">{{ t('calendar.paymentBasis') }}</p>
        <p v-else-if="detail.category === 'documents'">{{ t('calendar.documentBasis') }}</p>
        <p v-if="detail.source">
          <a :href="detail.source" target="_blank" rel="noreferrer">{{ t('calendar.source') }}</a>
          <small v-if="detail.checked"
            >{{ t('calendar.checked') }} {{ formatDateText(detail.checked, locale) }}</small
          >
        </p>
        <p v-if="link(detail)">
          <a :href="link(detail)" @click="followSpaLink($event, context.services.navigate)">{{
            t('calendar.open')
          }}</a>
        </p>
        <p v-if="detail.content || detail.document">
          <a
            :href="detail.content || '/api/document/' + detail.document + '/content'"
            target="_blank"
            rel="noreferrer"
            >{{ t('common.openDocument') }}</a
          >
        </p>
      </template>
    </dialog>
  </section>
</template>

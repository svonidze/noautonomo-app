<script setup lang="ts">
import { onMounted, ref, computed } from 'vue';
import { useLocale } from '../../vue/locale.ts';
import { localeTag, formatMessage } from '../../core/i18n.ts';
import { ApiError } from '../../core/http.ts';
import type { ViewServices } from '../../vue/services.ts';

interface Status {
  configured: boolean;
  enabled: boolean;
  last_success: string | null;
  list: string;
  result: string;
  linked: number;
  pending: number;
  conflicts: number;
}
interface Item {
  key: string;
  title: string;
  due: string | null;
  operation: string;
  reason: string;
  revision: number;
  candidates: { id: string; title: string; due: string; status: string }[];
}
interface Report {
  items: Item[];
  counts: Record<string, number>;
}
const props = defineProps<{ services: ViewServices }>();
const { t, locale } = useLocale();
const label = (key: string) => formatMessage(key, {}, locale.value);
const status = ref<Status>();
const report = ref<Report>();
const pending = ref(false);
const error = ref('');
const selected = ref<Record<string, string>>({});
const conflicts = computed(
  () => report.value?.items.filter((row) => row.operation === 'conflict') || [],
);
const changes = computed(
  () =>
    report.value?.items.filter(
      (row) => !['unchanged', 'ignore', 'conflict'].includes(row.operation),
    ) || [],
);
const updated = computed(() =>
  status.value?.last_success
    ? new Intl.DateTimeFormat(localeTag(locale.value), {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'Europe/Madrid',
      }).format(new Date(status.value.last_success))
    : t('tasks.never'),
);
async function run(operation: string, body: Record<string, unknown> = {}) {
  if (pending.value) return;
  pending.value = true;
  error.value = '';
  const post = async (path: string, payload: Record<string, unknown>) =>
    (await props.services.request('/api/google-tasks/' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })) as Report;
  try {
    if (operation !== 'status') {
      if (operation !== 'preview') await post(operation, body);
      report.value = await post('preview', {});
    }
    status.value = (await props.services.request('/api/google-tasks/status')) as Status;
  } catch (e) {
    error.value =
      e instanceof ApiError && e.code === 'google_tasks_authorization'
        ? 'tasks.auth'
        : 'tasks.failed';
    report.value = undefined;
  } finally {
    pending.value = false;
  }
}
function resolve(row: Item, choice: string) {
  if (!window.confirm(t('tasks.confirm', { title: row.title, choice: label('tasks.' + choice) })))
    return;
  void run('resolve', {
    key: row.key,
    revision: row.revision,
    choice,
    task_id: selected.value[row.key],
  });
}
onMounted(() => void run('status'));
</script>
<template>
  <section class="settings-panel task-settings" aria-labelledby="google-tasks-title">
    <h2 id="google-tasks-title">{{ t('tasks.title') }}</h2>
    <p v-if="error" role="alert" class="settings-warning">{{ label(error) }}</p>
    <p v-if="pending" role="status">{{ t('tasks.busy') }}</p>
    <p v-if="status && !status.configured" class="settings-hint">{{ t('tasks.off') }}</p>
    <template v-if="status?.configured">
      <strong>{{ status.list }}</strong>
      <p class="settings-hint">{{ t(status.enabled ? 'tasks.enabled' : 'tasks.previewOnly') }}</p>
      <p>{{ t('tasks.last', { date: updated }) }}</p>
      <p v-if="status.result === 'authorization'" class="settings-warning">{{ t('tasks.auth') }}</p>
      <p v-else-if="!['ok', 'never', 'running'].includes(status.result)" class="settings-warning">
        {{ t('tasks.failed') }}
      </p>
      <p>
        {{
          t('tasks.counts', {
            linked: status.linked,
            pending: status.pending,
            conflicts: status.conflicts,
          })
        }}
      </p>
      <div class="task-buttons">
        <button type="button" class="secondary-button" :disabled="pending" @click="run('preview')">
          {{ t('tasks.preview') }}
        </button>
        <button
          type="button"
          class="primary-button"
          :disabled="pending || !status.enabled || !report"
          @click="run('sync')"
        >
          {{ t('tasks.sync') }}
        </button>
      </div>
      <template v-if="report">
        <h3>{{ t('tasks.proposed', { count: changes.length }) }}</h3>
        <div class="settings-runs">
          <article v-for="row in conflicts" :key="row.key" class="settings-run">
            <strong>{{ row.title }}</strong>
            <p>{{ label('tasks.reason.' + row.reason) }}</p>
            <template v-if="status.enabled && row.revision">
              <label
                >{{ t('tasks.existing') }}
                <select v-if="row.candidates.length" v-model="selected[row.key]">
                  <option v-for="option in row.candidates" :key="option.id" :value="option.id">
                    {{ option.title }} · {{ option.due }} ·
                    {{ t(option.status === 'completed' ? 'tasks.closed' : 'tasks.open') }}
                  </option>
                </select>
                <input v-else v-model.trim="selected[row.key]" type="text" autocomplete="off" />
              </label>
              <div class="task-buttons">
                <button
                  v-for="choice in ['keep', 'restore', 'bind']"
                  :key="choice"
                  type="button"
                  class="secondary-button"
                  :disabled="pending || (choice === 'bind' && !selected[row.key])"
                  @click="resolve(row, choice)"
                >
                  {{ label('tasks.' + choice) }}
                </button>
              </div>
            </template>
          </article>
        </div>
        <details v-if="changes.length">
          <summary>{{ t('tasks.details') }}</summary>
          <ul>
            <li v-for="row in changes" :key="row.key">
              {{ label('tasks.operation.' + row.operation) }} · {{ row.title }} {{ row.due }}
            </li>
          </ul>
        </details>
      </template>
    </template>
    <button
      v-if="error"
      type="button"
      class="secondary-button"
      :disabled="pending"
      @click="run('status')"
    >
      {{ t('settings.form.reload') }}
    </button>
  </section>
</template>
<style scoped>
.task-settings {
  grid-column: 1/-1;
  overflow-wrap: anywhere;
}
.task-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
details {
  margin-top: 16px;
}
summary {
  cursor: pointer;
}
li {
  margin: 8px 0;
}
</style>

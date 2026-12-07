<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useId } from 'vue';
import { useLocale } from '../vue/locale.ts';
import { eur, formatDateText, formatDateTime } from '../core/format.ts';
import {
  computeInverseRate,
  formatFxNumberShort,
  formatFxRateExact,
  formatFxRateShort,
  formatOriginalMoney,
  fxProvenanceLabel,
  fxSourceLabel,
  hasMoneyValue,
  isSafeHttpUrl,
  type FxRateDetail,
  type MoneyInput,
} from '../core/fx.ts';

const props = defineProps<{
  fx: FxRateDetail;
  originalAmount?: MoneyInput;
  originalCurrency?: string | null;
  eurAmount?: MoneyInput;
}>();

const { locale, t } = useLocale();
const titleId = `fx-details-title-${useId()}`;
const open = ref(false);
const dialog = ref<HTMLDialogElement>();
let pressedOutside = false;

const supportsClosedBy =
  typeof HTMLDialogElement !== 'undefined' && 'closedBy' in HTMLDialogElement.prototype;

const shortLabel = computed(() => formatFxRateShort(props.fx, locale.value));
const exactLabel = computed(() => formatFxRateExact(props.fx, locale.value));
const inverseValue = computed(() => {
  const inverse = computeInverseRate(props.fx.rate, locale.value);
  if (!inverse) return null;
  return t('fx.inverseRateValue', {
    quote: (props.fx.quote_currency || 'EUR').toUpperCase(),
    base: props.fx.base_currency.toUpperCase(),
    rate: inverse,
  });
});
const ariaLabel = computed(() =>
  t('fx.openDetailsAria', {
    base: props.fx.base_currency.toUpperCase(),
    quote: (props.fx.quote_currency || 'EUR').toUpperCase(),
    rate: formatFxNumberShort(props.fx.rate, locale.value),
  }),
);
const conversionText = computed(() => {
  const currency = props.originalCurrency || props.fx.base_currency;
  if (!hasMoneyValue(props.originalAmount) || !hasMoneyValue(props.eurAmount)) return '';
  return `${formatOriginalMoney(props.originalAmount, currency, locale.value)} → ${eur(props.eurAmount, locale.value)}`;
});
const referenceIsUrl = computed(() => isSafeHttpUrl(props.fx.source_reference));
const hasTechnical = computed(() =>
  Boolean(
    props.fx.fx_rate_id ||
    props.fx.rule_version_id ||
    props.fx.raw_observation ||
    props.fx.raw_observation_hash,
  ),
);

async function show() {
  open.value = true;
  await nextTick();
  const node = dialog.value;
  if (!node) return;
  if (typeof node.showModal === 'function') {
    if (!node.open) node.showModal();
  } else {
    node.setAttribute('open', '');
  }
}

function requestClose() {
  const node = dialog.value;
  if (!node) {
    open.value = false;
    return;
  }
  if (typeof node.close === 'function' && node.open) {
    node.close();
  } else {
    node.removeAttribute('open');
    open.value = false;
  }
}

function handleClose() {
  open.value = false;
}

function outside(event: PointerEvent, node: HTMLDialogElement) {
  const rect = node.getBoundingClientRect();
  return (
    event.clientX < rect.left ||
    event.clientX > rect.right ||
    event.clientY < rect.top ||
    event.clientY > rect.bottom
  );
}

function onPointerDown(event: PointerEvent) {
  if (supportsClosedBy || !dialog.value) return;
  pressedOutside = outside(event, dialog.value);
}

function onPointerUp(event: PointerEvent) {
  if (supportsClosedBy || !dialog.value) return;
  const shouldClose = pressedOutside && outside(event, dialog.value);
  pressedOutside = false;
  if (shouldClose) requestClose();
}

onBeforeUnmount(() => {
  if (dialog.value?.open && typeof dialog.value.close === 'function') dialog.value.close();
});
</script>

<template>
  <button
    type="button"
    class="text-button fx-rate-button"
    aria-haspopup="dialog"
    :aria-label="ariaLabel"
    @click="show"
  >
    {{ shortLabel }}
  </button>
  <Teleport to="body">
    <dialog
      v-if="open"
      ref="dialog"
      class="intake-dialog fx-details-dialog"
      closedby="any"
      :aria-labelledby="titleId"
      data-vue-owned
      data-fx-details-dialog
      @close="handleClose"
      @pointerdown="onPointerDown"
      @pointerup="onPointerUp"
    >
      <div class="fx-details-content">
        <header class="dialog-header">
          <h2 :id="titleId">{{ t('fx.detailsTitle') }}</h2>
          <button
            type="button"
            class="icon-button"
            autofocus
            :aria-label="t('common.close')"
            @click="requestClose"
          >
            ×
          </button>
        </header>
        <div class="fx-details-body">
          <p v-if="conversionText" class="fx-conversion-summary">
            <span class="fx-conversion-label">{{ t('fx.conversion') }}</span>
            <strong>{{ conversionText }}</strong>
          </p>
          <dl class="review-facts-list">
            <div>
              <dt>{{ t('fx.exactRate') }}</dt>
              <dd class="fx-numeric">{{ exactLabel }}</dd>
            </div>
            <div v-if="inverseValue">
              <dt>{{ t('fx.inverseRate') }}</dt>
              <dd class="fx-numeric">{{ inverseValue }}</dd>
            </div>
            <div v-if="fx.rate_date">
              <dt>{{ t('fields.fxRateDate') }}</dt>
              <dd>{{ formatDateText(fx.rate_date, locale) }}</dd>
            </div>
            <div v-if="fx.rate_source">
              <dt>{{ t('fields.fxRateSource') }}</dt>
              <dd>{{ fxSourceLabel(fx.rate_source, locale) }}</dd>
            </div>
            <div v-if="fx.provenance_kind">
              <dt>{{ t('fx.provenanceKind') }}</dt>
              <dd>{{ fxProvenanceLabel(fx.provenance_kind, locale) }}</dd>
            </div>
            <div v-if="fx.source_reference">
              <dt>{{ t('fx.sourceReference') }}</dt>
              <dd>
                <a
                  v-if="referenceIsUrl"
                  :href="fx.source_reference.trim()"
                  target="_blank"
                  rel="noreferrer"
                  >{{ fx.source_reference.trim() }}</a
                ><template v-else>{{ fx.source_reference }}</template>
              </dd>
            </div>
            <div v-if="fx.verified_at">
              <dt>{{ t('fx.verifiedAt') }}</dt>
              <dd>{{ formatDateTime(fx.verified_at, locale) }}</dd>
            </div>
          </dl>
          <details v-if="hasTechnical" class="fx-technical-details">
            <summary>{{ t('fx.technicalDetails') }}</summary>
            <dl class="review-facts-list">
              <div v-if="fx.fx_rate_id">
                <dt>{{ t('fx.rateId') }}</dt>
                <dd>
                  <code>{{ fx.fx_rate_id }}</code>
                </dd>
              </div>
              <div v-if="fx.rule_version_id">
                <dt>{{ t('fx.ruleVersion') }}</dt>
                <dd>
                  <code>{{ fx.rule_version_id }}</code>
                </dd>
              </div>
              <div v-if="fx.raw_observation">
                <dt>{{ t('fx.rawObservation') }}</dt>
                <dd>
                  <code>{{ fx.raw_observation }}</code>
                </dd>
              </div>
              <div v-if="fx.raw_observation_hash">
                <dt>{{ t('fx.rawObservationHash') }}</dt>
                <dd>
                  <code>{{ fx.raw_observation_hash }}</code>
                </dd>
              </div>
            </dl>
          </details>
        </div>
      </div>
    </dialog>
  </Teleport>
</template>
